"""Matchup evaluator (v8, the maintainer's design): how well does this deck beat this monster?

Predicts, for a deck (plus HP, relics, potions) facing an encounter (enemy identities, act,
room type), the chance of dying and the HP the fight costs. Uses:
- deck building: a card pick or removal is worth how much it improves the expected matchup
  against the fights still ahead in the act and the act boss (`deck_score`);
- combat diagnosis: a fight that goes much worse than predicted is a playing problem; a
  fight that goes as badly as predicted is a deck problem.

    python simulator/matchup.py collect --games 4000 --workers 24
    python simulator/matchup.py fit          # GPU fit -> records/v6/matchup.json
"""
import argparse
import json
import pathlib
import random
import sys
import zlib
from collections import Counter, defaultdict

import numpy as np

from features import snapshot

CARD_B, RELIC_B, ENEMY_B = 256, 64, 128
ROOMS = ["Monster", "Elite", "Boss"]
DATA = pathlib.Path(__file__).resolve().parent.parent / ".data" / "matchup"


def bucket(name, n):
    return zlib.crc32(str(name).encode("utf-8")) % n


# ----- data -----

def collect_one(seed):
    import ab_test
    import agent_v6
    from full_run import practice
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent(params, learned, 0.0, net=ab_test._state["net"])
    rows, current = [], {}

    def observe(state):
        decision = state.get("decision")
        ctx = state.get("context") or {}
        where = (ctx.get("act"), ctx.get("floor"))
        if decision == "combat_play" and state.get("enemies"):
            if current.get("where") != where:
                current.clear()
                current.update(where=where, row={
                    "snap": snapshot(state), "room": ctx.get("room_type"),
                    "enemies": sorted(e["name"] for e in state["enemies"]),
                    "enemy_hp": sum(e.get("max_hp", 0) for e in state["enemies"])}, hp=state["player"]["hp"])
            current["hp"] = state["player"]["hp"]
        elif current and decision in ("card_reward", "map_select", "rewards", "event_choice", "rest_site",
                                      "shop", "treasure", "game_over"):
            died = decision == "game_over" and not state.get("victory")
            row = current["row"]
            row["died"] = died
            row["lost"] = row["snap"]["hp"] - (0 if died else current["hp"])
            rows.append(row)
            current.clear()

    run = practice(seed, 6000, policy="matchup", decide=agent.decide, persist=False, keep_trace=False,
                   fetch_map=True, observe=observe)
    if current and run.get("status") == "defeat":
        row = current["row"]
        row["died"], row["lost"] = True, row["snap"]["hp"]
        rows.append(row)
    return rows


def collect(games, workers, out):
    from concurrent.futures import ProcessPoolExecutor
    import ab_test
    import train_v6
    champion = train_v6.DIRECTORY / "champion_net.json"
    seeds = [f"MU{random.randrange(10**9):09d}" for _ in range(games)]
    n = 0
    with ProcessPoolExecutor(workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex, \
            open(out, "a", encoding="utf-8") as handle:
        for rows in ex.map(collect_one, seeds, chunksize=2):
            for row in rows:
                handle.write(json.dumps(row, separators=(",", ":")) + "\n")
                n += 1
    print(f"wrote {n} fights to {out}", flush=True)


# ----- encoding -----

DIM = 12 + CARD_B * 2 + RELIC_B + ENEMY_B + len(ROOMS) + 3


def encode(snap, enemies, enemy_hp, room):
    x = np.zeros(DIM, dtype=np.float32)
    deck = snap["deck"]
    size = max(1, len(deck))
    kinds = Counter(k for _, _, k, _ in deck)
    costs = [c for _, _, _, c in deck if isinstance(c, (int, float)) and c >= 0]
    x[:12] = [snap["hp"] / 50, snap["max_hp"] / 80, snap["hp"] / max(1, snap["max_hp"]), snap["potions"] / 2,
              snap["act"] / 2, snap["floor"] / 17, size / 20, kinds.get("Attack", 0) / size,
              kinds.get("Skill", 0) / size, kinds.get("Power", 0) / size,
              (kinds.get("Curse", 0) + kinds.get("Status", 0)) / size, (sum(costs) / max(1, len(costs))) / 2]
    o = 12
    for name, upgraded, _, _ in deck:
        # Card counts both raw (deck strength) and as a share of the deck (draw odds).
        b = bucket(name, CARD_B)
        x[o + b] += 0.25 + 0.15 * upgraded
        x[o + CARD_B + b] += (1 + 0.5 * upgraded) / size * 5
    o += 2 * CARD_B
    for relic in snap["relics"]:
        x[o + bucket(relic, RELIC_B)] = 1
    o += RELIC_B
    for name in enemies:
        x[o + bucket(name, ENEMY_B)] += 1
    o += ENEMY_B
    if room in ROOMS:
        x[o + ROOMS.index(room)] = 1
    o += len(ROOMS)
    x[o:o + 3] = [enemy_hp / 100, len(enemies) / 3, snap["act"] * (room == "Boss")]
    return x


# ----- model -----

class Matchup:
    def __init__(self, data):
        self.layers = [(np.asarray(w, dtype=np.float32), np.asarray(b, dtype=np.float32)) for w, b in data["layers"]]
        self.pools = data.get("pools", {})

    def predict(self, X):
        """Returns (p_death, expected HP lost if surviving) for rows of encoded features."""
        h = np.atleast_2d(X)
        for w, b in self.layers[:-1]:
            h = np.maximum(h @ w + b, 0)
        w, b = self.layers[-1]
        out = h @ w + b
        return 1 / (1 + np.exp(-out[:, 0])), np.maximum(0, out[:, 1] * 20)

    def deck_score(self, snap, horizon=None):
        """Expected matchup cost (in fractions of max HP) of the fights ahead in this act.

        Each upcoming encounter type is weighted by how often it appears at this act and room
        type in the data; the act boss is the known one. Death counts as losing 1.5x max HP.
        """
        act = str(snap["act"])
        pool = self.pools.get(act) or {}
        rows, weights = [], []
        for room, weight in (("Monster", 1.0), ("Elite", 0.4)):
            for enemies, enemy_hp, freq in pool.get(room, []):
                rows.append(encode(snap, enemies, enemy_hp, room))
                weights.append(weight * freq)
        boss = snap.get("boss", "")
        for enemies, enemy_hp, freq, boss_id in pool.get("Boss", []):
            if boss_id == boss:
                rows.append(encode(snap, enemies, enemy_hp, "Boss"))
                weights.append(1.5 * freq)
        if not rows:
            return 0.0
        p, lost = self.predict(np.stack(rows))
        max_hp = max(1, snap["max_hp"])
        cost = p * 1.5 + (1 - p) * lost / max_hp
        return float(np.dot(weights, cost) / max(1e-9, sum(weights)))


_cache = {}


def load(path=None):
    if path is None:
        import train_v6
        path = train_v6.DIRECTORY / "matchup.json"
    path = pathlib.Path(path)
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        return None
    if key not in _cache:
        _cache.clear()
        _cache[key] = Matchup(json.loads(path.read_text(encoding="utf-8")))
    return _cache[key]


def encounter_pools(rows):
    """Per act and room type: the encounters seen and how often (bosses keyed by the act boss)."""
    counts = defaultdict(Counter)
    hp = {}
    for r in rows:
        act, room = str(r["snap"]["act"]), r["room"]
        key = tuple(r["enemies"])
        if room == "Boss":
            key = (key, r["snap"].get("boss", ""))
        counts[(act, room)][key] += 1
        hp[(act, room, key)] = r["enemy_hp"]
    pools = defaultdict(dict)
    for (act, room), counter in counts.items():
        total = sum(counter.values())
        items = []
        for key, n in counter.most_common(40):
            if n < 5:
                continue
            if room == "Boss":
                items.append([list(key[0]), hp[(act, room, key)], n / total, key[1]])
            else:
                items.append([list(key), hp[(act, room, key)], n / total])
        pools[act][room] = items
    return pools


def fit(paths, out, hidden=512, epochs=30, lr=1e-3, log=print):
    import torch
    rows = []
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            rows += [json.loads(line) for line in handle if line.strip()]
    X = np.stack([encode(r["snap"], r["enemies"], r["enemy_hp"], r["room"]) for r in rows])
    died = np.asarray([float(r["died"]) for r in rows], dtype=np.float32)
    lost = np.asarray([r["lost"] / 20 for r in rows], dtype=np.float32)
    rng = np.random.default_rng(0)
    test = rng.random(len(rows)) < 0.1
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    Xt, Dt, Lt = (torch.tensor(a, device=dev) for a in (X, died, lost))
    tr, te = torch.tensor(np.flatnonzero(~test), device=dev), torch.tensor(np.flatnonzero(test), device=dev)
    L = torch.nn.Linear
    model = torch.nn.Sequential(L(DIM, hidden), torch.nn.ReLU(), torch.nn.Dropout(0.1), L(hidden, hidden // 2),
                                torch.nn.ReLU(), L(hidden // 2, 2)).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-3)
    bce = torch.nn.functional.binary_cross_entropy_with_logits

    def loss_of(idx):
        out = model(Xt[idx])
        alive = Dt[idx] < 0.5
        reg = torch.nn.functional.mse_loss(out[alive, 1], Lt[idx][alive]) if alive.any() else 0.0
        return bce(out[:, 0], Dt[idx]) + reg, out

    best = (float("inf"), None, 0, {})
    for epoch in range(epochs):
        model.train()
        order = tr[torch.randperm(len(tr), device=dev)]
        for s in range(0, len(order), 1024):
            loss, _ = loss_of(order[s:s + 1024])
            opt.zero_grad()
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            loss, pred = loss_of(te)
            p = torch.sigmoid(pred[:, 0])
            alive = Dt[te] < 0.5
            stats = {"loss": round(float(loss), 4),
                     "death_brier": round(float(((p - Dt[te]) ** 2).mean()), 4),
                     "death_base_brier": round(float(((Dt[tr].mean() - Dt[te]) ** 2).mean()), 4),
                     "hp_mse": round(float(((pred[alive, 1] - Lt[te][alive]) ** 2).mean() * 400), 1),
                     "hp_var": round(float(Lt[te][alive].var() * 400), 1)}
        if float(loss) < best[0]:
            linears = [l for l in model if isinstance(l, torch.nn.Linear)]
            best = (float(loss), [(l.weight.detach().cpu().numpy().T.tolist(), l.bias.detach().cpu().numpy().tolist())
                                  for l in linears], epoch + 1, stats)
    report = {"fights": len(rows), "epoch": best[2], **best[3]}
    pathlib.Path(out).write_text(json.dumps({"layers": best[1], "pools": encounter_pools(rows), "report": report}),
                                 encoding="utf-8")
    log(json.dumps(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["collect", "fit"])
    parser.add_argument("--games", type=int, default=4000)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--tag", default="r0")
    args = parser.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    if args.command == "collect":
        collect(args.games, args.workers, DATA / f"{args.tag}.jsonl")
    else:
        import train_v6
        fit(sorted(DATA.glob("*.jsonl")), train_v6.DIRECTORY / "matchup.json")


if __name__ == "__main__":
    sys.exit(main())
