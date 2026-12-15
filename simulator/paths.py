"""Shared locations and portable file locks.

Results go to records/ in the project unless config.json (or the SPIRE_RECORDS
environment variable) points somewhere else, such as a Google Drive folder that a
second computer also syncs. See docs/STATUS.md (Where training runs).
"""
import json
import os
import shutil
import subprocess
import time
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


# Hide console windows of child processes on Windows.
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def replace_retry(source, target, tries=40):
    """os.replace that waits out sync clients (Google Drive on Windows) briefly locking the target."""
    for _ in range(tries - 1):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            time.sleep(0.25)
    os.replace(source, target)


def move_folder(source, target):
    """Move a finished run folder into the shared records folder, retrying around sync locks."""
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(40):
        try:
            shutil.copytree(source, target, dirs_exist_ok=True)
            break
        except (PermissionError, shutil.Error):
            if attempt == 39:
                raise
            time.sleep(0.25)
    shutil.rmtree(source, ignore_errors=True)


def unthrottle(pid=None):
    """Opt a process out of Windows power throttling (EcoQoS). Windows 11 runs windowless
    background processes on efficiency cores at low clock speed, which made the game runners
    sit mostly idle; with this a training run is about 4x faster. No-op elsewhere."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    class State(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG),
                    ("StateMask", wintypes.ULONG)]

    kernel = ctypes.WinDLL("kernel32")
    handle = kernel.OpenProcess(0x0200 | 0x1000, False, pid or os.getpid())
    if not handle:
        return
    state = State(1, 0x1 | 0x4, 0)  # execution speed and timer resolution: not throttled
    kernel.SetProcessInformation(handle, 4, ctypes.byref(state), ctypes.sizeof(state))
    kernel.CloseHandle(handle)
