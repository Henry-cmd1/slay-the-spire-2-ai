"""Runtime use of the macro student (macro_bc.py) for card rewards: returns the option index to pick, or -1 to skip."""
import pathlib
import re

import numpy as np

import macro_bc

ROOT = pathlib.Path(__file__).resolve().parent.parent
_cache = {}


def _model(path=None):
    import torch
    key = str(path or ROOT / ".data" / "macro_bc.pt")
    if key not in _cache:
        net = macro_bc.make_net()
        net.load_state_dict(torch.load(key, map_location="cpu"))
        net.eval()
        _cache[key] = net
    return _cache[key]


def relic_id(name):
    return "RELIC." + re.sub(r"[^A-Z0-9]+", "_", name.upper().replace("'", "")).strip("_")


def pick_card_reward(state, path=None, skip_bias=0.0):
    import torch
    p = state["player"]
    ctx = state["context"]
    counts = {}
    for c in p.get("deck") or []:
        e = counts.setdefault(c["id"], [0, 0])
        e[0] += 1
        e[1] += int(bool(c.get("upgraded")))
    row = {"type": "card_reward", "act": ctx.get("act", 1), "floor": ctx.get("floor", 0) + 17 * (ctx.get("act", 1) - 1), "hp": p["hp"], "max_hp": p["max_hp"],
           "gold": p.get("gold", 0), "deck": [[k, v[0], v[1]] for k, v in counts.items()],
           "relics": [relic_id(r["name"]) for r in p.get("relics") or []]}
    ids = [c["id"] for c in state["cards"]] + (["SKIP"] if state.get("can_skip", True) else [])
    x = torch.as_tensor(macro_bc.state_vec(row)).unsqueeze(0)
    oid = torch.zeros(1, 12, dtype=torch.long)
    om = torch.zeros(1, 12, dtype=torch.bool)
    for k, o in enumerate(ids[:12]):
        oid[0, k] = macro_bc.h("o", o, 4096)
        om[0, k] = True
    ty = torch.tensor([macro_bc.TYPES.index("card_reward")])
    with torch.no_grad():
        logits = _model(path)(x, oid, om, ty)[0]
    if state.get("can_skip", True):
        logits[len(ids) - 1] += skip_bias
    k = int(logits.argmax())
    return -1 if ids[k] == "SKIP" else k


def _row(state, kind):
    p = state["player"]
    ctx = state["context"]
    counts = {}
    for c in p.get("deck") or []:
        e = counts.setdefault(c["id"], [0, 0])
        e[0] += 1
        e[1] += int(bool(c.get("upgraded")))
    return {"type": kind, "act": ctx.get("act", 1), "floor": ctx.get("floor", 0) + 17 * (ctx.get("act", 1) - 1), "hp": p["hp"], "max_hp": p["max_hp"],
            "gold": p.get("gold", 0), "deck": [[k, v[0], v[1]] for k, v in counts.items()],
            "relics": [relic_id(r["name"]) for r in p.get("relics") or []]}


def _score(row, ids, kind, path=None):
    import torch
    x = torch.as_tensor(macro_bc.state_vec(row)).unsqueeze(0)
    oid = torch.zeros(1, 12, dtype=torch.long)
    om = torch.zeros(1, 12, dtype=torch.bool)
    for k, o in enumerate(ids[:12]):
        oid[0, k] = macro_bc.h("o", o, 4096)
        om[0, k] = True
    ty = torch.tensor([macro_bc.TYPES.index(kind)])
    with torch.no_grad():
        return _model(path)(x, oid, om, ty)[0][: len(ids)]


def pick_rest(state, enabled, path=None):
    """enabled: list of upper-case option ids on the screen; returns the id the student prefers among them (None if unknown)."""
    ids = [f"REST.{o}" for o in macro_bc.REST]
    logits = _score(_row(state, "rest"), ids, "rest", path)
    best, best_v = None, -1e9
    for i, o in enumerate(macro_bc.REST):
        if o in enabled and float(logits[i]) > best_v:
            best, best_v = o, float(logits[i])
    return best


def pick_ancient(state, titles, path=None):
    """titles: option titles (relic names); returns the index of the preferred option."""
    ids = [relic_id(t) for t in titles]
    logits = _score(_row(state, "ancient"), ids, "ancient", path)
    return int(logits.argmax())


def card_logprobs(state, path=None):
    """Log-softmax of the student over [cards..., SKIP] for a card-reward screen (skip last, only if can_skip)."""
    import torch
    ids = [c["id"] for c in state["cards"]] + (["SKIP"] if state.get("can_skip", True) else [])
    logits = _score(_row(state, "card_reward"), ids, "card_reward", path)
    return torch.log_softmax(logits.float(), 0).tolist()
