"""v8 combat model: a learned action-value Q(state, action) for combat decisions.

Why (see docs/STATUS.md, "v8 design"): the hand-tuned one-turn planner is the ceiling.
v7's learned end-of-turn evaluation saw 20 numbers and only the planner's own choices, so
it could not judge the trade-offs that matter. v8 sees the hand, the deck, every enemy
(identity, HP, intent, powers) and the action itself, and learns from exploratory actions
(epsilon-random plays) with the fight's outcome as the target: Monte Carlo policy
evaluation that can be iterated (collect with the new policy, refit).

    python simulator/combat_v8.py collect --games 2000 --workers 24   # labelled decisions
    python simulator/combat_v8.py fit                                  # GPU fit -> records/v6/q_net.json

Agent params: "q_net": 1 turns it on; "q_weight" blends Q (in HP) with the planner's score.
"""
import argparse
import json
import math
import pathlib
import random
import sys
import zlib

import numpy as np

HAND_B, DECK_B, PPOW_B, ENEMY_B, EPOW_B = 128, 128, 32, 32, 16
SLOTS = 5
INTENTS = ["Attack", "Defend", "Buff", "Debuff", "Summon"]
CARD_TYPES = ["Attack", "Skill", "Power", "Status", "Curse"]
ROOMS = ["Monster", "Elite", "Boss"]
DEATH = -30.0


def bucket(name, n):
    return zlib.crc32(str(name).encode("utf-8")) % n


def base(name):
    return str(name).rstrip("+")


# ----- compact records (what is stored) -----

def compact(state):
    player = state["player"]
    ctx = state.get("context") or {}
    room = ctx.get("room_type")
    hand = []
    for c in state.get("hand") or []:
        stats = c.get("stats") or {}
        hand.append([c.get("name"), c.get("cost", 0), c.get("type"), c.get("target_type"),
                     stats.get("damage", 0) * max(1, stats.get("repeat", 1)), stats.get("block", 0),
                     int(bool(c.get("can_play", True))), c.get("index"),
                     {d["target_index"]: d.get("damage", 0) for d in c.get("damage_by_target") or []}])
    enemies = []
    for e in state.get("enemies") or []:
        dmg = sum(i.get("total_damage", i.get("damage", 0)) for i in e.get("intents") or [])
        enemies.append([e.get("name"), e.get("hp", 0), e.get("max_hp", 1), e.get("block", 0), dmg,
                        [i.get("type") for i in e.get("intents") or []],
                        [[x.get("name"), x.get("amount", 0)] for x in e.get("powers") or []], e.get("index")])
    return {"p": [player.get("hp", 0), player.get("max_hp", 1), player.get("block", 0), state.get("energy") or 0,
                  state.get("max_energy") or 3, state.get("draw_pile_count") or 0,
                  state.get("discard_pile_count") or 0, state.get("round") or 1, ctx.get("act", 1),
                  ROOMS.index(room) if room in ROOMS else 0, len(player.get("potions") or [])],
            "pp": [[x.get("name"), x.get("amount", 0)] for x in state.get("player_powers") or []],
            "hand": hand, "deck": [c.get("name") for c in player.get("deck") or []], "en": enemies}


def compact_action(request):
    if request.get("action") == "end_turn":
        return [1, None, None]
    args = request.get("args") or {}
    return [0, args.get("card_index"), args.get("target_index")]


# ----- encoding -----

S_DIM = 11 + PPOW_B + HAND_B + DECK_B + SLOTS * (5 + len(INTENTS) + ENEMY_B + EPOW_B) + 4
A_DIM = 1 + HAND_B + 1 + len(CARD_TYPES) + 3 + SLOTS + 4


def encode_state(s):
    x = np.zeros(S_DIM, dtype=np.float32)
    hp, max_hp, block, energy, max_energy, draw, discard, rnd, act, room, potions = s["p"]
    x[:11] = [hp / 50, max_hp / 80, block / 20, energy / 3, max_energy / 3, draw / 10, discard / 10,
              min(rnd, 15) / 5, act / 2, room / 2, potions / 2]
    o = 11
    for name, amount in s["pp"]:
        x[o + bucket(name, PPOW_B)] += amount / 5
    o += PPOW_B
    for card in s["hand"]:
        x[o + bucket(base(card[0]), HAND_B)] += 1
    o += HAND_B
    for name in s["deck"]:
        x[o + bucket(base(name), DECK_B)] += 0.25
    o += DECK_B
    incoming = 0.0
    for k, e in enumerate(s["en"][:SLOTS]):
        name, ehp, emax, eblock, dmg, intents, powers, _ = e
        q = o + k * (5 + len(INTENTS) + ENEMY_B + EPOW_B)
        alive = ehp > 0
        x[q:q + 5] = [alive, ehp / 100, emax / 100, eblock / 20, dmg / 20 if alive else 0]
        incoming += dmg if alive else 0
        for t in intents:
            if t in INTENTS:
                x[q + 5 + INTENTS.index(t)] = 1
        x[q + 5 + len(INTENTS) + bucket(name, ENEMY_B)] = 1
        for pname, amount in powers:
            x[q + 5 + len(INTENTS) + ENEMY_B + bucket(pname, EPOW_B)] += amount / 5
    o += SLOTS * (5 + len(INTENTS) + ENEMY_B + EPOW_B)
    alive = [e for e in s["en"] if e[1] > 0]
    x[o:o + 4] = [incoming / 20, max(0.0, incoming - block) / 20, sum(e[1] for e in alive) / 100, len(alive) / 3]
    return x


def encode_state2(s):
    """v10: encode_state plus the draw-pile features stored under s["pl"] (pile_features)."""
    import pile_features
    extra = np.asarray(s.get("pl") or [0.0] * pile_features.PILE_DIM, dtype=np.float32)
    return np.concatenate([encode_state(s), extra])


def encode_action(s, a):
    y = np.zeros(A_DIM, dtype=np.float32)
    kind, card_index, target_index = a
    if kind == 1:
        y[0] = 1
        return y
    card = next((c for c in s["hand"] if c[7] == card_index), None)
    if card is None:
        return y
    name, cost, ctype, ttype, dmg, block, can_play, _, by_target = card
    y[1 + bucket(base(name), HAND_B)] = 1
    o = 1 + HAND_B
    y[o] = (cost if isinstance(cost, (int, float)) else 1) / 3
    o += 1
    if ctype in CARD_TYPES:
        y[o + CARD_TYPES.index(ctype)] = 1
    o += len(CARD_TYPES)
    hit = by_target.get(target_index, by_target.get(str(target_index), dmg)) if target_index is not None else dmg
    y[o:o + 3] = [hit / 20, block / 20, can_play]
    o += 3
    slot = next((k for k, e in enumerate(s["en"][:SLOTS]) if e[7] == target_index), None)
    if slot is not None:
        y[o + slot] = 1
        e = s["en"][slot]
        y[o + SLOTS:o + SLOTS + 4] = [e[1] / 100, e[3] / 20, e[4] / 20, hit >= e[1] + e[3]]
    return y


# ----- model -----

class QNet:
    def __init__(self, data):
        self.layers = {k: (np.asarray(w, dtype=np.float32), np.asarray(b, dtype=np.float32))
                       for k, (w, b) in data["layers"].items()}

    def q_values(self, s, actions):
        """Predicted HP change until the fight ends, for each action (higher is better)."""
        h = encode_state(s)
        for name in ("s1", "s2"):
            w, b = self.layers[name]
            h = np.maximum(h @ w + b, 0)
        a = np.stack([encode_action(s, x) for x in actions])
        z = np.concatenate([np.repeat(h[None, :], len(actions), 0), a], axis=1)
        for name in ("q1", "q2"):
            w, b = self.layers[name]
            z = np.maximum(z @ w + b, 0)
        w, b = self.layers["q3"]
        return ((z @ w + b)[:, 0] * 20).tolist()


_cache = {}


def load(path):
    path = pathlib.Path(path)
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        return None
    if key not in _cache:
        _cache.clear()
        _cache[key] = QNet(json.loads(path.read_text(encoding="utf-8")))
    return _cache[key]


def model_path():
    import train_v6
    return train_v6.DIRECTORY / "q_net.json"


# ----- data collection -----

EPSILON = 0.12
KEEP = 0.5


def collect_one(seed):
    import ab_test
    import agent_v6
    from full_run import practice
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent({**params, **ab_test._state.get("extra", {})}, learned, 0.0, net=ab_test._state["net"])
    rng_keep = random.Random(seed)
    rows, open_rows = [], []
    last = {"hp": None}

    def close(final):
        for record, hp in open_rows:
            rows.append({**record, "y": (final - hp) / 20})
        open_rows.clear()

    def decide(state, rng):
        decision = state.get("decision")
        if decision == "combat_play":
            last["hp"] = state["player"].get("hp")
        elif open_rows and decision in ("card_reward", "map_select", "game_over", "rewards", "event_choice",
                                        "rest_site", "shop", "treasure"):
            close(DEATH if decision == "game_over" and not state.get("victory") else last["hp"])
        choice = agent.decide(state, rng)
        if decision == "combat_play" and state.get("enemies") and choice.get("action") != "use_potion":
            if rng.random() < EPSILON:
                options = [o for o in agent.legal_actions(state) if o["action"] in ("play_card", "end_turn")]
                if options:
                    choice = rng.choice(options)
                    agent.purpose = "best"
            if rng_keep.random() < KEEP:
                open_rows.append(({"s": compact(state), "a": compact_action(choice)}, state["player"].get("hp", 0)))
        return choice

    run = practice(seed, 6000, policy="combat-v8", decide=decide, persist=False, keep_trace=False, fetch_map=True)
    if open_rows and run.get("status") == "defeat":
        close(DEATH)
    return rows


def init_collect(policy, net_path, extra):
    import ab_test
    ab_test.init(policy, net_path)
    ab_test._state["extra"] = extra


def collect(games, workers, out, extra):
    from concurrent.futures import ProcessPoolExecutor
    import train_v6
    champion = train_v6.DIRECTORY / "champion_net.json"
    seeds = [f"Q8{random.randrange(10**9):09d}" for _ in range(games)]
    n = 0
    with ProcessPoolExecutor(workers, initializer=init_collect,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None,
                                       extra)) as ex, open(out, "a", encoding="utf-8") as handle:
        for rows in ex.map(collect_one, seeds, chunksize=2):
            for row in rows:
                handle.write(json.dumps(row, separators=(",", ":")) + "\n")
                n += 1
    print(f"wrote {n} rows to {out}", flush=True)


# ----- fitting -----

def fit(paths, out, hidden=512, epochs=12, lr=5e-4, batch=2048, log=print):
    import torch
    S, A, Y = [], [], []
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                S.append(encode_state(r["s"]))
                A.append(encode_action(r["s"], r["a"]))
                Y.append(r["y"])
    S, A, Y = np.stack(S), np.stack(A), np.asarray(Y, dtype=np.float32)
    rng = np.random.default_rng(0)
    test = rng.random(len(Y)) < 0.05
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    St, At, Yt = (torch.tensor(S, device=dev), torch.tensor(A, device=dev), torch.tensor(Y, device=dev))
    tr, te = torch.tensor(np.flatnonzero(~test), device=dev), torch.tensor(np.flatnonzero(test), device=dev)
    L = torch.nn.Linear
    m = torch.nn.ModuleDict({"s1": L(S.shape[1], hidden), "s2": L(hidden, hidden),
                             "q1": L(hidden + A.shape[1], hidden), "q2": L(hidden, hidden // 2),
                             "q3": L(hidden // 2, 1)}).to(dev)

    def forward(idx):
        h = torch.relu(m["s2"](torch.relu(m["s1"](St[idx]))))
        z = torch.relu(m["q2"](torch.relu(m["q1"](torch.cat([h, At[idx]], 1)))))
        return m["q3"](z).squeeze(-1)

    opt = torch.optim.AdamW(m.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    best = (float("inf"), None, 0)
    for epoch in range(epochs):
        order = tr[torch.randperm(len(tr), device=dev)]
        for s in range(0, len(order), batch):
            idx = order[s:s + batch]
            loss = torch.nn.functional.mse_loss(forward(idx), Yt[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
        sched.step()
        with torch.no_grad():
            err = float(torch.nn.functional.mse_loss(forward(te), Yt[te]))
        log(f"  epoch {epoch + 1}: held-out mse {err:.4f}")
        if err < best[0]:
            best = (err, {k: (l.weight.detach().cpu().numpy().T.tolist(), l.bias.detach().cpu().numpy().tolist())
                          for k, l in m.items()}, epoch + 1)
    report = {"rows": int(len(Y)), "held_out_mse": round(best[0], 4), "held_out_var": round(float(np.var(Y[test])), 4),
              "epoch": best[2], "hidden": hidden,
              "device": torch.cuda.get_device_name(dev) if dev.type == "cuda" else "cpu"}
    pathlib.Path(out).write_text(json.dumps({"layers": best[1], "report": report}), encoding="utf-8")
    log(json.dumps(report))
    return report


def data_dir():
    return pathlib.Path(__file__).resolve().parent.parent / ".data" / "v8"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["collect", "fit"])
    parser.add_argument("--games", type=int, default=2000)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--extra", default="{}", help="agent params for collection, e.g. '{\"q_net\": 1}'")
    parser.add_argument("--tag", default="round0")
    args = parser.parse_args()
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    if args.command == "collect":
        collect(args.games, args.workers, folder / f"{args.tag}.jsonl", json.loads(args.extra))
    else:
        fit(sorted(folder.glob("*.jsonl")), model_path())


if __name__ == "__main__":
    sys.exit(main())
