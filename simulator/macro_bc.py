"""v11 macro-first student, step 1: behaviour cloning of top-player macro choices (Codex cohort shards).

State = hashed deck counts (+upgrades), relics, act, floor, hp fraction, gold; option = hashed id; score(state, option) via an
MLP with shared weights; softmax over the options (card_reward gets a skip slot). Held-out split crc32(run)%10==0 comes
from the shard's `split` field. Reports held-out top-1 agreement per decision type against two baselines
(always the first option; the most common choice in train).

    python simulator/macro_bc.py --epochs 30 --out records/macro_bc.json
"""
import argparse
import collections
import gzip
import json
import pathlib
import zlib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHARDS = ROOT / "docs" / "data" / "codex_macro_bc"
B = 512
STATE = 2 * B + 128 + 8
TYPES = ["card_reward", "relic_choice", "ancient", "rest"]
REST = ["SMITH", "HEAL", "TOKE", "LIFT", "DIG", "RECALL", "COOK", "CLONE"]


def h(prefix, name, n):
    return zlib.crc32(f"{prefix}:{name}".encode()) % n


def state_vec(r):
    x = np.zeros(STATE, dtype=np.float32)
    size = max(1, sum(c for _, c, _ in r["deck"]))
    for cid, count, up in r["deck"]:
        x[h("c", cid, B)] += count / 4
        x[B + h("u", cid, B)] += up / 4
    for rel in r["relics"]:
        x[2 * B + h("r", rel, 128)] += 1
    mh = max(1, r["max_hp"])
    x[2 * B + 128:] = [r["act"] / 3, min(r["floor"], 50) / 50, r["hp"] / mh, mh / 100, min(r["gold"], 600) / 300,
                       size / 30, 1.0, 0.0]
    return x


def option_ids(r):
    t = r["type"]
    if t == "rest":
        return [f"REST.{o}" for o in REST]
    ops = list(r["options"])
    return ops + (["SKIP"] if t == "card_reward" else [])


def target(r):
    t = r["type"]
    if t == "rest":
        c = (r["choice"] or [None])[0]
        return REST.index(c) if c in REST else None
    c = r["choice"]
    n = len(r["options"])
    return n if (c == -1 and t == "card_reward") else (c if 0 <= c < n else None)


def load(kind):
    rows = []
    for t in TYPES:
        p = SHARDS / f"{'relic_choice' if t == 'relic_choice' else t}.jsonl.gz"
        for line in gzip.open(p, "rt", encoding="utf-8"):
            r = json.loads(line)
            r["type"] = t
            tg = target(r)
            if tg is None or len(option_ids(r)) < 2:
                continue
            rows.append((r, tg))
    return rows


def make_net(d=256):
    import torch
    nn = torch.nn

    class Net(nn.Module):
        def __init__(self, d=d):
            super().__init__()
            self.state = nn.Sequential(nn.Linear(STATE, d), nn.GELU(), nn.Dropout(0.1), nn.Linear(d, d))
            self.opt = nn.Embedding(4096, d)
            self.ty_emb = nn.Embedding(len(TYPES), d)
            self.head = nn.Sequential(nn.Linear(2 * d, d), nn.GELU(), nn.Linear(d, 1))

        def forward(self, x, oid, om, ty):
            s = self.state(x) + self.ty_emb(ty)
            o = self.opt(oid)
            z = torch.cat([s.unsqueeze(1).expand(-1, oid.shape[1], -1) * o, o], -1)
            return self.head(z).squeeze(-1).masked_fill(~om, -1e9)

    return Net()


def main():
    import torch
    nn = torch.nn
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / ".data" / "macro_bc.pt"))
    a = ap.parse_args()
    rows = load(None)
    MAXO = 12
    X = np.stack([state_vec(r) for r, _ in rows])
    OID = np.zeros((len(rows), MAXO), dtype=np.int64)
    OM = np.zeros((len(rows), MAXO), dtype=bool)
    TY = np.zeros(len(rows), dtype=np.int64)
    Y = np.zeros(len(rows), dtype=np.int64)
    HO = np.zeros(len(rows), dtype=bool)
    for i, (r, tg) in enumerate(rows):
        ids = option_ids(r)[:MAXO]
        for k, o in enumerate(ids):
            OID[i, k] = h("o", o, 4096)
            OM[i, k] = True
        TY[i], Y[i], HO[i] = TYPES.index(r["type"]), min(tg, MAXO - 1), r["split"] == "heldout"
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    T = lambda v: torch.as_tensor(v).to(dev)
    X_, OID_, OM_, TY_, Y_ = map(T, (X, OID, OM, TY, Y))

    net = make_net().to(dev)
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=1e-2)
    tr = np.where(~HO)[0]
    te = np.where(HO)[0]
    rng = np.random.default_rng(0)

    def evaluate():
        net.eval()
        with torch.no_grad():
            lg = net(X_[te], OID_[te], OM_[te], TY_[te])
            ok = (lg.argmax(1) == Y_[te]).cpu().numpy()
        net.train()
        return ok

    best = None
    for ep in range(a.epochs):
        rng.shuffle(tr)
        for s in range(0, len(tr), 256):
            idx = tr[s:s + 256]
            loss = nn.functional.cross_entropy(net(X_[idx], OID_[idx], OM_[idx], TY_[idx]), Y_[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
        ok = evaluate()
        if best is None or ok.mean() > best[0]:
            best = (ok.mean(), ep, ok.copy())
            torch.save(net.state_dict(), a.out)
    ok = best[2]
    report = {"epoch": best[1], "heldout_decisions": int(len(te)), "top1": round(float(ok.mean()), 4), "by_type": {}}
    common = collections.defaultdict(collections.Counter)
    for i in tr:
        common[TYPES[TY[i]]][Y[i]] += 1
    for t, name in enumerate(TYPES):
        m = TY[te] == t
        base_first = float((Y[te][m] == 0).mean())
        base_common = float((Y[te][m] == common[name].most_common(1)[0][0]).mean())
        report["by_type"][name] = {"n": int(m.sum()), "top1": round(float(ok[m].mean()), 4),
                                   "first_option": round(base_first, 4), "most_common": round(base_common, 4)}
    print(json.dumps(report))
    (ROOT / ".data" / "macro_bc_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
