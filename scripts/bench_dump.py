"""Per-fight bench results for a fixed set of fights, to diff between machines (docs/MAC_WORKER.md).

    python3 scripts/bench_dump.py --fights 50 --shuffles 2 --workers 4 --out out.jsonl
Same fights (bench.pick, seed 1), same shuffle seeds (7*k+1) as simulator/bench.py. Compare two outputs with:
    diff <(sort a.jsonl) <(sort b.jsonl)
"""
import argparse, json, random, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "simulator"))
import ab_test, bench, train_v6  # noqa: E402
from gym import GYM  # noqa: E402

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--fights", type=int, default=50); p.add_argument("--shuffles", type=int, default=2)
    p.add_argument("--workers", type=int, default=4); p.add_argument("--out", required=True)
    a = p.parse_args()
    fights = [json.loads(l) for l in (GYM / "index.jsonl").read_text(encoding="utf-8").splitlines() if l]
    chosen = bench.pick(fights, a.fights, random.Random(1))
    jobs = [(f["save"], k) for f in chosen for k in range(a.shuffles)]
    champion = train_v6.DIRECTORY / "champion_net.json"
    with ProcessPoolExecutor(a.workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex:
        res = list(ex.map(bench.play, [(s, {}, 7 * k + 1) for s, k in jobs], chunksize=1))
    with open(a.out, "w") as f:
        for (s, k), r in zip(jobs, res):
            f.write(json.dumps({"save": s, "shuffle": k, **(r or {"lost": None, "died": None})}) + "\n")
    print(sum(r is not None for r in res), "of", len(res), "valid")
