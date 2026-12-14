"""Tune v5's combat, healing and routing weights under the v7 deck-building champion.

v5's weights were tuned for v5's own decks. v7 builds different decks, so the turn
planner's risk and fight-length weights may no longer fit. Cross-entropy method:

1. Sample candidates around the current mean (relative noise per weight).
2. Play every candidate on the same seeds (common random numbers make differences clearer).
3. Move the mean toward the best quarter, shrink the noise.
4. Finally, a paired test on fresh seeds. Only if the tuned weights win (t > 2) are they
   written to records/v6/params_override.json, which train_v6.base_policy merges in.

    python simulator/tune_v7.py --iterations 8 --population 12 --seeds 48
"""
import argparse
import json
import math
import pathlib
import random
from concurrent.futures import ProcessPoolExecutor
from statistics import mean, stdev

import ab_test
import train_v6
from train_boss import save

TUNED = ["risk", "risk_low_hp", "low_hp_line", "kill_bonus", "future_weight", "future_block", "intent_weight",
         "dpt_scale", "hit_base", "hit_per_act", "power_default", "draw_value", "vulnerable_bonus",
         "potion_danger", "heal_fraction", "boss_heal_fraction", "elite_hp_fraction", "map_elite", "map_rest",
         "elite_bonus"]
OVERRIDE = train_v6.DIRECTORY / "params_override.json"
LOG = train_v6.DIRECTORY / "tune_v7.log"


def log(line):
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def scores(executor, overrides, seeds):
    results = list(executor.map(ab_test.play, seeds, [overrides] * len(seeds)))
    return [r[0] for r in results]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=8)
    parser.add_argument("--population", type=int, default=12)
    parser.add_argument("--seeds", type=int, default=48)
    parser.add_argument("--final-seeds", type=int, default=256)
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--sigma", type=float, default=0.2)
    args = parser.parse_args()
    params, _ = train_v6.base_policy()
    full = {**train_v6.agent_v6.DEFAULTS, **params}
    start = {k: float(full[k]) for k in TUNED}
    mean_ = dict(start)
    # Noise is relative, so a negative weight (map_elite) keeps its sign.
    sign = {k: -1.0 if start[k] < 0 else 1.0 for k in TUNED}
    sigma = {k: args.sigma for k in TUNED}  # relative
    rng = random.Random(7)
    champion = train_v6.DIRECTORY / "champion_net.json"
    init_args = (train_v6.base_policy(), str(champion) if champion.exists() else None)
    with ProcessPoolExecutor(args.workers, initializer=ab_test.init, initargs=init_args) as ex:
        for it in range(args.iterations):
            seeds = [f"TUNE{it:02d}S{i:03d}" for i in range(args.seeds)]
            candidates = [dict(mean_)]
            for _ in range(args.population - 1):
                candidates.append({k: mean_[k] * math.exp(rng.gauss(0, sigma[k])) for k in TUNED})
            results = []
            for c in candidates:
                results.append((mean(scores(ex, c, seeds)), c))
            results.sort(key=lambda r: r[0], reverse=True)
            elite = [c for _, c in results[:max(2, args.population // 4)]]
            for k in TUNED:
                logs = [math.log(max(1e-6, sign[k] * c[k])) for c in elite]
                mean_[k] = sign[k] * math.exp(mean(logs))
                sigma[k] = max(0.05, 0.7 * sigma[k] + 0.3 * (stdev(logs) if len(logs) > 1 else sigma[k]))
            log(json.dumps({"iteration": it + 1, "best": round(results[0][0], 3),
                            "current_mean_score": round([s for s, c in results if c is candidates[0]][0], 3),
                            "mean": {k: round(v, 3) for k, v in mean_.items()}}))
        final_seeds = [f"TUNEFINAL{i:04d}" for i in range(args.final_seeds)]
        a = scores(ex, start, final_seeds)
        b = scores(ex, mean_, final_seeds)
    diffs = [y - x for x, y in zip(a, b)]
    se = stdev(diffs) / math.sqrt(len(diffs))
    t = mean(diffs) / se if se else 0.0
    result = {"before": round(mean(a), 3), "after": round(mean(b), 3), "mean_diff": round(mean(diffs), 3),
              "t": round(t, 2), "seeds": len(final_seeds), "params": {k: round(v, 4) for k, v in mean_.items()}}
    log("Final " + json.dumps(result))
    if t > 2:
        current = json.loads(OVERRIDE.read_text(encoding="utf-8")) if OVERRIDE.exists() else {}
        save(OVERRIDE, {**current, **result["params"]})
        log(f"Adopted: wrote {OVERRIDE}")
    else:
        log("Not adopted (needs t > 2).")


if __name__ == "__main__":
    main()
