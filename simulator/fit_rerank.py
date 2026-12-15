"""Fit the residual reranker on paired labels (docs/specs/reranker.md). GPU.

    python simulator/fit_rerank.py --labels .data/labels/r1.jsonl [--labels more.jsonl] [--epochs 30]
Starts from the current reranker.json (or a zero-initialised one) and writes the same file format; keeps the
checkpoint with the best held-out listwise loss. The reranker file only replaces the old one when --write is given.
"""
import argparse
import json
import random
import zlib

import numpy as np

import combat_v8
import reranker

T_HP = 2.0      # label temperature in HP
LAMBDA = 0.1    # L2 on the correction
WORST = ("Byrdonis", "Leaf Slime", "Twig Slime", "Strangler", "Axe Raider", "Tracker Raider")


def load(paths):
    rows = []
    for p in paths:
        for line in open(p, encoding="utf-8"):
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    return rows


def main():
    import torch
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels", action="append", required=True)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--cap", type=float, default=None)
    parser.add_argument("--significant", action="store_true")
    parser.add_argument("--lam", type=float, default=LAMBDA)
    parser.add_argument("--mu", type=float, default=0.5, help="weight of the expected-regret term")
    parser.add_argument("--fresh", action="store_true", help="start from a zero-initialised net, not the current file")
    args = parser.parse_args()
    rows = load(args.labels)
    K = reranker.K
    S, A, M, ADV, Q, W = [], [], [], [], [], []
    kept_rows = []
    for r in rows:
        n = min(K, len(r["a"]))
        if n < 2:
            continue
        if args.significant and "se" in r:     # keep only pairs whose spread is above 2 SE
            if max(r["adv"][:n]) - min(r["adv"][:n]) <= 2 * max(r["se"][:n]):
                continue
        x, a = reranker.features(r["s"], r["a"][:n], r["q"][:n])
        pad = np.zeros((K, a.shape[1]), dtype=np.float32)
        pad[:n] = a
        kept_rows.append(r)
        S.append(x)
        A.append(pad)
        m = np.zeros(K, dtype=bool)
        m[:n] = True
        M.append(m)
        adv = np.zeros(K, dtype=np.float32)
        adv[:n] = r["adv"][:n]
        ADV.append(adv)
        q = np.zeros(K, dtype=np.float32)
        q[:n] = r["q"][:n]
        Q.append(q)
        stakes = float(max(r["adv"][:n]) - min(r["adv"][:n]))
        W.append(min(3.0, 0.3 + stakes / 8.0))
    S, A, M, ADV, Q, W = (np.stack(v) if v and getattr(v[0], "ndim", 0) else np.asarray(v) for v in (S, A, M, ADV, Q, W))
    n = len(S)
    keep = np.asarray([zlib.crc32(f"{r['save']}".split("_")[0].encode()) % 10 != 1 for r in kept_rows])   # 10% of games held out for the loss
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    data = json.loads(reranker.path().read_text(encoding="utf-8")) if (reranker.path().exists() and not args.fresh) \
        else reranker.zero_init()
    net = torch.nn.ModuleDict({k: torch.nn.Linear(len(w), len(w[0])) for k, (w, b) in data["layers"].items()}).to(dev)
    for k, (w, b) in data["layers"].items():
        net[k].weight.data = torch.tensor(np.asarray(w, dtype=np.float32).T, device=dev)
        net[k].bias.data = torch.tensor(b, device=dev)
    T = lambda v: torch.tensor(v, device=dev)
    St, At, Mt, Advt, Qt, Wt = T(S), T(A), T(M), T(ADV), T(Q), T(W)
    cap = float(args.cap if args.cap is not None else data.get("cap", reranker.CAP))

    def delta(idx):
        h = torch.relu(net["s2"](torch.relu(net["s1"](St[idx]))))
        g = torch.relu(net["a1"](At[idx]))
        z = torch.relu(net["q1"](torch.cat([h.unsqueeze(1).expand(-1, g.shape[1], -1), g], -1)))
        return cap * torch.tanh(net["q2"](z).squeeze(-1))

    def loss_of(idx):
        d = delta(idx)
        logits = ((Qt[idx] + d) * 7.0 / T_HP).masked_fill(~Mt[idx], -1e9)
        target = torch.softmax((Advt[idx] / T_HP).masked_fill(~Mt[idx], -1e9), 1)
        ce = -(target * torch.log_softmax(logits, 1)).sum(1)
        reg = ((d ** 2) * Mt[idx]).sum(1) / Mt[idx].sum(1)
        # expected regret in HP of sampling from the model's softmax (StS-Apotheosis: listwise + regret beats either alone)
        adv = Advt[idx].masked_fill(~Mt[idx], -1e9)
        regret = (torch.softmax(logits, 1) * (adv.max(1, keepdim=True).values - Advt[idx]).clamp(min=0) * Mt[idx]).sum(1) / T_HP
        return ((ce + args.mu * regret + args.lam * reg) * Wt[idx]).mean(), (ce * Wt[idx]).mean()

    tr = T(np.flatnonzero(keep))
    te = T(np.flatnonzero(~keep)) if (~keep).any() else tr
    opt = torch.optim.AdamW(net.parameters(), lr=args.lr, weight_decay=1e-4)
    with torch.no_grad():
        base_ce = float(loss_of(te)[1])
    print(json.dumps({"examples": int(n), "train": int(len(tr)), "held_out": int(len(te)), "baseline_ce": round(base_ce, 4)}), flush=True)
    best = (base_ce, None, 0)
    for epoch in range(args.epochs):
        order = tr[torch.randperm(len(tr), device=dev)]
        for s in range(0, len(order), 256):
            idx = order[s:s + 256]
            loss, _ = loss_of(idx)
            opt.zero_grad()
            loss.backward()
            opt.step()
        with torch.no_grad():
            _, ce = loss_of(te)
        print(f"epoch {epoch + 1}: held-out ce {float(ce):.4f}", flush=True)
        if float(ce) < best[0]:
            best = (float(ce), {k: (l.weight.detach().cpu().numpy().T.tolist(), l.bias.detach().cpu().numpy().tolist())
                                for k, l in net.items()}, epoch + 1)
    print(json.dumps({"baseline_ce": round(base_ce, 4), "best_ce": round(best[0], 4), "epoch": best[2]}))
    if best[1] is not None:
        out = {"layers": best[1], "cap": cap, "k": K, "report": {"examples": int(n), "best_ce": best[0], "baseline_ce": base_ce}}
        target = reranker.path() if args.write else reranker.path().with_name("reranker_candidate.json")
        target.write_text(json.dumps(out), encoding="utf-8")
        print("wrote", target)


if __name__ == "__main__":
    main()
