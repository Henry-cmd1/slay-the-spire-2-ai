"""v11 behaviour cloning of the combat student (student_net.py) from logged planner decisions.

    python simulator/student_bc.py build-shards --src .data/bc2 --out .data/v11/shards [--shard-rows 50000]
    python simulator/student_bc.py train --shards .data/v11/shards --run .data/v11/run1 --epochs 10 [--resume]

Rows: {"s": compact state (+pl), "a": compact actions, "q": planner scores, "c": planner choice}.
Loss: cross-entropy to the planner's choice plus KL to softmax(q) (regret-weighted by the gap of best to second).
Checkpoints are atomic (write temp, rename), resume restores model, optimiser and position; SIGUSR1 (Linux) or the
file <run>/SAVE_NOW forces a checkpoint. Held-out = games whose seed hash % 10 == 0 (never trained on).
"""
import argparse
import json
import os
import pathlib
import pickle
import random
import signal
import time
import zlib

import numpy as np

import student_net


def held_out(row_game):
    return zlib.crc32(str(row_game).encode("utf-8")) % 10 == 0


def build_shards(src, out, shard_rows=50000, limit=None):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    buf, n_shard, total = [], 0, 0

    def flush():
        nonlocal buf, n_shard
        if buf:
            tmp = out / f"shard{n_shard:05d}.pkl.tmp"
            with tmp.open("wb") as fh:
                pickle.dump(buf, fh, protocol=4)
            os.replace(tmp, out / f"shard{n_shard:05d}.pkl")
            n_shard += 1
            buf = []

    for path in sorted(pathlib.Path(src).glob("*.jsonl")):
        for line in open(path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            acts = r["a"][:student_net.MAX_ACTIONS]
            if r["c"] >= len(acts) or len(acts) < 2:
                continue
            f = student_net.featurize(r["s"])
            kind, card, enemy, mask = student_net.actions_to_arrays(f, acts)
            q = np.full(student_net.MAX_ACTIONS, -1e4, dtype=np.float32)
            qs = [float(x) for x in r.get("q", [])[:len(acts)]]
            q[:len(qs)] = qs
            top = sorted(qs, reverse=True)
            w = 1.0 + min(3.0, top[0] - top[1]) if len(top) > 1 else 1.0
            keep = {k: f[k] for k in ("card_id", "card_x", "card_mask", "en_id", "en_x", "en_mask", "player")}
            keep.update({"a_kind": kind, "a_card": card, "a_enemy": enemy, "a_mask": mask, "q": q, "y": r["c"], "w": w,
                         "holdout": held_out(path.stem)})
            buf.append(keep)
            total += 1
            if len(buf) >= shard_rows:
                flush()
            if limit and total >= limit:
                break
    flush()
    print(json.dumps({"rows": total, "shards": n_shard}))


def load_shards(folder):
    rows = []
    for p in sorted(pathlib.Path(folder).glob("shard*.pkl")):
        with p.open("rb") as fh:
            rows += pickle.load(fh)
    return rows


def batch_of(rows, idx, device):
    import torch
    keys = ("card_id", "card_x", "card_mask", "en_id", "en_x", "en_mask", "player", "a_kind", "a_card", "a_enemy", "a_mask", "q")
    b = {k: torch.as_tensor(np.stack([rows[i][k] for i in idx]), device=device) for k in keys}
    b["y"] = torch.as_tensor([rows[i]["y"] for i in idx], device=device)
    b["w"] = torch.as_tensor([rows[i]["w"] for i in idx], device=device, dtype=torch.float32)
    return b


def save_atomic(path, payload):
    import torch
    tmp = pathlib.Path(str(path) + ".tmp")
    torch.save(payload, tmp)
    os.replace(tmp, path)


def train(shards, run, epochs=10, batch=256, lr=3e-4, resume=False, log=print):
    import torch
    run = pathlib.Path(run)
    run.mkdir(parents=True, exist_ok=True)
    rows = load_shards(shards)
    tr = [i for i, r in enumerate(rows) if not r["holdout"]]
    te = [i for i, r in enumerate(rows) if r["holdout"]] or tr[:2000]
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    net = student_net.build().to(dev)
    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-4)
    scaler = torch.amp.GradScaler(enabled=dev.type == "cuda")
    state = {"epoch": 0, "best": 0.0}
    ckpt = run / "checkpoint.pt"
    if resume and ckpt.exists():
        data = torch.load(ckpt, map_location=dev)
        net.load_state_dict(data["model"])
        opt.load_state_dict(data["opt"])
        state = data["state"]
        log(f"resumed at epoch {state['epoch']}")
    want_save = []
    if hasattr(signal, "SIGUSR1"):
        signal.signal(signal.SIGUSR1, lambda *a: want_save.append(1))

    def checkpoint():
        save_atomic(ckpt, {"model": net.state_dict(), "opt": opt.state_dict(), "state": state})

    def evaluate():
        net.eval()
        correct = 0
        with torch.no_grad():
            for s in range(0, len(te), 512):
                b = batch_of(rows, te[s:s + 512], dev)
                with torch.autocast(dev.type, dtype=torch.float16, enabled=dev.type == "cuda"):
                    logits, _ = net(b)
                correct += int((logits.argmax(1) == b["y"]).sum())
        net.train()
        return correct / len(te)

    rng = random.Random(0)
    for epoch in range(state["epoch"], epochs):
        order = tr[:]
        rng.shuffle(order)
        t0 = time.time()
        for s in range(0, len(order), batch):
            b = batch_of(rows, order[s:s + batch], dev)
            with torch.autocast(dev.type, dtype=torch.float16, enabled=dev.type == "cuda"):
                logits, _ = net(b)
            logits = logits.float()
            hard = torch.nn.functional.cross_entropy(logits, b["y"], reduction="none")
            target = torch.softmax(b["q"].masked_fill(~b["a_mask"], -1e9), 1)
            soft = -(target * torch.log_softmax(logits, 1)).sum(1)
            loss = ((hard + 0.5 * soft) * b["w"]).mean()
            opt.zero_grad()
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            if want_save or (run / "SAVE_NOW").exists():
                checkpoint()
                want_save.clear()
                (run / "SAVE_NOW").unlink(missing_ok=True)
        acc = evaluate()
        state["epoch"] = epoch + 1
        if acc > state["best"]:
            state["best"] = acc
            save_atomic(run / "best.pt", {"model": net.state_dict(), "acc": acc})
        checkpoint()
        log(json.dumps({"epoch": epoch + 1, "held_out_top1": round(acc, 4), "seconds": round(time.time() - t0)}))
    return state


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["build-shards", "train"])
    p.add_argument("--src", default=".data/bc2")
    p.add_argument("--out", default=".data/v11/shards")
    p.add_argument("--shards", default=".data/v11/shards")
    p.add_argument("--run", default=".data/v11/run1")
    p.add_argument("--shard-rows", type=int, default=50000)
    p.add_argument("--epochs", type=int, default=10)
    p.add_argument("--resume", action="store_true")
    a = p.parse_args()
    root = pathlib.Path(__file__).resolve().parent.parent
    if a.cmd == "build-shards":
        build_shards(root / a.src, root / a.out, a.shard_rows)
    else:
        train(root / a.shards, root / a.run, a.epochs, resume=a.resume)
