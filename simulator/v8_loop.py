"""v8 continuous training loop (replaces the v6 worker loop; started by the supervisor task).

Each cycle, with no idle gap (v9 order: Rewind Doctor, seed search, matchup, combat net; a v6/v7 generation only every 8th cycle):
  1. one v6/v7 generation: 1,000 self-play games, value-network fit on the GPU (it also reads
     the per-seed search branches in .data/v6), champion gate on the 128 fixed seeds;
  2. per-seed deck search on fresh seeds (Act 2 deaths): same-seed comparisons of card picks;
  3. matchup data from champion games, then a matchup-model fit on the GPU.
Results are written locally (records-local) and mirrored to the shared Drive folder.
Create records-local/v8_loop.stop to stop after the current step.
"""
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

import publish_live
import worker
from paths import CONFIG, NO_WINDOW

ROOT = worker.ROOT
LOCAL = worker.LOCAL
MODEL = "v6"
STOP = LOCAL / "v8_loop.stop"
WORKERS = str(CONFIG.get("workers", 24))


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def share(force=False):
    """Results to the GitHub `live` branch (every 5 minutes, and after each step)."""
    try:
        publish_live.publish(min_interval=0 if force else 300)
    except Exception:  # publishing must never stop training
        pass


CODE = [ROOT / "simulator" / name for name in ("v8_loop.py", "publish_live.py", "worker.py")]
STARTED = {path: path.stat().st_mtime for path in CODE}


def code_changed():
    """Exit between steps after an update; the supervisor restarts the loop with the new code."""
    return any(path.stat().st_mtime != stamp for path, stamp in STARTED.items())


def step(name, args, log):
    log.write(f"[v8 loop {now()}] {name}: {' '.join(args)}\n")
    log.flush()
    env = {**os.environ, "SPIRE_RECORDS": str(LOCAL)}
    if name in ("generation", "rewind doctor", "seed search"):  # v10 data: planner combat decisions
        env["SPIRE_COMBAT_LOG"] = str(ROOT / ".data" / "bc")
    process = subprocess.Popen([sys.executable, "-u", *args], cwd=ROOT / "simulator", stdout=log,
                               stderr=subprocess.STDOUT, env=env, **NO_WINDOW)
    last = 0.0
    while process.poll() is None:
        worker.heartbeat("training", model="v9-data-loop", step=name)
        if time.monotonic() - last > 60:
            worker.mirror(MODEL)
            share()
            last = time.monotonic()
        time.sleep(10)
    worker.mirror(MODEL)
    share(force=True)
    log.write(f"[v8 loop {now()}] {name} exited {process.returncode}\n")
    log.flush()
    return process.returncode


def main():
    worker.seed_local(MODEL)
    log_path = LOCAL / MODEL / "dashboard-training.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    cycle = 0
    while not STOP.exists() and not code_changed():
        cycle += 1
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M")
        with log_path.open("a", encoding="utf-8") as log:
            worker.install_requirements(log)
            worker.rebuild_if_needed(log)
            # v9 (2026-12-14): compute goes to the new data the plan needs, not to more generations
            # of the old design (it stalled at the same gate for 50+ generations). One old-style
            # generation every 8 cycles keeps the champion gate and value net current.
            steps = [
                ("rewind doctor", ["rewind.py", "--seeds", "120", "--workers", WORKERS, "--tag", stamp]),
                ("seed search", ["seed_search.py", "--seeds", "48", "--rewards", "8", "--workers", WORKERS,
                                 "--tag", stamp]),
                ("matchup data", ["matchup.py", "collect", "--games", "300", "--workers", WORKERS, "--tag", stamp]),
                ("matchup fit", ["matchup.py", "fit"]),
                ("combat imitation fit (GPU)", ["combat_bc.py"]),
            ]
            if cycle % 8 == 0:
                steps.insert(0, ("generation", ["train_v6.py", "--generations", "1"]))
            for name, args in steps:
                if STOP.exists() or code_changed():
                    break
                step(name, args, log)
        worker.trim_log(log_path)
    worker.heartbeat("idle", model="v9-data-loop")


if __name__ == "__main__":
    main()
