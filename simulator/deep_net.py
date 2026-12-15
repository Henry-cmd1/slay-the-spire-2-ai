"""v7 value model: an ensemble of deeper networks, trained on the GPU.

Same job as value_net.ValueNet (predict a run's final score from a state snapshot),
with three changes aimed at v6's main failure, where the argmax over options exploits
the network's errors:

- Capacity: two hidden layers (default 256 units) plus a linear part, so card
  interactions can be learned once there is enough data (1000 runs per generation).
- Ensemble: several members trained on different bootstrap samples of the runs.
- Pessimism: predict() returns mean - risk * spread across members, so an option only
  looks good when the members agree. Options the data has not covered get a wide
  spread and lose to well-understood ones.

Training uses PyTorch on CUDA when available (the Windows host's RTX 4060). Inference is plain
numpy so every game process can use the model without a GPU.
"""
import json
import math
import os
import random

import numpy as np

from features import encode
from value_net import build_vocab, cuda_device


class DeepEnsemble:
    kind = "deep_ensemble"

    def __init__(self, vocab, members=None, mean=None, scale=None, risk=0.5):
        self.vocab = list(vocab)
        self.index = {name: i for i, name in enumerate(self.vocab)}
        self.members = members or []   # dicts of float32 arrays: lin, W1, b1, W2, b2, w3, b3
        self.mean = mean if mean is not None else np.zeros(len(self.vocab), dtype=np.float32)
        self.scale = scale if scale is not None else np.ones(len(self.vocab), dtype=np.float32)
        self.risk = risk

    # ----- inference -----
    def matrix(self, feature_dicts):
        x = np.zeros((len(feature_dicts), len(self.vocab)), dtype=np.float32)
        for row, features in enumerate(feature_dicts):
            for name, value in features.items():
                col = self.index.get(name)
                if col is not None:
                    x[row, col] = value
        return (x - self.mean) / self.scale

    @staticmethod
    def member_forward(m, x):
        h1 = np.maximum(0.0, x @ m["W1"] + m["b1"])
        h2 = np.maximum(0.0, h1 @ m["W2"] + m["b2"])
        return x @ m["lin"] + h2 @ m["w3"] + m["b3"]

    def predict_all(self, snapshots):
        x = self.matrix([encode(s) for s in snapshots])
        return np.stack([self.member_forward(m, x) for m in self.members])  # members x rows

    def predict(self, snapshots):
        """Pessimistic value: ensemble mean minus risk times the members' spread."""
        if not snapshots:
            return []
        preds = self.predict_all(snapshots)
        return (preds.mean(axis=0) - self.risk * preds.std(axis=0)).tolist()

    # ----- storage -----
    def to_json(self):
        r = lambda a: np.asarray(a, dtype=np.float32).round(5).tolist()
        return {"kind": self.kind, "vocab": self.vocab, "risk": self.risk, "mean": r(self.mean),
                "scale": r(self.scale), "members": [{k: r(v) for k, v in m.items()} for m in self.members]}

    @classmethod
    def from_json(cls, data):
        members = [{k: np.asarray(v, dtype=np.float32) for k, v in m.items()} for m in data["members"]]
        return cls(data["vocab"], members, np.asarray(data["mean"], dtype=np.float32),
                   np.asarray(data["scale"], dtype=np.float32), data.get("risk", 0.5))

    def save(self, path):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_json()), encoding="utf-8")
        tmp.replace(path)


def load(path):
    """Load either model kind from a champion file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("kind") == DeepEnsemble.kind:
        return DeepEnsemble.from_json(data)
    from value_net import ValueNet
    return ValueNet.from_json(data)


def train(snapshots, scores, groups, hidden=256, members=5, epochs=40, lr=1e-3, weight_decay=1e-4,
          batch=512, risk=0.5, seed=0, log=print):
    import torch
    device = cuda_device() or torch.device("cpu")
    encoded = [encode(s) for s in snapshots]
    vocab = build_vocab(encoded)
    net = DeepEnsemble(vocab, risk=risk)
    x_raw = np.zeros((len(encoded), len(vocab)), dtype=np.float32)
    for row, features in enumerate(encoded):
        for name, value in features.items():
            col = net.index.get(name)
            if col is not None:
                x_raw[row, col] = value
    y = np.asarray(scores, dtype=np.float32)
    groups = np.asarray(groups)

    # Hold out 10% of runs (all states of a run on one side) to measure and to pick epochs.
    rng = random.Random(seed)
    unique = sorted(set(groups.tolist()))
    rng.shuffle(unique)
    held = set(unique[:max(1, len(unique) // 10)])
    test = np.array([g in held for g in groups.tolist()])
    net.mean = x_raw[~test].mean(axis=0)
    net.scale = np.maximum(x_raw[~test].std(axis=0), 0.25).astype(np.float32)
    x = (x_raw - net.mean) / net.scale
    xt = torch.tensor(x, device=device)
    yt = torch.tensor(y, device=device)
    test_idx = torch.tensor(np.flatnonzero(test), device=device)
    train_runs = [g for g in unique if g not in held]
    rows_by_run = {}
    for i, g in enumerate(groups.tolist()):
        if g not in held:
            rows_by_run.setdefault(g, []).append(i)
    torch.manual_seed(seed)
    n = len(vocab)
    member_reports = []
    for k in range(members):
        # Bootstrap over runs, so members disagree where data is thin.
        sample = [rng.choice(train_runs) for _ in train_runs]
        rows = torch.tensor([i for g in sample for i in rows_by_run[g]], device=device)
        model = torch.nn.ModuleDict({
            "lin": torch.nn.Linear(n, 1, bias=False),
            "l1": torch.nn.Linear(n, hidden), "l2": torch.nn.Linear(hidden, hidden),
            "out": torch.nn.Linear(hidden, 1)}).to(device)
        torch.nn.init.zeros_(model["lin"].weight)
        with torch.no_grad():
            model["out"].bias.fill_(float(y[~test].mean()))
        forward = lambda xb: (model["lin"](xb) + model["out"](torch.relu(model["l2"](torch.relu(model["l1"](xb)))))).squeeze(-1)
        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=weight_decay)
        best = (float("inf"), None, 0)
        for epoch in range(epochs):
            order = rows[torch.randperm(len(rows), device=device)]
            model.train()
            for start in range(0, len(order), batch):
                idx = order[start:start + batch]
                loss = torch.nn.functional.mse_loss(forward(xt[idx]), yt[idx])
                opt.zero_grad()
                loss.backward()
                opt.step()
            with torch.no_grad():
                err = float(torch.nn.functional.mse_loss(forward(xt[test_idx]), yt[test_idx]))
            if err < best[0]:
                best = (err, {name: p.detach().cpu().numpy().copy() for name, p in model.state_dict().items()}, epoch + 1)
        s = best[1]
        net.members.append({"lin": s["lin.weight"][0], "W1": s["l1.weight"].T.copy(), "b1": s["l1.bias"],
                            "W2": s["l2.weight"].T.copy(), "b2": s["l2.bias"], "w3": s["out.weight"][0],
                            "b3": np.float32(s["out.bias"][0])})
        member_reports.append({"held_out_mse": round(best[0], 4), "epoch": best[2]})
        log(f"  member {k + 1}/{members}: held-out error {best[0]:.4f} at epoch {best[2]}")
    preds = net.predict_all([s for s, t in zip(snapshots, test) if t]) if test.any() else None
    report = {"kind": net.kind, "members": member_reports, "hidden": hidden, "features": n,
              "samples": int(len(y)), "runs": len(unique), "held_out_var": round(float(np.var(y[test])), 4),
              "device": torch.cuda.get_device_name(device) if device.type == "cuda" else "cpu"}
    if preds is not None:
        report["held_out_mse"] = round(float(np.mean((preds.mean(axis=0) - y[test]) ** 2)), 4)
        report["mean_spread"] = round(float(preds.std(axis=0).mean()), 4)
    return net, report
