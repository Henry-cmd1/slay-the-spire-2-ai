"""v10 data: play saved pre-fight checkpoints with the planner and log every decision WITH the draw-pile features.

Held-out fights (crc32(save) % 10 == 0) are never collected; bench.py --split holdout plays only those.
    python simulator/collect_bc2.py --fights 1500 --shuffles 3 --workers 12
"""
import argparse
import json
import os
import random
import zlib
from concurrent.futures import ProcessPoolExecutor

from gym import GYM


def held_out(save):
    """Split by game (the seed in the save name GY<seed>_<act>_<floor>.json), so no deck is in both sets."""
    return zlib.crc32(save.split("_")[0].encode("utf-8")) % 10 == 0


def init(policy, net):
    os.environ["SPIRE_COMBAT_LOG"] = str(GYM.parent / "bc2")
    os.environ["SPIRE_COMBAT_LOG_RATE"] = "1.0"
    os.environ["SPIRE_PILES"] = "1"
    import ab_test
    ab_test.init(policy, net)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fights", type=int, default=1500)
    parser.add_argument("--shuffles", type=int, default=3)
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    import bench
    import train_v6
    rows = [json.loads(l) for l in (GYM / "index.jsonl").read_text(encoding="utf-8").splitlines() if l]
    rows = [r for r in rows if not held_out(r["save"]) and "Knowledge Demon" not in r["enemies"]]
    chosen = bench.pick(rows, args.fights, random.Random(5))
    # even shuffles: the planner plays; odd shuffles: the v1 imitation net plays and the planner labels (DAgger)
    jobs = [(f["save"], {} if k % 2 == 0 else {"bc_net": 1, "dagger": 1}, 100 + k)
            for f in chosen for k in range(args.shuffles)]
    champion = train_v6.DIRECTORY / "champion_net.json"
    with ProcessPoolExecutor(args.workers, initializer=init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex:
        done = sum(1 for r in ex.map(bench.play, jobs, chunksize=4) if r is not None)
    print(json.dumps({"fights_played": done, "of": len(jobs)}))


if __name__ == "__main__":
    main()
