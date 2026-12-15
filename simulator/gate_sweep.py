"""Paired sweep of several parameter arms against one baseline on the same seeds (runs the baseline once).

    python simulator/gate_sweep.py --seeds 512 --workers 18 --a '{"avoid_elites":1}' --arms '[{"name":"T10","p":{...}}, ...]' --out .data/gates/4a.json
Results are written after every arm. Stamp: runner and build come from full_run.RUNNER_STAMP.
"""
import argparse
import json
import math
import pathlib
import time
from concurrent.futures import ProcessPoolExecutor
from statistics import mean, stdev

import ab_test
import train_v6
from full_run import RUNNER_STAMP


def summarize(ra, rb):
    ok = lambda r: r[2] in ("defeat", "victory")
    pairs = [(x, y) for x, y in zip(ra, rb) if ok(x) and ok(y)]
    xs, ys = [x for x, _ in pairs], [y for _, y in pairs]
    d = [y[0] - x[0] for x, y in pairs]
    se = stdev(d) / math.sqrt(len(d))
    return {"pairs": len(pairs), "score_a": round(mean(x[0] for x in xs), 3), "score_b": round(mean(y[0] for y in ys), 3),
            "mean_diff": round(mean(d), 3), "t": round(mean(d) / se, 2),
            "act1_a": sum(x[1] >= 1 for x in xs), "act1_b": sum(y[1] >= 1 for y in ys),
            "act2_a": sum(x[1] >= 2 for x in xs), "act2_b": sum(y[1] >= 2 for y in ys),
            "death_pct_a": ab_test.death_rates(xs), "death_pct_b": ab_test.death_rates(ys),
            "act2_entry_a": ab_test.act2_entry(xs), "act2_entry_b": ab_test.act2_entry(ys)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=512)
    ap.add_argument("--workers", type=int, default=18)
    ap.add_argument("--a", default="{}")
    ap.add_argument("--arms", required=True)
    ap.add_argument("--prefix", default="AB")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds-file", help="text/json file with one seed name per line (or a JSON list); overrides --seeds/--prefix")
    args = ap.parse_args()
    a, arms = json.loads(args.a), json.loads(args.arms)
    seeds = [f"{args.prefix}{i:04d}" for i in range(args.seeds)]
    if args.seeds_file:
        import json as _j
        txt = open(args.seeds_file, encoding="utf-8").read().strip()
        seeds = _j.loads(txt) if txt.startswith("[") else [l.strip() for l in txt.splitlines() if l.strip()]
    champion = train_v6.DIRECTORY / "champion_net.json"
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    report = {"stamp": RUNNER_STAMP, "seeds": args.seeds, "a": a, "arms": {}}
    t0 = time.time()
    with ProcessPoolExecutor(args.workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex:
        ra = list(ex.map(ab_test.play, seeds, [a] * len(seeds), chunksize=1))
        report["baseline_minutes"] = round((time.time() - t0) / 60, 1)
        report["raw_a"] = [[sd, round(r[0], 3), r[1], r[2]] for sd, r in zip(seeds, ra)]
        for arm in arms:
            rb = list(ex.map(ab_test.play, seeds, [arm["p"]] * len(seeds), chunksize=1))
            report["arms"][arm["name"]] = {"b": arm["p"], **summarize(ra, rb), "minutes": round((time.time() - t0) / 60, 1),
                                           "runs": len(seeds), "raw_b": [[sd, round(r[0], 3), r[1], r[2]] for sd, r in zip(seeds, rb)]}
            out.write_text(json.dumps(report, indent=1), encoding="utf-8")
            print(arm["name"], report["arms"][arm["name"]]["mean_diff"], report["arms"][arm["name"]]["t"], flush=True)


if __name__ == "__main__":
    main()
