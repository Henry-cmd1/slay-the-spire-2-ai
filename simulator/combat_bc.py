"""v10 groundwork (docs/PLAN.md): a combat network that imitates the turn planner, trained on the GPU.

Data: .data/bc/*.jsonl, written by agent_v5 when SPIRE_COMBAT_LOG is set (v8_loop turns it on
for self-play generations): per decision the compact state, the legal actions, the planner's
scores and its choice. The net scores each (state, action) pair; softmax over the legal actions;
cross-entropy to the planner's choice, plus a small term matching the planner's score ranking.
Target: > 85% top-1 agreement on held-out decisions.

    python simulator/combat_bc.py            # fit on everything logged so far
"""
import json
import pathlib
import random

import numpy as np

import combat_v8

DATA = pathlib.Path(__file__).resolve().parent.parent / ".data" / "bc"
DATA2 = DATA.parent / "bc2"   # v10 rows carry the draw-pile features (s["pl"])


def load(limit=600_000, seed=0, folder=None):
    rows = []
    for path in sorted((folder or DATA).glob("*.jsonl")):
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    random.Random(seed).shuffle(rows)
    return rows[:limit]


def fit(hidden=512, epochs=12, lr=5e-4, max_actions=48, log=print, v2=False, soft_targets=True):
    import torch
    rows = load(folder=DATA2 if v2 else None)
    enc = combat_v8.encode_state2 if v2 else combat_v8.encode_state
    S, A, M, Y, Q, W = [], [], [], [], [], []
    for r in rows:
        acts = r["a"][:max_actions]
        if r["c"] >= len(acts):
            continue
        S.append(enc(r["s"]))
        a = np.zeros((max_actions, combat_v8.A_DIM), dtype=np.float32)
        for i, act in enumerate(acts):
            a[i] = combat_v8.encode_action(r["s"], act)
        A.append(a)
        m = np.zeros(max_actions, dtype=bool)
        m[:len(acts)] = True
        M.append(m)
        Y.append(r["c"])
        q = np.full(max_actions, -1e4, dtype=np.float32)
        qs = [float(x) for x in r.get("q", [])[:len(acts)]]
        q[:len(qs)] = qs
        Q.append(q)
        top = sorted(qs, reverse=True)
        W.append(1.0 + min(3.0, top[0] - top[1]) if len(top) > 1 else 1.0)   # regret weight: gap best vs second
    S, A, M, Y = np.stack(S), np.stack(A), np.stack(M), np.asarray(Y)
    Q, W = np.stack(Q), np.asarray(W, dtype=np.float32)
    n = len(Y)
    test = np.zeros(n, dtype=bool)
    test[: max(1000, n // 10)] = True
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    St, At, Mt, Yt = (torch.tensor(x, device=dev) for x in (S, A, M, Y))
    Qt, Wt = torch.tensor(Q, device=dev), torch.tensor(W, device=dev)
    L = torch.nn.Linear
    net = torch.nn.ModuleDict({"s1": L(S.shape[1], hidden), "s2": L(hidden, hidden),
                               "a1": L(combat_v8.A_DIM, hidden), "q1": L(2 * hidden, hidden),
                               "q2": L(hidden, 1)}).to(dev)

    def logits(idx):
        h = torch.relu(net["s2"](torch.relu(net["s1"](St[idx]))))            # B x H
        g = torch.relu(net["a1"](At[idx]))                                    # B x K x H
        z = torch.relu(net["q1"](torch.cat([h.unsqueeze(1).expand_as(g), g], -1)))
        out = net["q2"](z).squeeze(-1)
        return out.masked_fill(~Mt[idx], -1e9)

    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-4)
    tr = torch.tensor(np.flatnonzero(~test), device=dev)
    te = torch.tensor(np.flatnonzero(test), device=dev)
    best = (0.0, None, 0)
    for epoch in range(epochs):
        net.train()
        order = tr[torch.randperm(len(tr), device=dev)]
        for s in range(0, len(order), 1024):
            idx = order[s:s + 1024]
            lg = logits(idx)
            hard = torch.nn.functional.cross_entropy(lg, Yt[idx], reduction="none")
            soft = -(torch.softmax(Qt[idx].masked_fill(~Mt[idx], -1e9), 1) * torch.log_softmax(lg, 1)).sum(1) if soft_targets else 0
            loss = ((hard + 0.5 * soft) * Wt[idx]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            correct = 0
            for s in range(0, len(te), 4096):
                idx = te[s:s + 4096]
                correct += int((logits(idx).argmax(1) == Yt[idx]).sum())
        acc = correct / len(te)
        log(f"epoch {epoch + 1}: held-out top-1 {acc:.4f}")
        if acc > best[0]:
            best = (acc, {k: (l.weight.detach().cpu().numpy().T.tolist(), l.bias.detach().cpu().numpy().tolist())
                          for k, l in net.items()}, epoch + 1)
    report = {"decisions": int(n), "held_out": int(test.sum()), "top1": round(best[0], 4), "epoch": best[2],
              "mean_actions": round(float(M.sum(1).mean()), 2)}
    import train_v6
    (train_v6.DIRECTORY / ("combat_bc2.json" if v2 else "combat_bc.json")).write_text(json.dumps({"layers": best[1], "report": report}),
                                                       encoding="utf-8")
    log(json.dumps(report))
    return report


class BCNet:
    """Numpy forward pass of the imitation net (policy head: logits per legal action)."""

    def __init__(self, data, v2=False):
        self.v2 = v2
        self.layers = {k: (np.asarray(w, dtype=np.float32), np.asarray(b, dtype=np.float32))
                       for k, (w, b) in data["layers"].items()}

    def logits(self, compact_state, compact_actions):
        h = (combat_v8.encode_state2 if self.v2 else combat_v8.encode_state)(compact_state)
        for name in ("s1", "s2"):
            w, b = self.layers[name]
            h = np.maximum(h @ w + b, 0)
        w, b = self.layers["a1"]
        g = np.maximum(np.stack([combat_v8.encode_action(compact_state, a) for a in compact_actions]) @ w + b, 0)
        z = np.concatenate([np.repeat(h[None, :], len(g), 0), g], axis=1)
        w, b = self.layers["q1"]
        z = np.maximum(z @ w + b, 0)
        w, b = self.layers["q2"]
        return (z @ w + b)[:, 0]


_net = {}


def load_net(path=None, v2=False):
    import train_v6
    path = pathlib.Path(path) if path else train_v6.DIRECTORY / ("combat_bc2.json" if v2 else "combat_bc.json")
    key = str(path)
    if key not in _net:
        _net[key] = BCNet(json.loads(path.read_text(encoding="utf-8")), v2)
    return _net[key]


if __name__ == "__main__":
    import sys
    fit(v2="--v2" in sys.argv)
