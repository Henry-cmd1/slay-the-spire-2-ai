"""Compute worker for a second computer (for example a Windows gaming laptop).

Run this on the compute machine. It watches the shared records folder for jobs that
the monitor's Start training button leaves there, runs the trainer, and writes its
heartbeat and the training log back to the same folder. Before each generation it
pulls the latest code from GitHub, so pushed changes take effect without touching
the machine. See docs/REMOTE_COMPUTE.md.
"""
import argparse
from datetime import datetime, timezone
import json
import platform
import socket
import subprocess
import sys
import time

from paths import JOBS, RECORDS, ROOT, WORKER_STATUS

TRAINER = ROOT / "simulator/train_v5.py"
LOG = RECORDS / "v5/dashboard-training.log"


def now():
    return datetime.now(timezone.utc).isoformat()


def heartbeat(state, **extra):
    JOBS.mkdir(parents=True, exist_ok=True)
    payload = {"host": socket.gethostname(), "platform": platform.platform(), "state": state,
               "updated": now(), **extra}
    temporary = WORKER_STATUS.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload), encoding="utf-8")
    for _ in range(20):
        try:
            temporary.replace(WORKER_STATUS)
            return
        except PermissionError:
            time.sleep(0.25)


def pull_code(log):
    result = subprocess.run(["git", "pull", "--ff-only"], cwd=ROOT, capture_output=True, text=True)
    log.write(f"[worker {now()}] git pull: {(result.stdout or result.stderr).strip()}\n")
    log.flush()


def pending_job():
    jobs = sorted(JOBS.glob("*.job.json"))
    for path in jobs:
        try:
            return path, json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None, None


def run_job(path, job, no_pull):
    stop_file = JOBS / "stop.request"
    stop_file.unlink(missing_ok=True)
    generations = 0
    message = ""
    LOG.parent.mkdir(parents=True, exist_ok=True)
    while True:
        heartbeat("training", job=job.get("id"), generations=generations)
        with LOG.open("a", encoding="utf-8") as log:
            if not no_pull:
                pull_code(log)
            log.write(f"[worker {now()}] starting a generation on {socket.gethostname()}\n")
            log.flush()
            process = subprocess.Popen([sys.executable, "-u", str(TRAINER), "--generations", "1"],
                                       cwd=ROOT / "simulator", stdout=log, stderr=subprocess.STDOUT)
            while process.poll() is None:
                heartbeat("training", job=job.get("id"), generations=generations)
                time.sleep(10)
        generations += 1
        if process.returncode:
            message = f"Trainer exited with code {process.returncode}. See the training log."
            break
        if not job.get("continuous") or stop_file.exists():
            message = f"Finished {generations} generation(s) on {socket.gethostname()}."
            break
    stop_file.unlink(missing_ok=True)
    path.unlink(missing_ok=True)
    (JOBS / "last_result.json").write_text(json.dumps({"job": job.get("id"), "message": message,
                                                       "finished": now()}), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-pull", action="store_true", help="Do not git pull before each generation.")
    args = parser.parse_args()
    print(f"Worker watching {JOBS}", flush=True)
    while True:
        path, job = pending_job()
        if path is None:
            heartbeat("idle")
            time.sleep(5)
            continue
        print(f"Running job {job.get('id')}", flush=True)
        run_job(path, job, args.no_pull)


if __name__ == "__main__":
    main()
