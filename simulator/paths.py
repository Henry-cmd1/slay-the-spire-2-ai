"""Shared locations and portable file locks.

Results go to records/ in the project unless config.json (or the SPIRE_RECORDS
environment variable) points somewhere else, such as a Google Drive folder that a
second computer also syncs. See docs/REMOTE_COMPUTE.md.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config.json"


def load_config():
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


CONFIG = load_config()
RECORDS = Path(os.path.expanduser(os.environ.get("SPIRE_RECORDS") or CONFIG.get("records")
                                  or str(ROOT / "records")))
# "local": the monitor's Train button runs training on this computer.
# "remote": it leaves a job in RECORDS/jobs for a worker on another computer.
COMPUTE = os.environ.get("SPIRE_COMPUTE") or CONFIG.get("compute", "local")
# Which model the Train button trains. Each has a trainer script and a folder in RECORDS.
MODELS = {"v5": "train_v5.py", "v6": "train_v6.py"}
ACTIVE_MODEL = os.environ.get("SPIRE_MODEL") or CONFIG.get("model") or "v6"
JOBS = RECORDS / "jobs"
WORKER_STATUS = JOBS / "worker.json"


def try_lock(handle):
    """Take an exclusive, non-blocking lock on an open file. Returns False if held elsewhere."""
    try:
        import fcntl
    except ImportError:  # Windows
        import msvcrt
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def is_locked(path):
    """True if another process on this computer holds the lock at path."""
    try:
        with path.open("a+") as handle:
            if not try_lock(handle):
                return True
    except FileNotFoundError:
        return False
    return False
