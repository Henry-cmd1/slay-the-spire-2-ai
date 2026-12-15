"""Throughput benchmark: whole games per hour for several worker counts.

    python3 scripts/mac_bench.py --workers 1 2 4 --seconds 120
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "simulator"))
import ab_test  # noqa: E402
import train_v6  # noqa: E402


def thermal():
    import subprocess
    out = subprocess.run(["pmset", "-g", "therm"], capture_output=True, text=True).stdout
    return " ".join(out.split())[:160]


def run(workers, seconds, prefix):
    done, errors, t0 = 0, 0, time.time()
    n = 0
    with ProcessPoolExecutor(workers, initializer=ab_test.init, initargs=(train_v6.base_policy(), None)) as ex:
        pending = set()
        while time.time() - t0 < seconds:
            while len(pending) < workers:
                pending.add(ex.submit(ab_test.play, f"{prefix}{workers}-{n:05d}", {})); n += 1
            finished, pending = wait(pending, timeout=5, return_when=FIRST_COMPLETED)
            for f in finished:
                try:
                    r = f.result()
                    done += 1; errors += r[2] not in ("defeat", "victory")
                except Exception:
                    errors += 1
        elapsed = time.time() - t0
        for f in pending:
            f.cancel()
    return {"workers": workers, "games": done, "errors": errors, "seconds": round(elapsed),
            "games_per_hour": round(done / elapsed * 3600), "sec_per_game_per_worker": round(elapsed * workers / max(1, done), 1),
            "thermal": thermal()}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4, 6, 8])
    p.add_argument("--seconds", type=int, default=120)
    p.add_argument("--prefix", default="MBENCH")
    a = p.parse_args()
    for w in a.workers:
        print(json.dumps(run(w, a.seconds, a.prefix)), flush=True)
