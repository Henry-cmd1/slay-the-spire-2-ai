"""Compare policies on the same full-game seeds (a quick, paired A/B test)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json
import math
from statistics import mean, stdev

from full_run import practice


def game_score(run):
    """Whole-game progress: about 1 point per act climbed, plus bonuses for bosses and the win."""
    return (run.get("total_floor", 0) / 17 + 1.0 * run.get("acts_cleared", 0)
            + 3.0 * (run["status"] == "victory"))


def play_all(make_decide, seeds, workers=6, policy="compare"):
    def one(seed):
        return practice(seed, 6000, policy=policy, decide=make_decide(), persist=False, fetch_map=True)
    with ThreadPoolExecutor(workers) as executor:
        return list(executor.map(one, seeds))


def report(name, runs):
    acts = Counter(r.get("acts_cleared", 0) for r in runs)
    return {"policy": name, "runs": len(runs), "score": round(mean(map(game_score, runs)), 3),
            "mean_total_floor": round(mean(r.get("total_floor", 0) for r in runs), 2),
            "act1_clears": sum(v for k, v in acts.items() if k >= 1),
            "act2_clears": sum(v for k, v in acts.items() if k >= 2),
            "victories": sum(r["status"] == "victory" for r in runs),
            "errors": sum(r["status"] == "error" for r in runs)}


def paired(a_runs, b_runs):
    diffs = [game_score(b) - game_score(a) for a, b in zip(a_runs, b_runs)]
    se = stdev(diffs) / math.sqrt(len(diffs)) if len(diffs) > 1 else float("inf")
    return {"mean_diff": round(mean(diffs), 3), "std_error": round(se, 3),
            "t": round(mean(diffs) / se, 2) if se else 0.0}


def main():
    import agent_v5
    import train_tuner
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=64)
    parser.add_argument("--prefix", default="COMPARE")
    args = parser.parse_args()
    seeds = [f"{args.prefix}{i:04d}" for i in range(args.seeds)]
    v4 = play_all(lambda: train_tuner.Agent({}).decide, seeds)
    v5 = play_all(lambda: agent_v5.Agent().decide, seeds)
    print(json.dumps(report("v4", v4)))
    print(json.dumps(report("v5", v5)))
    print(json.dumps(paired(v4, v5)))


if __name__ == "__main__":
    main()
