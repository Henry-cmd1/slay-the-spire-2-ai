"""A small neural network that predicts how far a run will get from its current state.

Input: the sparse features from features.encode (deck, relics, HP, gold, position).
Output: the expected final game score (about 1 point per act, +3 for the win).
It has a linear part (each card's own worth) and one hidden layer (how cards and
situations combine, such as a scaling card that only pays off with enough block).
Inference is plain numpy, so it runs in every game process on any machine. Fitting uses
PyTorch on a CUDA GPU when one is available (the Windows host's RTX 4060) and numpy otherwise.
"""
import json
import math
import os
import random

import numpy as np

from features import encode


class ValueNet:
    def __init__(self, vocab, hidden=64, seed=0):
        self.vocab = list(vocab)
        self.index = {name: i for i, name in enumerate(self.vocab)}
        rng = np.random.default_rng(seed)
        n = len(self.vocab)
        self.w = np.zeros(n)
        self.w1 = rng.normal(0, 1 / math.sqrt(max(1, n)), (n, hidden))
        self.b1 = np.zeros(hidden)
        self.w2 = rng.normal(0, 1 / math.sqrt(hidden), hidden)
        self.b = 0.0
        self.mean = np.zeros(n)
        self.scale = np.ones(n)

    # ----- inputs -----
    def matrix(self, feature_dicts):
        x = np.zeros((len(feature_dicts), len(self.vocab)))
        for row, features in enumerate(feature_dicts):
            for name, value in features.items():
                col = self.index.get(name)
                if col is not None:
                    x[row, col] = value
        return (x - self.mean) / self.scale

    def forward(self, x):
        h = np.maximum(0.0, x @ self.w1 + self.b1)
        return x @ self.w + h @ self.w2 + self.b, h

    def predict(self, snapshots):
        """Expected final score for each snapshot."""
        if not snapshots:
            return []
        out, _ = self.forward(self.matrix([encode(s) for s in snapshots]))
        return out.tolist()

    # ----- training -----
    def fit(self, x_raw, y, groups, epochs=30, lr=1e-3, l2=1e-3, batch=256, seed=0, log=print):
        device = cuda_device()
        if device is not None:
            return self.fit_torch(x_raw, y, groups, device, epochs, lr, l2, batch, seed, log)
        return self.fit_numpy(x_raw, y, groups, epochs, lr, l2, batch, seed, log)

    def split(self, x_raw, y, groups, seed):
        rng = random.Random(seed)
        unique = sorted(set(groups))
        rng.shuffle(unique)
        held = set(unique[:max(1, len(unique) // 10)])
        test = np.array([g in held for g in groups])
        self.mean = x_raw[~test].mean(axis=0)
        self.scale = np.maximum(x_raw[~test].std(axis=0), 0.25)
        x = (x_raw - self.mean) / self.scale
        y = np.asarray(y, dtype=float)
        self.b = float(y[~test].mean())
        return x, y, test, unique

    def fit_torch(self, x_raw, y, groups, device, epochs, lr, l2, batch, seed, log):
        """Same model, loss and held-out split as fit_numpy, trained on the GPU."""
        import torch
        x, y, test, unique = self.split(x_raw, y, groups, seed)
        torch.manual_seed(seed)
        tensor = lambda a: torch.tensor(a, dtype=torch.float32, device=device)
        xt, yt = tensor(x), tensor(y)
        train_idx = torch.tensor(np.flatnonzero(~test), device=device)
        test_idx = torch.tensor(np.flatnonzero(test), device=device)
        params = [tensor(self.w), tensor(self.w1), tensor(self.b1), tensor(self.w2),
                  torch.tensor(self.b, dtype=torch.float32, device=device)]
        for p in params:
            p.requires_grad_(True)
        w, w1, b1, w2, b = params
        forward = lambda xb: xb @ w + torch.relu(xb @ w1 + b1) @ w2 + b
        optimizer = torch.optim.Adam(params, lr=lr)
        best = (float("inf"), None)
        generator = torch.Generator(device=device).manual_seed(seed)
        for epoch in range(epochs):
            order = train_idx[torch.randperm(len(train_idx), generator=generator, device=device)]
            for start in range(0, len(order), batch):
                idx = order[start:start + batch]
                loss = 0.5 * ((forward(xt[idx]) - yt[idx]) ** 2).mean()
                loss = loss + 0.5 * l2 * ((w ** 2).sum() + (w1 ** 2).sum() + (w2 ** 2).sum())
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
            with torch.no_grad():
                test_loss = float(((forward(xt[test_idx]) - yt[test_idx]) ** 2).mean()) if len(test_idx) else 0.0
            if test_loss < best[0]:
                best = (test_loss, [p.detach().cpu().numpy().astype(float).copy() for p in params])
            log(f"  epoch {epoch + 1}: held-out error {test_loss:.4f} (baseline {float(np.var(y[test])):.4f}) [gpu]")
        if best[1] is not None:
            self.w, self.w1, self.b1, self.w2, b_value = best[1]
            self.b = float(b_value)
        return {"held_out_mse": round(best[0], 4), "held_out_var": round(float(np.var(y[test])), 4),
                "samples": int(len(y)), "runs": len(unique), "device": torch.cuda.get_device_name(device)}

    def fit_numpy(self, x_raw, y, groups, epochs=30, lr=1e-3, l2=1e-3, batch=256, seed=0, log=print):
        """Fit on encoded features. groups (run ids) keep one run's states on one side of the split."""
        # A floor on the scale (in split) keeps rare features from blowing up.
        x, y, test, unique = self.split(x_raw, y, groups, seed)
        train_idx = np.flatnonzero(~test)
        params = [self.w, self.w1, self.b1, self.w2]
        moments = [(np.zeros_like(p), np.zeros_like(p)) for p in params]
        step = 0
        best = (float("inf"), None)
        nprng = np.random.default_rng(seed)
        for epoch in range(epochs):
            nprng.shuffle(train_idx)
            for start in range(0, len(train_idx), batch):
                idx = train_idx[start:start + batch]
                xb, yb = x[idx], y[idx]
                pred, h = self.forward(xb)
                err = (pred - yb) / len(idx)
                grad_w = xb.T @ err + l2 * self.w
                grad_w2 = h.T @ err + l2 * self.w2
                dh = np.outer(err, self.w2) * (h > 0)
                grad_w1 = xb.T @ dh + l2 * self.w1
                grad_b1 = dh.sum(axis=0)
                self.b -= lr * float(err.sum())
                step += 1
                for p, g, (m, v) in zip(params, (grad_w, grad_w1, grad_b1, grad_w2), moments):
                    m *= 0.9
                    m += 0.1 * g
                    v *= 0.999
                    v += 0.001 * g * g
                    p -= lr * (m / (1 - 0.9 ** step)) / (np.sqrt(v / (1 - 0.999 ** step)) + 1e-8)
            test_loss = float(np.mean((self.forward(x[test])[0] - y[test]) ** 2)) if test.any() else 0.0
            if test_loss < best[0]:
                best = (test_loss, [p.copy() for p in params] + [self.b])
            log(f"  epoch {epoch + 1}: held-out error {test_loss:.4f} (baseline {float(np.var(y[test])):.4f})")
        if best[1] is not None:
            self.w, self.w1, self.b1, self.w2, self.b = best[1]
        return {"held_out_mse": round(best[0], 4), "held_out_var": round(float(np.var(y[test])), 4),
                "samples": int(len(y)), "runs": len(unique)}

    # ----- storage -----
    def to_json(self):
        return {"vocab": self.vocab, "w": self.w.round(5).tolist(), "w1": self.w1.round(5).tolist(),
                "b1": self.b1.round(5).tolist(), "w2": self.w2.round(5).tolist(), "b": round(self.b, 5),
                "mean": self.mean.round(5).tolist(), "scale": self.scale.round(5).tolist()}

    @classmethod
    def from_json(cls, data):
        net = cls(data["vocab"], hidden=len(data["b1"]))
        net.w, net.w1 = np.array(data["w"]), np.array(data["w1"]).reshape(len(data["vocab"]), -1)
        net.b1, net.w2, net.b = np.array(data["b1"]), np.array(data["w2"]), data["b"]
        net.mean, net.scale = np.array(data["mean"]), np.array(data["scale"])
        return net

    def save(self, path):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_json()), encoding="utf-8")
        tmp.replace(path)

    @classmethod
    def load(cls, path):
        return cls.from_json(json.loads(path.read_text(encoding="utf-8")))


def cuda_device():
    """The CUDA device to fit on, or None. SPIRE_DEVICE=cpu forces numpy."""
    if os.environ.get("SPIRE_DEVICE", "").lower() == "cpu":
        return None
    try:
        import torch
    except ImportError:
        return None
    return torch.device("cuda", 0) if torch.cuda.is_available() else None


def build_vocab(feature_dicts, min_count=30):
    counts = {}
    for features in feature_dicts:
        for name in features:
            counts[name] = counts.get(name, 0) + 1
    return sorted(name for name, n in counts.items() if n >= min_count)


def train(snapshots, scores, groups, hidden=64, epochs=30, log=print):
    encoded = [encode(s) for s in snapshots]
    net = ValueNet(build_vocab(encoded), hidden=hidden)
    x = np.zeros((len(encoded), len(net.vocab)))
    for row, features in enumerate(encoded):
        for name, value in features.items():
            col = net.index.get(name)
            if col is not None:
                x[row, col] = value
    report = net.fit(x, scores, groups, epochs=epochs, log=log)
    report["features"] = len(net.vocab)
    return net, report
