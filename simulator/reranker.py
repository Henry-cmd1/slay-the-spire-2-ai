"""Residual reranker (docs/specs/reranker.md): the planner's scores plus a learned, capped correction.

score_i' = planner_score_i + CAP * tanh(head(state, action_i, planner_score_i, rank_i, gap_i)), top K candidates only.
The last layer starts at zero, so an untrained reranker plays exactly like the planner.
"""
import json
import pathlib

import numpy as np

import combat_v8
import pile_features

K = 5
CAP = 3.0
EXTRA = 3      # planner score / 7, rank / K, gap to the best / 7
S_IN = combat_v8.S_DIM + pile_features.PILE_DIM


def path():
    import train_v6
    return train_v6.DIRECTORY / "reranker.json"


def zero_init(hidden=256, seed=0):
    rng = np.random.default_rng(seed)

    def lin(n_in, n_out, zero=False):
        w = np.zeros((n_in, n_out), dtype=np.float32) if zero else \
            (rng.standard_normal((n_in, n_out)) * np.sqrt(2.0 / n_in)).astype(np.float32)
        return w.tolist(), np.zeros(n_out, dtype=np.float32).tolist()
    return {"layers": {"s1": lin(S_IN, hidden), "s2": lin(hidden, hidden),
                       "a1": lin(combat_v8.A_DIM + EXTRA, hidden),
                       "q1": lin(2 * hidden, hidden), "q2": lin(hidden, 1, zero=True)},
            "cap": CAP, "k": K}


class RerankNet:
    def __init__(self, data):
        self.layers = {k: (np.asarray(w, dtype=np.float32), np.asarray(b, dtype=np.float32))
                       for k, (w, b) in data["layers"].items()}
        self.cap = float(data.get("cap", CAP))

    def deltas(self, compact_state, actions, planner_scores):
        """compact_state carries 'pl'; actions are compact actions; planner_scores the same length (candidates)."""
        x = combat_v8.encode_state2(compact_state)
        for name in ("s1", "s2"):
            w, b = self.layers[name]
            x = np.maximum(x @ w + b, 0)
        best = max(planner_scores)
        order = sorted(range(len(actions)), key=lambda i: -planner_scores[i])
        rank = {i: r for r, i in enumerate(order)}
        rows = []
        for i, a in enumerate(actions):
            extra = np.asarray([planner_scores[i] / 7.0, rank[i] / K, (best - planner_scores[i]) / 7.0], dtype=np.float32)
            rows.append(np.concatenate([combat_v8.encode_action(compact_state, a), extra]))
        w, b = self.layers["a1"]
        g = np.maximum(np.stack(rows) @ w + b, 0)
        z = np.concatenate([np.repeat(x[None, :], len(g), 0), g], axis=1)
        w, b = self.layers["q1"]
        z = np.maximum(z @ w + b, 0)
        w, b = self.layers["q2"]
        return (self.cap * np.tanh((z @ w + b)[:, 0])).tolist()


_cache = {}


def load():
    p = path()
    try:
        key = (str(p), p.stat().st_mtime)
    except OSError:
        return None
    if key not in _cache:
        _cache.clear()
        _cache[key] = RerankNet(json.loads(p.read_text(encoding="utf-8")))
    return _cache[key]


if __name__ == "__main__":
    import sys
    if "--init" in sys.argv:
        path().write_text(json.dumps(zero_init()), encoding="utf-8")
        print("wrote zero-initialised", path())
