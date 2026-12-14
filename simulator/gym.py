"""Fight gym (v8): saved hard fights, replayed with paired alternatives to label play quality.

1. `saves`: champion games write a pre-room checkpoint at the start of every elite, boss and
   Act 2+ fight (.data/gym/saves, index in .data/gym/index.jsonl).
2. `label`: for a saved fight, play it with the champion; at sampled decisions try the
   planner's top candidates, each finished by the champion from the same replayed state with
   the same draw-pile shuffles. The differences between candidates are causal (same state,
   same future randomness), unlike single-trajectory labels.
3. `fit`: an advantage model A(state, action) = HP vs the planner's own choice, on the GPU.
   Agent params: "gym_net": 1 and "gym_weight" add it to the planner's score.

    python simulator/gym.py saves --games 400 --workers 24
    python simulator/gym.py label --fights 300 --workers 24
    python simulator/gym.py fit
"""
import argparse
import json
import pathlib
import random
import shutil
import sys

import numpy as np

import combat_v8
from engine import Engine
from fight_search import AFTER_FIGHT, DEATH, FightSearch, replay_to

GYM = pathlib.Path(__file__).resolve().parent.parent / ".data" / "gym"
SAVES = GYM / "saves"


# ----- 1. saves -----

def quota_for(act, room):
    """bench_set_v2 quotas (docs/specs/bench_coverage.md): saves per encounter."""
    if room in ("Boss", "Elite"):
        return 60
    return 40 if act >= 2 else 30


def key_of(act, room, enemies):
    return f"{act}|{room}|{'+'.join(sorted(set(enemies)))}"


class SaveCatcher(FightSearch):
    def __init__(self, make_agent, seed, counts=None):
        super().__init__(make_agent, shuffles=0, rooms=("Elite", "Boss", "Monster"), variants=[{}])
        self.seed, self.state, self.saved = seed, None, []
        self.counts = counts  # None: the old rule (elites, bosses, Act 2+ hallways); else quota mode

    def wants(self, state):
        ctx = state.get("context") or {}
        room = ctx.get("room_type")
        if self.counts is None:
            ok = room in ("Elite", "Boss") or (room == "Monster" and ctx.get("act", 1) >= 2)
        else:
            act = ctx.get("act", 1)
            key = key_of(act, room, [e["name"] for e in state.get("enemies") or []])
            ok = room in ("Elite", "Boss", "Monster") and self.counts.get(key, 0) < quota_for(act, room)
            if ok:
                self.counts[key] = self.counts.get(key, 0) + 1
        if ok:
            self.state = state
        return ok

    def search(self, save_path):
        ctx = self.state["context"]
        name = f"{self.seed}_{ctx.get('act')}_{ctx.get('floor')}.json"
        shutil.copy(save_path, SAVES / name)
        player = self.state["player"]
        self.saved.append({"save": name, "act": ctx.get("act"), "act_name": ctx.get("act_name"),
                           "floor": ctx.get("floor"), "room": ctx.get("room_type"), "hp": player["hp"],
                           "max_hp": player.get("max_hp"), "deck": len(player.get("deck") or []),
                           "source": "natural",
                           "enemies": sorted(e["name"] for e in self.state["enemies"])})
        return {}


def saves_one(job):
    seed, counts = job if isinstance(job, tuple) else (job, None)
    import ab_test
    import agent_v6
    from full_run import practice
    params, learned = ab_test._state["policy"]
    make = lambda v: agent_v6.Agent({**params, **v}, learned, 0.0, net=ab_test._state["net"])
    catcher = SaveCatcher(make, seed, counts)
    practice(seed, 6000, policy="gym", decide=catcher.decide, persist=False, keep_trace=False, fetch_map=True,
             fight_search=catcher)
    return catcher.saved


# ----- 2. labels -----

def shuffled_ids(state, rng):
    ids = [(c.get("id") or "").split(".", 1)[-1] for c in (state.get("player") or {}).get("deck") or []]
    rng.shuffle(ids)
    return ids


def finish(engine, state, agent, rng):
    hp = None
    for _ in range(400):
        decision = state.get("decision")
        if decision in AFTER_FIGHT or state.get("type") == "error":
            break
        if decision == "combat_play":
            hp = (state.get("player") or {}).get("hp", 0)
        state = engine.send(agent.decide(state, rng))
    if state.get("decision") == "game_over" and not state.get("victory"):
        return DEATH
    if state.get("decision") not in AFTER_FIGHT or hp is None:
        return None
    return hp


def candidates(agent, state, top=3):
    import turn_planner
    options = agent.legal_actions(state)
    p = agent.p
    if p["fight_model"] >= 0.5:
        p = {**p, **agent.fight_estimates(state)}
    scores = turn_planner.rank_turn(state, options, p)
    ranked = sorted(range(len(options)), key=lambda i: -scores[i])
    return [options[i] for i in ranked if options[i]["action"] in ("play_card", "end_turn")][:top]


def value_of(save, prefix, first_ids, live, candidate, make_agent, shuffle_seed):
    rng = random.Random(shuffle_seed)
    engine = Engine()
    try:
        state = replay_to(engine, save, [])
        engine.send({"cmd": "set_draw_order", "cards": first_ids})
        for request in prefix:
            state = engine.send(request)
        if not prefix:
            state = engine.send({"cmd": "get_state"})
        if (state.get("player") or {}).get("hp") != live["player"]["hp"] or \
                [c["name"] for c in state.get("hand") or []] != [c["name"] for c in live.get("hand") or []]:
            return None
        state = engine.send(candidate)
        if state.get("decision") == "combat_play":
            engine.send({"cmd": "set_draw_order", "cards": shuffled_ids(state, rng)})
            state = engine.send({"cmd": "get_state"})
        agent = make_agent()
        agent.purpose = "best"
        return finish(engine, state, agent, rng)
    except (RuntimeError, OSError, KeyError, ValueError, TypeError):
        return None
    finally:
        engine.close()


def label_one(args):
    save, seed, decisions, shuffles = args
    import ab_test
    import agent_v6
    params, learned = ab_test._state["policy"]
    make = lambda: agent_v6.Agent(params, learned, 0.0, net=ab_test._state["net"])
    rng = random.Random(seed)
    agent = make()
    engine = Engine()
    rows = []
    try:
        state = replay_to(engine, save, [])
        if state.get("decision") != "combat_play":
            return rows
        first_ids = shuffled_ids(state, rng)
        engine.send({"cmd": "set_draw_order", "cards": first_ids})
        state = engine.send({"cmd": "get_state"})
        prefix, steps = [], 0
        while state.get("decision") not in AFTER_FIGHT and state.get("type") != "error" and steps < 300:
            steps += 1
            request = agent.decide(state, rng)
            if (state.get("decision") == "combat_play" and len(rows) < decisions and rng.random() < 0.35
                    and request.get("action") != "use_potion"):
                cands = candidates(agent, state)
                if request in cands and len(cands) >= 2:
                    values = []
                    for c in cands:
                        vs = [value_of(save, prefix, first_ids, state, c, make, 1000 * seed + k)
                              for k in range(shuffles)]
                        values.append(None if any(v is None for v in vs) else sum(vs) / len(vs))
                    if all(v is not None for v in values):
                        rows.append({"s": combat_v8.compact(state), "cands": [combat_v8.compact_action(c) for c in cands],
                                     "values": values, "chosen": cands.index(request), "save": pathlib.Path(save).name})
            prefix.append(request)
            state = engine.send(request)
    except (RuntimeError, OSError, KeyError, ValueError, TypeError):
        pass
    finally:
        engine.close()
    return rows


# ----- 3. advantage model -----

def fit(path, out, hidden=512, epochs=40, lr=5e-4, log=print):
    import torch
    S, A, Y, G = [], [], [], []
    with open(path, encoding="utf-8") as handle:
        for g, line in enumerate(handle):
            r = json.loads(line)
            base = r["values"][r["chosen"]]
            s = combat_v8.encode_state(r["s"])
            for a, v in zip(r["cands"], r["values"]):
                S.append(s)
                A.append(combat_v8.encode_action(r["s"], a))
                Y.append(max(-40.0, min(40.0, v - base)) / 20)
                G.append(g)
    S, A, Y, G = np.stack(S), np.stack(A), np.asarray(Y, dtype=np.float32), np.asarray(G)
    rng = np.random.default_rng(0)
    held = rng.random(G.max() + 1) < 0.1
    test = held[G]
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    St, At, Yt = (torch.tensor(x, device=dev) for x in (S, A, Y))
    tr, te = torch.tensor(np.flatnonzero(~test), device=dev), torch.tensor(np.flatnonzero(test), device=dev)
    L = torch.nn.Linear
    m = torch.nn.ModuleDict({"s1": L(S.shape[1], hidden), "s2": L(hidden, hidden),
                             "q1": L(hidden + A.shape[1], hidden), "q2": L(hidden, hidden // 2),
                             "q3": L(hidden // 2, 1)}).to(dev)
    drop = torch.nn.Dropout(0.2)

    def forward(idx):
        h = torch.relu(m["s2"](drop(torch.relu(m["s1"](St[idx])))))
        z = torch.relu(m["q2"](drop(torch.relu(m["q1"](torch.cat([h, At[idx]], 1))))))
        return m["q3"](z).squeeze(-1)

    opt = torch.optim.AdamW(m.parameters(), lr=lr, weight_decay=1e-3)
    best = (float("inf"), None, 0)
    for epoch in range(epochs):
        m.train()
        order = tr[torch.randperm(len(tr), device=dev)]
        for s in range(0, len(order), 512):
            idx = order[s:s + 512]
            loss = torch.nn.functional.mse_loss(forward(idx), Yt[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
        m.eval()
        with torch.no_grad():
            err = float(torch.nn.functional.mse_loss(forward(te), Yt[te]))
        if err < best[0]:
            best = (err, {k: (l.weight.detach().cpu().numpy().T.tolist(), l.bias.detach().cpu().numpy().tolist())
                          for k, l in m.items()}, epoch + 1)
    report = {"decisions": int(G.max() + 1), "rows": int(len(Y)), "held_out_mse": round(best[0], 4),
              "held_out_var": round(float(Y[test].var()), 4), "zero_mse": round(float((Y[test] ** 2).mean()), 4),
              "epoch": best[2]}
    pathlib.Path(out).write_text(json.dumps({"layers": best[1], "report": report}), encoding="utf-8")
    log(json.dumps(report))


def model_path():
    import train_v6
    return train_v6.DIRECTORY / "gym_net.json"


def quota_counts():
    counts = {}
    index = GYM / "index.jsonl"
    if index.exists():
        for line in index.read_text(encoding="utf-8").splitlines():
            if line:
                row = json.loads(line)
                key = key_of(row["act"], row["room"], row["enemies"])
                counts[key] = counts.get(key, 0) + 1
    return counts


def collect_quota(args, ex_init):
    """Games in batches; every batch sees the current per-encounter counts (old saves are kept and counted)."""
    import time
    from concurrent.futures import ProcessPoolExecutor
    import ab_test
    started = time.time()
    games = 0
    with ProcessPoolExecutor(args.workers, initializer=ab_test.init, initargs=ex_init) as ex:
        while time.time() - started < args.hours * 3600 and not (GYM / "STOP").exists():
            counts = quota_counts()
            seeds = [f"GQ{random.randrange(10**9):09d}" for _ in range(args.workers * 2)]
            jobs = [(seed, dict(counts)) for seed in seeds]
            with (GYM / "index.jsonl").open("a", encoding="utf-8") as index:
                for saved in ex.map(saves_one, jobs):
                    for row in saved:
                        index.write(json.dumps(row) + "\n")
                    index.flush()
            games += len(seeds)
            counts = quota_counts()
            short = sum(1 for k, v in counts.items() if v < quota_for(int(k.split("|")[0]), k.split("|")[1]))
            print(f"games {games}: {len(counts)} encounters, {short} below quota", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["saves", "saves2", "label", "fit"])
    parser.add_argument("--hours", type=float, default=2.0, help="saves2: stop after this long")
    parser.add_argument("--games", type=int, default=400)
    parser.add_argument("--fights", type=int, default=300)
    parser.add_argument("--decisions", type=int, default=6)
    parser.add_argument("--shuffles", type=int, default=2)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--hard", action="store_true", help="label only elites, bosses and Act 2 killers")
    args = parser.parse_args()
    from concurrent.futures import ProcessPoolExecutor
    import ab_test
    import train_v6
    SAVES.mkdir(parents=True, exist_ok=True)
    champion = train_v6.DIRECTORY / "champion_net.json"
    init = (train_v6.base_policy(), str(champion) if champion.exists() else None)
    if args.command == "saves":
        seeds = [f"GY{random.randrange(10**9):09d}" for _ in range(args.games)]
        with ProcessPoolExecutor(args.workers, initializer=ab_test.init, initargs=init) as ex, \
                (GYM / "index.jsonl").open("a", encoding="utf-8") as index:
            for saved in ex.map(saves_one, seeds):
                for row in saved:
                    index.write(json.dumps(row) + "\n")
                index.flush()
    elif args.command == "saves2":
        collect_quota(args, ex_init=init)
    elif args.command == "label":
        fights = [json.loads(l) for l in (GYM / "index.jsonl").read_text(encoding="utf-8").splitlines() if l]
        done = set()
        labels = GYM / "labels.jsonl"
        if labels.exists():
            done = {json.loads(l).get("save") for l in labels.read_text(encoding="utf-8").splitlines() if l}
        fights = [f for f in fights if f["save"] not in done]
        random.shuffle(fights)
        jobs = [(str(SAVES / f["save"]), random.randrange(10**6), args.decisions, args.shuffles)
                for f in fights[:args.fights]]
        n = 0
        with ProcessPoolExecutor(args.workers, initializer=ab_test.init, initargs=init) as ex, \
                labels.open("a", encoding="utf-8") as out:
            for rows in ex.map(label_one, jobs):
                for row in rows:
                    out.write(json.dumps(row, separators=(",", ":")) + "\n")
                    n += 1
                out.flush()
        print(f"labelled {n} decisions", flush=True)
    else:
        fit(GYM / "labels.jsonl", model_path())


if __name__ == "__main__":
    sys.exit(main())
