"""Second training machine: runs seed-search batches on the Mac laptop while it is on AC power.

Runs forever (launchd keeps it alive). Each batch: `seed_search.py` on seeds that only this
machine uses (tag `mac<host>-<n>` -> seeds SSmac...; the Windows host uses other tags), then the small
result files are committed to the `mac-results` branch of a separate clone and pushed.
It never writes to main or live. Stops the running batch when the charger is unplugged.

    python3 scripts/mac_worker.py [--workers 4] [--seeds 24] [--once]
Stop for good: touch ~/sts2-ai/mac_worker.stop
"""
import argparse
import gzip
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOME = Path.home() / "sts2-ai"
RESULTS = HOME / "results"           # clone that only holds the mac-results branch
STOP = HOME / "mac_worker.stop"
REMOTE = "https://github.com/Henry-cmd1/slay-the-spire-2-ai.git"
HOST = re.sub(r"[^a-z0-9]", "", socket.gethostname().lower())[:8] or "mac"


def on_ac():
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
    return "AC Power" in out


def git(*args, cwd=RESULTS, check=True):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check)


def prepare_results():
    if not (RESULTS / ".git").exists():
        subprocess.run(["git", "clone", "--depth", "1", "--single-branch", "--branch", "main", REMOTE, str(RESULTS)], check=True)
    if git("ls-remote", "--heads", "origin", "mac-results").stdout.strip():
        git("fetch", "origin", "+mac-results:refs/remotes/origin/mac-results")
        git("checkout", "-B", "mac-results", "origin/mac-results")
    else:
        git("checkout", "--orphan", "mac-results")
        git("rm", "-rf", ".", check=False)
        (RESULTS / "README.md").write_text("Results from the Mac laptop worker (scripts/mac_worker.py). Not code.\n")


def net_stamp():
    """sha256 prefix of the champion net the batch used ('none' = v5 deck policy), so batches stay distinguishable."""
    import hashlib
    path = REPO / "records" / "v6" / "champion_net.json"
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12] if path.exists() else "none"


def _h(path):
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else "none"


def build_stamp():
    """Game build the runner linked against: sts2.dll sha256 (full), version label, runner setup hash."""
    import hashlib
    lib = REPO / ".headless" / "lib" / "sts2.dll"
    dll = hashlib.sha256(lib.read_bytes()).hexdigest() if lib.exists() else "unknown"
    stamp = REPO / ".headless" / "setup.sha256"
    return json.dumps({"sts2_dll_sha256": dll, "game_version": "0.111.1" if dll.startswith("0dba5816") else "unknown",
                       "runner_stamp": stamp.read_text().strip()[:12] if stamp.exists() else "unknown", "machine": HOST,
                       "agent_v6_sha256_16": _h(REPO / "simulator/agent_v6.py"), "agent_v5_sha256_16": _h(REPO / "simulator/agent_v5.py"), "sandpit_floor_default": 5, "params_override_sha256_16": _h(REPO / "records/v6/params_override.json"), "champion_json_sha256_16": _h(REPO / "records/v5/champion.json")})


def publish(tag):
    src = REPO / ".data"
    out = RESULTS / "seedsearch"
    out.mkdir(exist_ok=True)
    for name, path in ((f"{tag}_summary.jsonl", src / "seedsearch" / f"{tag}_summary.jsonl"),
                       (f"seedsearch_{tag}.jsonl", src / "v6" / f"seedsearch_{tag}.jsonl")):
        if path.exists():
            with path.open("rb") as f, gzip.open(out / (name + ".gz"), "wb") as g:
                shutil.copyfileobj(f, g)
    (out / f"{tag}.net").write_text(net_stamp() + "\n")
    (out / f"{tag}.build.json").write_text(build_stamp() + "\n")
    git("add", "-A")
    if git("status", "--porcelain").stdout.strip():
        git("-c", "user.name=mac-worker", "-c", "user.email=mac-worker@users.noreply.github.com",
            "commit", "-m", f"Mac worker batch {tag} net={net_stamp()} dll={json.loads(build_stamp())['sts2_dll_sha256'][:8]}")
        for delay in (0, 5, 20, 60):
            time.sleep(delay)
            if git("push", "origin", "mac-results", check=False).returncode == 0:
                return True
            git("pull", "--rebase", "origin", "mac-results", check=False)
    return False


def next_batch():
    n = (HOME / "batch_counter")
    k = int(n.read_text()) + 1 if n.exists() else 1
    n.write_text(str(k))
    return f"mac{HOST}{k:04d}"


def run_batch(tag, workers, seeds):
    env = {**os.environ, "SPIRE_WORKERS": str(workers)}
    p = subprocess.Popen([sys.executable, "-u", "seed_search.py", "--seeds", str(seeds), "--workers", str(workers), "--tag", tag],
                         cwd=REPO / "simulator", env=env, start_new_session=True,
                         stdout=(HOME / "mac_worker.log").open("a"), stderr=subprocess.STDOUT)
    while p.poll() is None:
        if STOP.exists() or not on_ac():
            os.killpg(p.pid, signal.SIGTERM)   # unplugged: stop now, the batch is redone later
            p.wait()
            return False
        time.sleep(10)
    return p.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seeds", type=int, default=24)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    HOME.mkdir(exist_ok=True)
    prepare_results()
    while not STOP.exists():
        if not on_ac():
            time.sleep(30)
            continue
        tag = next_batch()
        if run_batch(tag, a.workers, a.seeds):
            publish(tag)
        if a.once:
            break
        time.sleep(2)


if __name__ == "__main__":
    main()
