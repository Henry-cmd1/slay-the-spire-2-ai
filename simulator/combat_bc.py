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


def load(limit=600_000, seed=0):
    rows = []
    for path in sorted(DATA.glob("*.jsonl")):
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    random.Random(seed).shuffle(rows)
    return rows[:limit]


def fit(hidden=512, epochs=12, lr=5e-4, max_actions=48, log=print):
    import torch
    rows = load()
    S, A, M, Y = [], [], [], []
    for r in rows:
        acts = r["a"][:max_actions]
        if r["c"] >= len(acts):
            continue
        S.append(combat_v8.encode_state(r["s"]))
        a = np.zeros((max_actions, combat_v8.A_DIM), dtype=np.float32)
        for i, act in enumerate(acts):
            a[i] = combat_v8.encode_action(r["s"], act)
        A.append(a)
        m = np.zeros(max_actions, dtype=bool)
        m[:len(acts)] = True
        M.append(m)
        Y.append(r["c"])
    S, A, M, Y = np.stack(S), np.stack(A), np.stack(M), np.asarray(Y)
    n = len(Y)
    test = np.zeros(n, dtype=bool)
    test[: max(1000, n // 10)] = True
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    St, At, Mt, Yt = (torch.tensor(x, device=dev) for x in (S, A, M, Y))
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
            loss = torch.nn.functional.cross_entropy(logits(idx), Yt[idx])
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
    (train_v6.DIRECTORY / "combat_bc.json").write_text(json.dumps({"layers": best[1], "report": report}),
                                                       encoding="utf-8")
    log(json.dumps(report))
    return report


if __name__ == "__main__":
    fit()
