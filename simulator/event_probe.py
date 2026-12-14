"""Twice-replay test of every event option (docs/specs/bench_coverage.md, update item 4).

Plays each seed twice with the champion, but picks event options at random (same choice both
times). At the first state that differs between the two plays, if it follows an event option the
(event, option title) is a suspect. Writes docs/data/replay_unsafe_events.json:
options with at least one divergence and the samples seen without one.

    python simulator/event_probe.py --seeds 100 --workers 10
"""
import argparse
import json
import pathlib
import random
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import ab_test
import agent_v6
import train_v6
from audit import digest
from full_run import action, practice

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data" / "replay_unsafe_events.json"


def play(seed):
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent(params, learned, 0.0, net=ab_test._state["net"])
    chooser = random.Random(seed + "ev")
    trace = []  # (digest, event option chosen at this state or None)

    def decide(state, rng):
        request = agent.decide(state, rng)
        picked = None
        if state.get("decision") == "event_choice" and state.get("event_name") != "Neow":
            options = [o for o in state.get("options", []) if not o.get("is_locked") and o.get("is_enabled", True)]
            if options:
                o = chooser.choice(options)
                request = action("choose_option", option_index=o["index"])
                picked = (state.get("event_name"), o.get("title"))
        trace.append((digest(state), picked))
        return request

    practice(seed, 6000, policy="probe", decide=decide, persist=False, keep_trace=False, fetch_map=True)
    return trace


def pair(seed):
    return seed, play(seed), play(seed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    champion = train_v6.DIRECTORY / "champion_net.json"
    seeds = [f"EVP{i:04d}" for i in range(args.seeds)]
    ok, bad, other = defaultdict(int), defaultdict(int), 0
    with ProcessPoolExecutor(args.workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion))) as ex:
        for seed, a, b in ex.map(pair, seeds):
            for i, (x, y) in enumerate(zip(a, b)):
                picked = x[1]
                if x[0] != y[0]:
                    # the state differs: blame the last event option within 3 states before it
                    cause = next((a[j][1] for j in range(i - 1, max(-1, i - 4), -1) if a[j][1]), None)
                    if cause:
                        bad["|".join(map(str, cause))] += 1
                    else:
                        other += 1
                    break
                if picked:
                    ok["|".join(map(str, picked))] += 1
    result = {"unsafe": sorted(bad), "diverged": dict(bad), "clean": dict(ok), "diverged_elsewhere": other,
              "seeds": args.seeds}
    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("unsafe", "diverged", "diverged_elsewhere")}, indent=1))
    print(len(ok), "options seen clean")


if __name__ == "__main__":
    main()
