"""Fight bench: gate combat changes on paired per-fight results (docs/RESEARCH.md item 1).

Each saved pre-fight checkpoint (.data/gym/saves, from `gym.py saves`) is played by policy A
and policy B with the same draw-pile shuffles, so the only difference is the play. Reports
death rate and HP lost per fight, paired, overall and by encounter.

    python simulator/bench.py --fights 600 --shuffles 4 --b '{"q_net": 1}'
    python simulator/bench.py --b '{}'          # A vs A: must show no difference
"""
import argparse
import json
import math
import random
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from statistics import mean, stdev

from engine import Engine
from fight_search import AFTER_FIGHT, replay_to
from gym import GYM, SAVES, shuffled_ids


def play(args):
    save, overrides, shuffle_seed = args
    import ab_test
    import agent_v6
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent({**params, **overrides}, learned, 0.0, net=ab_test._state["net"])
    rng = random.Random(shuffle_seed)
    engine = Engine()
    try:
        state = replay_to(engine, str(SAVES / save), [])
        if state.get("decision") != "combat_play":
            return None
        start = state["player"]["hp"]
        engine.send({"cmd": "set_draw_order", "cards": shuffled_ids(state, rng)})
        state = engine.send({"cmd": "get_state"})
        hp = start
        for _ in range(400):
            decision = state.get("decision")
            if decision in AFTER_FIGHT or state.get("type") == "error":
                break
            if decision == "combat_play":
                hp = state["player"]["hp"]
            state = engine.send(agent.decide(state, rng))
        if state.get("type") == "error" or state.get("decision") not in AFTER_FIGHT:
            return None
        died = state.get("decision") == "game_over" and not state.get("victory")
        return {"died": died, "lost": start if died else start - hp}
    except (RuntimeError, OSError, KeyError, ValueError, TypeError):
        return None
    finally:
        engine.close()


def pick(fights, n, rng):
    """Stratified: every elite and boss first, then Act 2+ hallway fights, by encounter."""
    by = defaultdict(list)
    for f in fights:
        by[(f["room"], f["act"] if f["room"] != "Monster" else "+".join(f["enemies"]))].append(f)
    groups = list(by.values())
    for g in groups:
        rng.shuffle(g)
    out = []
    while len(out) < n and any(groups):
        for g in groups:
            if g and len(out) < n:
                out.append(g.pop())
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fights", type=int, default=600)
    parser.add_argument("--shuffles", type=int, default=4)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--a", default="{}")
    parser.add_argument("--b", required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--split", choices=["all", "holdout"], default="all")
    args = parser.parse_args()
    import ab_test
    import train_v6
    rng = random.Random(args.seed)
    fights = [json.loads(l) for l in (GYM / "index.jsonl").read_text(encoding="utf-8").splitlines() if l]
    if args.split == "holdout":   # fights the imitation nets never trained on (collect_bc2.held_out)
        import collect_bc2
        fights = [f for f in fights if collect_bc2.held_out(f["save"])]
    fights = [f for f in fights if "Knowledge Demon" not in f["enemies"] or True]
    chosen = pick(fights, args.fights, rng)
    a, b = json.loads(args.a), json.loads(args.b)
    jobs = [(f["save"], k) for f in chosen for k in range(args.shuffles)]
    champion = train_v6.DIRECTORY / "champion_net.json"
    with ProcessPoolExecutor(args.workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex:
        ra = list(ex.map(play, [(s, a, 7 * k + 1) for s, k in jobs], chunksize=4))
        rb = list(ex.map(play, [(s, b, 7 * k + 1) for s, k in jobs], chunksize=4))
    meta = {f["save"]: f for f in chosen}
    pairs = [(meta[s], x, y) for (s, _), x, y in zip(jobs, ra, rb) if x is not None and y is not None]
    diff = [y["lost"] - x["lost"] for _, x, y in pairs]
    se = stdev(diff) / math.sqrt(len(diff)) if len(diff) > 1 else 0
    report = {"a": a, "b": b, "pairs": len(pairs), "of": len(jobs),
              "lost_a": round(mean(x["lost"] for _, x, _ in pairs), 2),
              "lost_b": round(mean(y["lost"] for _, _, y in pairs), 2),
              "lost_diff": round(mean(diff), 2), "t": round(mean(diff) / se, 2) if se else 0.0,
              "deaths_a": sum(x["died"] for _, x, _ in pairs), "deaths_b": sum(y["died"] for _, _, y in pairs)}
    groups = defaultdict(list)
    for f, x, y in pairs:
        key = f"{f['room']} " + ("+".join(f["enemies"]) if f["room"] != "Boss" else f["enemies"][0])
        groups[key].append(y["lost"] - x["lost"])
    report["by_encounter"] = {k: [len(v), round(mean(v), 1)] for k, v in
                              sorted(groups.items(), key=lambda kv: mean(kv[1])) if len(v) >= 8}
    print(json.dumps(report), flush=True)
    with (GYM / "bench_results.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps(report) + "\n")


if __name__ == "__main__":
    main()
