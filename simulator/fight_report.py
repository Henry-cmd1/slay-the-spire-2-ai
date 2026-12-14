"""HP lost per fight by act, room type and enemy group, on the v7 champion.

    python simulator/fight_report.py --seeds 128
"""
import argparse
import json
import pathlib
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

import ab_test
from full_run import practice
import agent_v6
import train_v6


def play(seed):
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent(params, learned, 0.0, net=ab_test._state["net"])
    names = {}

    def observe(state):
        ctx = state.get("context") or {}
        if state.get("decision") == "combat_play" and state.get("enemies"):
            names.setdefault((ctx.get("act"), ctx.get("floor")), "+".join(sorted({e["name"] for e in state["enemies"]})))
    run = practice(seed, 6000, policy="fight-report", decide=agent.decide, persist=False, keep_trace=False,
                   fetch_map=True, observe=observe)
    fights = []
    for f in run.get("fights", []):
        key = tuple(f["at"])
        fights.append({**f, "enemies": names.get(key, "?")})
    return run.get("status"), fights


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=128)
    parser.add_argument("--workers", type=int, default=24)
    args = parser.parse_args()
    champion = train_v6.DIRECTORY / "champion_net.json"
    seeds = [f"FR{i:04d}" for i in range(args.seeds)]
    with ProcessPoolExecutor(args.workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex:
        results = list(ex.map(play, seeds))
    groups = defaultdict(list)
    for status, fights in results:
        for f in fights:
            lost = f["hp_start"] - f.get("hp_end", 0)
            groups[(f["at"][0], f["room"], f["enemies"])].append((lost, f.get("hp_end", 0) <= 0))
    rows = sorted(groups.items(), key=lambda kv: -sum(x[1] for x in kv[1]) * 100 - sum(x[0] for x in kv[1]))
    for (act, room, enemies), xs in rows[:40]:
        print(f"A{act} {room:8s} n={len(xs):3d} lost={mean(x[0] for x in xs):5.1f} deaths={sum(x[1] for x in xs):3d}  {enemies}")
    pathlib.Path(train_v6.DIRECTORY.parent / "fight_report.json").write_text(json.dumps(results))


if __name__ == "__main__":
    main()
