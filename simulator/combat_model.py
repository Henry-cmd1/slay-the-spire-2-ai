"""Learned end-of-turn combat evaluation (v7).

Predicts the HP the rest of a fight will cost from the state at the end of our turn
(after our plays, before the enemies act). The turn planner can use it in place of the
hand-tuned fight-length estimate (`turn_planner.fight_outcome`) when the agent param
`combat_model` is 1 and a model file exists.

    python simulator/combat_model.py collect --games 1200    # self-play data
    python simulator/combat_model.py fit                       # GPU fit, writes the model
"""
import argparse
import json
import math
import pathlib
import random
import sys

import numpy as np

from train_boss import incoming_damage

NAMES = ["hp", "block", "incoming", "unblocked", "alive", "enemy_hp", "enemy_max", "enemy_str",
         "vulnerable", "weak", "strength", "dexterity", "dpt", "act", "elite", "boss", "round",
         "minions", "lethal", "hp_after"]


def power(powers, name):
    return sum(x.get("amount", 0) for x in powers or [] if x.get("name") == name)


def features(turn, state, p):
    """Feature vector for the end-of-turn state `turn` (a turn_planner.Turn)."""
    enemies = state["enemies"]
    player = state["player"]
    hp = player["hp"] - turn.self_loss
    incoming, alive, total, biggest, strength, vul, weak, minions = 0.0, 0, 0, 0, 0, 0, 0, 0
    for i, enemy in enumerate(enemies):
        if turn.health[i] <= 0:
            continue
        powers = enemy.get("powers")
        is_weak = turn.weak[i] or power(powers, "Weak") > 0
        incoming += incoming_damage(enemy) * (0.75 if is_weak else 1)
        alive += 1
        total += turn.health[i] + turn.shields[i]
        biggest = max(biggest, turn.health[i])
        strength += power(powers, "Strength")
        vul += turn.vulnerable[i] or power(powers, "Vulnerable") > 0
        weak += is_weak
        minions += power(powers, "Minion") > 0
    unblocked = max(0.0, incoming - turn.block)
    ctx = state.get("context") or {}
    room = ctx.get("room_type")
    pp = state.get("player_powers")
    return [hp / 50, turn.block / 20, incoming / 20, unblocked / 20, alive, total / 100, biggest / 100,
            strength / 5, vul, weak, power(pp, "Strength") / 5, power(pp, "Dexterity") / 5,
            p.get("dpt", 10) / 20, ctx.get("act", 1), room == "Elite", room == "Boss",
            min(state.get("round") or 1, 15) / 5, minions, unblocked >= hp, (hp - unblocked) / 50]


class Model:
    def __init__(self, data):
        self.mean = np.asarray(data["mean"], dtype=np.float32)
        self.scale = np.asarray(data["scale"], dtype=np.float32)
        self.layers = [(np.asarray(w, dtype=np.float32), np.asarray(b, dtype=np.float32)) for w, b in data["layers"]]

    def __call__(self, x):
        h = (np.asarray(x, dtype=np.float32) - self.mean) / self.scale
        for k, (w, b) in enumerate(self.layers):
            h = h @ w + b
            if k < len(self.layers) - 1:
                h = np.maximum(h, 0)
        return float(h[0])


_cache = {}
EXPLORE_TURNS = 0.25


def load(path):
    path = pathlib.Path(path)
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        return None
    if key not in _cache:
        _cache.clear()
        _cache[key] = Model(json.loads(path.read_text(encoding="utf-8")))
    return _cache[key]


def model_path():
    import train_v6
    return train_v6.DIRECTORY / "combat_model.json"


# ----- data collection -----

def collect_one(seed):
    import ab_test
    import agent_v6
    import turn_planner
    from full_run import practice
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent(params, learned, 0.05, net=ab_test._state["net"])
    rows, open_rows = [], []
    last = {"where": None}

    def close(hp_end):
        for x, hp in open_rows:
            rows.append((x, hp - hp_end))
        open_rows.clear()

    def decide(state, rng):
        ctx = state.get("context") or {}
        where = (ctx.get("act"), ctx.get("floor"))
        if state.get("decision") != "combat_play":
            if open_rows:
                close(state.get("player", {}).get("hp", 0))
        elif open_rows and where != last["where"]:
            close(open_rows[-1][1])  # unknown end; should not happen
        choice = agent.decide(state, rng)
        if state.get("decision") == "combat_play" and EXPLORE_TURNS:
            # Some whole turns are played at random so the data covers bad end states too.
            key = (where, state.get("round"))
            if key not in last:
                last[key] = rng.random() < EXPLORE_TURNS
            if last[key]:
                options = [o for o in agent.legal_actions(state) if o["action"] in ("play_card", "end_turn")]
                plays = [o for o in options if o["action"] == "play_card"]
                if options:
                    choice = (rng.choice(plays) if plays and rng.random() < 0.75
                              else next((o for o in options if o["action"] == "end_turn"), choice))
        if state.get("decision") == "combat_play" and choice.get("action") == "end_turn" and state.get("enemies"):
            last["where"] = where
            p = {**agent.p, **agent.fight_estimates(state)}
            enemies = state["enemies"]
            turn = turn_planner.Turn(state.get("energy") or 0, state["player"]["block"],
                                     tuple(e["hp"] for e in enemies), tuple(e["block"] for e in enemies),
                                     (False,) * len(enemies), (False,) * len(enemies), frozenset())
            open_rows.append((features(turn, state, p), state["player"]["hp"]))
        return choice

    run = practice(seed, 6000, policy="combat-data", decide=decide, persist=False, keep_trace=False, fetch_map=True)
    if open_rows and run.get("status") == "defeat":
        close(-20)  # died: the fight cost everything plus a penalty
    return rows


def collect(games, workers, out):
    from concurrent.futures import ProcessPoolExecutor
    import ab_test
    import train_v6
    champion = train_v6.DIRECTORY / "champion_net.json"
    seeds = [f"CM{random.randrange(10**8):08d}" for _ in range(games)]
    n = 0
    with ProcessPoolExecutor(workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex, \
            open(out, "a", encoding="utf-8") as handle:
        for rows in ex.map(collect_one, seeds):
            for x, y in rows:
                handle.write(json.dumps([x, y]) + "\n")
                n += 1
    print(f"wrote {n} rows to {out}")


# ----- fitting -----

def fit(data_path, out, hidden=64, epochs=60, lr=1e-3):
    import torch
    rows = [json.loads(line) for line in open(data_path, encoding="utf-8")]
    x = np.asarray([r[0] for r in rows], dtype=np.float32)
    y = np.asarray([r[1] for r in rows], dtype=np.float32)
    rng = np.random.default_rng(0)
    test = rng.random(len(y)) < 0.1
    mean, scale = x[~test].mean(0), np.maximum(x[~test].std(0), 1e-3)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    xt = torch.tensor((x - mean) / scale, device=dev)
    yt = torch.tensor(y, device=dev)
    tr, te = torch.tensor(np.flatnonzero(~test), device=dev), torch.tensor(np.flatnonzero(test), device=dev)
    model = torch.nn.Sequential(torch.nn.Linear(x.shape[1], hidden), torch.nn.ReLU(),
                                torch.nn.Linear(hidden, hidden), torch.nn.ReLU(), torch.nn.Linear(hidden, 1)).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-3)
    best = (float("inf"), None)
    for epoch in range(epochs):
        order = tr[torch.randperm(len(tr), device=dev)]
        for s in range(0, len(order), 512):
            idx = order[s:s + 512]
            loss = torch.nn.functional.mse_loss(model(xt[idx]).squeeze(-1), yt[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
        with torch.no_grad():
            err = float(torch.nn.functional.mse_loss(model(xt[te]).squeeze(-1), yt[te]))
        if err < best[0]:
            best = (err, [(l.weight.detach().cpu().numpy().T.tolist(), l.bias.detach().cpu().numpy().tolist())
                          for l in model if isinstance(l, torch.nn.Linear)])
    var = float(np.var(y[test]))
    data = {"names": NAMES, "mean": mean.tolist(), "scale": scale.tolist(), "layers": best[1],
            "held_out_mse": round(best[0], 2), "held_out_var": round(var, 2), "rows": len(y)}
    pathlib.Path(out).write_text(json.dumps(data), encoding="utf-8")
    print(json.dumps({k: v for k, v in data.items() if k not in ("layers", "mean", "scale")}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["collect", "fit"])
    parser.add_argument("--games", type=int, default=1200)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--data", default=None)
    args = parser.parse_args()
    import train_v6
    data = pathlib.Path(args.data) if args.data else pathlib.Path(__file__).resolve().parent.parent / ".data" / "combat_data.jsonl"
    data.parent.mkdir(parents=True, exist_ok=True)
    if args.command == "collect":
        collect(args.games, args.workers, data)
    else:
        fit(data, model_path())


if __name__ == "__main__":
    sys.exit(main())
