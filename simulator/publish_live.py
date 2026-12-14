"""Publish small training results to the repo's `live` branch (replaces Google Drive for viewing).

The branch holds one commit that is replaced on every publish (force-pushed), so the repo does
not grow. It mirrors the records layout, so the dashboard can read a clone of it directly:

    live/
      jobs/worker.json                 heartbeat of the training loop
      v6/champion.json, model.json, progress.json, checkpoints/*.json, dashboard-training.log (tail)
      training/<run>/summary.json      evaluation run summaries (no traces)
      v8/                              bench results, seed-search summaries, matchup report

On the Mac: `git clone -b live --single-branch https://github.com/Henry-cmd1/slay-the-spire-2-ai
~/spire-live` and set config "records" to that folder plus "records_git": true; the dashboard
then pulls it every minute. Large files (networks, traces, raw data) never go there.

    python simulator/publish_live.py          # called by v8_loop.py after each step
"""
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIVE = ROOT.parent / "spire-live"
LOCAL = ROOT / "records-local"
DATA = ROOT / ".data"
STAMP = LIVE / ".published"


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=LIVE, capture_output=True, text=True, check=check,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def ensure_worktree():
    if (LIVE / ".git").exists():
        return
    subprocess.run(["git", "worktree", "add", "--orphan", "-b", "live", str(LIVE)], cwd=ROOT, check=True,
                   capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def copy(source, target, tail_lines=None):
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if tail_lines:
            lines = source.read_text(encoding="utf-8", errors="replace").splitlines()[-tail_lines:]
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        else:
            shutil.copy2(source, target)
    except OSError:
        pass


def collect():
    from paths import WORKER_STATUS
    for old in ("v6", "training", "jobs", "v8"):
        shutil.rmtree(LIVE / old, ignore_errors=True)
    copy(WORKER_STATUS, LIVE / "jobs" / "worker.json")
    v6 = LOCAL / "v6"
    for name in ("champion.json", "model.json", "progress.json"):
        copy(v6 / name, LIVE / "v6" / name)
    copy(v6 / "dashboard-training.log", LIVE / "v6" / "dashboard-training.log", tail_lines=400)
    for path in (v6 / "checkpoints").glob("*.json"):
        copy(path, LIVE / "v6" / "checkpoints" / path.name)
    for path in (LOCAL / "training").glob("*/summary.json"):
        copy(path, LIVE / "training" / path.parent.name / "summary.json")
    copy(DATA / "gym" / "bench_results.jsonl", LIVE / "v8" / "bench_results.jsonl")
    for path in (DATA / "seedsearch").glob("*_summary.jsonl"):
        copy(path, LIVE / "v8" / "seedsearch" / path.name)
    for name in ("matchup.json",):
        try:
            report = json.loads((v6 / name).read_text(encoding="utf-8")).get("report")
            (LIVE / "v8").mkdir(parents=True, exist_ok=True)
            (LIVE / "v8" / "matchup_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        except (OSError, ValueError, AttributeError):
            pass
    (LIVE / ".gitignore").write_text(".published\n", encoding="utf-8")
    (LIVE / "README.md").write_text(
        "# Live training results\n\nPublished by `simulator/publish_live.py` on the training computer; "
        f"replaced on every publish. Last publish: {datetime.now(timezone.utc).isoformat(timespec='seconds')}.\n",
        encoding="utf-8")


def publish(min_interval=120):
    ensure_worktree()
    try:
        if time.time() - STAMP.stat().st_mtime < min_interval:
            return "skipped"
    except OSError:
        pass
    collect()
    git("add", "-A")
    has_head = git("rev-parse", "--verify", "HEAD", check=False).returncode == 0
    message = "Live training results (replaced on every publish)"
    if has_head:
        git("commit", "--amend", "-q", "-m", message, check=False)
    else:
        git("commit", "-q", "-m", message, check=False)
    result = git("push", "-q", "-f", "origin", "live", check=False)
    STAMP.touch()
    return "pushed" if result.returncode == 0 else "push failed: " + result.stderr.strip()[-200:]


if __name__ == "__main__":
    print(publish(min_interval=0 if "--now" in sys.argv else 120))
