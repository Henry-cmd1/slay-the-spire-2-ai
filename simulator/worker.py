"""Compute worker for a second computer (for example a Windows gaming laptop).

Run this on the compute machine. It watches the shared records folder for jobs that
the monitor's Start training button leaves there, runs the trainer, and writes its
heartbeat and the training log back to the same folder. Before each generation it
pulls the latest code from GitHub, so pushed changes take effect without touching
the machine. See docs/REMOTE_COMPUTE.md.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
import time

from paths import ACTIVE_MODEL, JOBS, MODELS, RECORDS, ROOT, WORKER_STATUS

STARTED_WITH = Path(__file__).read_bytes()


def restart_if_updated():
    """After a git pull changed this file, start the new version. The job file stays in
    place, so the new worker continues the same job."""
    if Path(__file__).read_bytes() == STARTED_WITH:
        return
    print("worker.py changed; restarting", flush=True)
    if os.name == "nt":
        sys.exit(3)  # the scheduled task restarts the worker a minute later
    os.execv(sys.executable, [sys.executable] + sys.argv)
LOG_LIMIT = 2_000_000        # bytes; older log lines are dropped so the shared folder stays small


def trim_log(log_path):
    """Keep only the newest part of a long training log."""
    try:
        if log_path.stat().st_size > LOG_LIMIT:
            tail = log_path.read_bytes()[-LOG_LIMIT // 4:]
            log_path.write_bytes(tail[tail.find(b"\n") + 1:])
    except OSError:
        pass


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


def install_requirements(log):
    """Install Python packages listed in requirements.txt when that file changed."""
    requirements = ROOT / "requirements.txt"
    if not requirements.exists():
        return
    stamp = ROOT / ".headless/requirements.sha256"
    current = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if stamp.exists() and stamp.read_text(encoding="utf-8").strip() == current:
        return
    log.write(f"[worker {now()}] installing requirements.txt\n")
    log.flush()
    result = subprocess.run([sys.executable, "-m", "pip", "install", "--user", "-q", "-r", str(requirements)],
                            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode == 0:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text(current, encoding="utf-8")


def rebuild_if_needed(log):
    """Rebuild the game runner when setup_headless.py changed since the last build."""
    stamp = ROOT / ".headless/setup.sha256"
    current = hashlib.sha256((ROOT / "simulator/setup_headless.py").read_bytes()).hexdigest()
    if stamp.exists() and stamp.read_text(encoding="utf-8").strip() == current:
        return
    log.write(f"[worker {now()}] rebuilding the game runner\n")
    log.flush()
    subprocess.run([sys.executable, "-u", str(ROOT / "simulator/setup_headless.py"), "--allow-unverified"],
                   cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)


def pending_job():
    jobs = sorted(JOBS.glob("*.job.json"))
    for path in jobs:
        try:
            return path, json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None, None


def run_job(path, job, no_pull):
    # A stop pressed before the job started still counts; the monitor clears it when it creates a job.
    stop_file = JOBS / "stop.request"
    generations = 0
    message = ""
    model = job.get("model") or ACTIVE_MODEL
    trainer = ROOT / "simulator" / MODELS.get(model, MODELS[ACTIVE_MODEL])
    LOG = RECORDS / model / "dashboard-training.log"
    LOG.parent.mkdir(parents=True, exist_ok=True)
    while True:
        heartbeat("training", job=job.get("id"), model=model, generations=generations)
        with LOG.open("a", encoding="utf-8") as log:
            if not no_pull:
                pull_code(log)
        restart_if_updated()
        trim_log(LOG)
        with LOG.open("a", encoding="utf-8") as log:
            install_requirements(log)
            rebuild_if_needed(log)
            log.write(f"[worker {now()}] starting a generation on {socket.gethostname()}\n")
            log.flush()
            process = subprocess.Popen([sys.executable, "-u", str(trainer), "--generations", "1"],
                                       cwd=ROOT / "simulator", stdout=log, stderr=subprocess.STDOUT)
            while process.poll() is None:
                heartbeat("training", job=job.get("id"), model=model, generations=generations)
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
    last_pull = 0.0
    while True:
        path, job = pending_job()
        if path is None:
            if not args.no_pull and time.monotonic() - last_pull > 120:
                last_pull = time.monotonic()
                subprocess.run(["git", "pull", "--ff-only", "-q"], cwd=ROOT, capture_output=True)
                restart_if_updated()
            heartbeat("idle")
            time.sleep(5)
            continue
        print(f"Running job {job.get('id')}", flush=True)
        run_job(path, job, args.no_pull)


if __name__ == "__main__":
    main()
