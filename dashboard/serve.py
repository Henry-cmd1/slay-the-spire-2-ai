"""Serve the training dashboard and local summaries on loopback."""
import argparse
import base64
from datetime import datetime, timezone
import gzip
import json
import re
import subprocess
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "simulator"))
from paths import CONFIG, ACTIVE_MODEL, COMPUTE, JOBS, MODELS, RECORDS, WORKER_STATUS, is_locked  # noqa: E402

RUNS = RECORDS / "training"
BOSS_TRAINING = RECORDS / "boss-training"
COMBAT_TRAINING = RECORDS / "combat-training"
PLANNER_TRAINING = RECORDS / "planner-training"
TUNED_V4 = RECORDS / "planner-v4"
TUNER = RECORDS / ACTIVE_MODEL
TRAINER = ROOT / "simulator" / MODELS[ACTIVE_MODEL]
TRAINER_LOCK = RECORDS / "trainer.lock"
WORKER_TIMEOUT = 90  # seconds without a heartbeat before the remote worker counts as offline
TRAINING_LOG = TUNER / "dashboard-training.log"
POLICY = f"ironclad-full-{ACTIVE_MODEL}"
MODEL_NOTES = ROOT / "simulator/model_notes.json"


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return default


def tuner_progress():
    model = read_json(TUNER / "model.json", {})
    progress = read_json(TUNER / "progress.json", {})
    return {"attempts": model.get("attempts", 0), "generation": model.get("generation", 0),
            "phase": progress.get("phase"), "progress_attempts": progress.get("attempts"),
            "batch_start": progress.get("batch_start"), "batch_target": progress.get("batch_target")}


def trainer_locked():
    return TRAINER_LOCK.exists() and is_locked(TRAINER_LOCK)


def worker_status():
    """Heartbeat of the remote compute worker, with its age in seconds."""
    status = read_json(WORKER_STATUS)
    if not status:
        return None
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(status["updated"])).total_seconds()
    except (KeyError, ValueError):
        return None
    return {**status, "age": round(age), "online": age < WORKER_TIMEOUT}


class RemoteControl:
    """Start and stop training on another computer through job files in the shared records folder."""

    def status(self):
        worker = worker_status()
        jobs = sorted(JOBS.glob("*.job.json")) if JOBS.exists() else []
        running = bool(worker and worker["online"] and worker.get("state") == "training") or bool(jobs)
        last = read_json(JOBS / "last_result.json", {})
        job = read_json(jobs[0], {}) if jobs else {}
        message = "" if running else last.get("message", "")
        if not worker or not worker["online"]:
            message = ("Compute machine is offline: start simulator/worker.py there."
                       + (" A job is waiting for it." if jobs else ""))
        return {"policy": POLICY, "running": running, "external": False, "remote": True,
                "worker": worker, "continuous": bool(job.get("continuous")),
                "stop_requested": (JOBS / "stop.request").exists(), "message": message, **tuner_progress()}

    def start(self, continuous):
        if self.status()["running"]:
            return False
        JOBS.mkdir(parents=True, exist_ok=True)
        (JOBS / "stop.request").unlink(missing_ok=True)
        job = {"id": uuid4().hex[:12], "continuous": continuous, "model": ACTIVE_MODEL,
               "created": datetime.now(timezone.utc).isoformat()}
        (JOBS / f"{job['created'][:19].replace(':', '')}-{job['id']}.job.json").write_text(
            json.dumps(job), encoding="utf-8")
        return True

    def stop_after_checkpoint(self):
        if not self.status()["running"]:
            return False
        (JOBS / "stop.request").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
        return True


class TrainingControl:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = False
        self.continuous = False
        self.message = ""

    def status(self):
        with self.lock:
            external = not self.active and trainer_locked()
            return {"policy": POLICY, "running": self.active or external, "external": external,
                    "continuous": self.continuous, "message": self.message, **tuner_progress()}

    def start(self, continuous):
        with self.lock:
            if self.active or trainer_locked():
                return False
            self.active = True
            self.continuous = continuous
            self.message = ""
            threading.Thread(target=self.run, daemon=True).start()
            return True

    def stop_after_checkpoint(self):
        with self.lock:
            if not self.active:
                return False
            self.continuous = False
            return True

    def run(self):
        try:
            TUNER.mkdir(parents=True, exist_ok=True)
            while True:
                with TRAINING_LOG.open("a+", encoding="utf-8") as log:
                    log.seek(0, 2)
                    log_start = log.tell()
                    result = subprocess.run(
                        [sys.executable, "-u", str(TRAINER), "--generations", "1"],
                        cwd=ROOT / "simulator", stdout=log, stderr=subprocess.STDOUT, check=False,
                    )
                    if result.returncode:
                        log.seek(log_start)
                        detail = log.read().strip().splitlines()
                        raise RuntimeError(detail[-1] if detail else f"Trainer exited with code {result.returncode}.")
                with self.lock:
                    if not self.continuous:
                        self.message = f"Generation {tuner_progress()['generation']} trained and evaluated."
                        self.active = False
                        return
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            with self.lock:
                self.message = f"Training stopped. {error}"
                self.active = False
                self.continuous = False


_record_cache = {}


def load_records(paths):
    """Read JSON records, reusing parsed files whose modification time is unchanged."""
    runs = []
    for path in sorted(paths):
        try:
            stamp = path.stat().st_mtime_ns
            cached = _record_cache.get(path)
            if cached is None or cached[0] != stamp:
                cached = (stamp, json.loads(path.read_text(encoding="utf-8")))
                _record_cache[path] = cached
            runs.append(dict(cached[1]))
        except (OSError, ValueError):
            continue
    return runs


def load_runs():
    return load_records(RUNS.glob("*/summary.json"))


def load_checkpoints():
    baseline = load_records((BOSS_TRAINING / "checkpoints").glob("*.json"))
    for row in baseline:
        row["policy"] = "ironclad-boss-bandit-v1"
    planner = load_records((PLANNER_TRAINING / "checkpoints").glob("*.json"))
    champion = read_json(PLANNER_TRAINING / "champion.json")
    if champion:
        for row in planner:
            row["retained"] = row["training_runs"] == champion["result"]["training_runs"]
    tuned = []
    for folder in (TUNED_V4, RECORDS / "v5", RECORDS / "v6"):
        rows = load_records((folder / "checkpoints").glob("*.json"))
        champion = read_json(folder / "champion.json")
        for row in rows:
            row.pop("seed_scores", None)
            if champion:
                row["retained"] = row["training_runs"] == champion["result"]["training_runs"]
        tuned += rows
    return baseline + load_records((COMBAT_TRAINING / "checkpoints").glob("*.json")) + planner + tuned


def load_model():
    notes = read_json(MODEL_NOTES, [])
    if ACTIVE_MODEL == "v6":
        return {**load_model_v6(), "model": ACTIVE_MODEL, "notes": notes}
    return {**load_model_v5(), "model": ACTIVE_MODEL, "notes": notes}


_card_cache = {}


def load_model_v6():
    """v6: the value network's view of cards, its fit quality, and the evaluation history."""
    from agent_v6 import DEFAULTS
    model = read_json(TUNER / "model.json", {})
    champion = read_json(TUNER / "champion.json", {})
    result = dict(champion.get("result") or {})
    result.pop("seed_scores", None)
    checkpoints = sorted(load_records((TUNER / "checkpoints").glob("*.json")),
                         key=lambda row: row["training_runs"])
    history, best = [], None
    for row in checkpoints:
        if best is None or not row.get("vs_champion") or row["vs_champion"]["mean_diff"] > 0:
            best = row["score"]  # this checkpoint became the champion
        history.append({"generation": row.get("generation"), "training_runs": row["training_runs"],
                        "mean_fitness": row["score"], "best_fitness": best})
    net_path = TUNER / "champion_net.json"
    cards = []
    try:
        stamp = net_path.stat().st_mtime
        if _card_cache.get("stamp") != stamp:
            _card_cache.update(stamp=stamp, rows=card_worth(net_path))
        cards = _card_cache["rows"]
    except (OSError, ValueError, ImportError):
        pass
    fit = (model.get("last_fit") or {})
    return {"defaults": DEFAULTS, "current": None, "champion": None, "champion_result": result or None,
            "history": history, "generation": model.get("generation", 0), "cards": cards,
            "card_samples": fit.get("samples", 0), "fit": fit,
            "fitness_labels": ["Champion so far", "This generation"]}


def card_worth(net_path):
    """How many floors the champion network expects each card to add to a starter deck."""
    from features import snapshot, with_card
    from value_net import ValueNet
    net = ValueNet.load(net_path)
    starter = [{"name": "Strike", "type": "Attack", "cost": 1}] * 5 + [{"name": "Defend", "type": "Skill", "cost": 1}] * 4 \
        + [{"name": "Bash", "type": "Attack", "cost": 2}]
    rows = []
    names = sorted(v[2:] for v in net.vocab if v.startswith("c:"))
    for act in (1, 2):
        state = {"context": {"act": act, "floor": 5, "boss": {}},
                 "player": {"hp": 60, "max_hp": 80, "gold": 100, "potions": [], "relics": [{"name": "Burning Blood"}],
                            "deck": starter + ([{"name": "Pommel Strike", "type": "Attack", "cost": 1},
                                                {"name": "Shrug It Off", "type": "Skill", "cost": 1}] * 2 if act == 2 else [])}}
        base = snapshot(state)
        values = net.predict([base] + [with_card(base, {"name": n, "type": "", "cost": 1}) for n in names])
        rows.append({n: (v - values[0]) * 17 for n, v in zip(names, values[1:])})
    ranked = sorted(names, key=lambda n: rows[0][n] + rows[1][n])
    pick = ranked[-12:][::-1] + ranked[:8]
    return [{"name": n, "learned": round(rows[0][n], 2), "samples": round(rows[1][n], 2)} for n in pick]


def load_model_v5():
    """Current and champion v5 weights next to the v3 defaults they started from."""
    sys.path.insert(0, str(ROOT / "simulator"))
    try:
        from agent_v5 import DEFAULTS
    finally:
        sys.path.pop(0)
    model = read_json(TUNER / "model.json", {})
    champion = read_json(TUNER / "champion.json", {})
    result = dict(champion.get("result") or {})
    result.pop("seed_scores", None)
    current = model.get("mean")
    defaults = {name: DEFAULTS[name] for name in (current or DEFAULTS)}
    cards = read_json(TUNER / "card_values.json", {})
    learned = model.get("learned", {})
    ranked = sorted(((name, value) for name, value in learned.items() if cards.get(name, {}).get("n", 0) >= 20),
                    key=lambda item: item[1])
    card_rows = [{"name": name, "learned": value, "samples": cards[name]["n"]}
                 for name, value in ranked[-12:][::-1] + ranked[:8]]
    return {"defaults": defaults, "current": current, "champion": champion.get("params"),
            "champion_result": result or None, "history": model.get("history", []),
            "generation": model.get("generation", 0), "outcomes": model.get("outcomes", {}),
            "cards": card_rows, "card_samples": sum(row.get("n", 0) for row in cards.values())}


def tail_log(lines=40):
    try:
        with TRAINING_LOG.open("rb") as log:
            log.seek(0, 2)
            log.seek(max(0, log.tell() - 16000))
            return {"lines": log.read().decode("utf-8", "replace").splitlines()[-lines:]}
    except FileNotFoundError:
        return {"lines": []}


def load_replay(run_id):
    """Keep each recorded decision and share repeated collections within a run."""
    path = RUNS / run_id / "trace.jsonl"
    frames, collections, indexed = [], [], {}
    request = None

    def intern(value):
        key = json.dumps(value, separators=(",", ":"), sort_keys=True)
        if key not in indexed:
            indexed[key] = len(collections)
            collections.append(value)
        return indexed[key]

    with path.open(encoding="utf-8") as trace:
        for line in trace:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if "request" in entry:
                request = entry["request"]
                continue
            if "response" not in entry:
                continue
            response = entry["response"]
            if request is not None and response.get("type") in {"decision", "error"}:
                state = response.copy()
                player = state.get("player")
                if player is not None:
                    player = player.copy()
                    state["player"] = player
                    for key in ("deck", "relics", "potions"):
                        if key in player:
                            player[key] = intern(player[key])
                for key in ("hand", "cards", "choices", "options"):
                    if key in state:
                        state[key] = intern(state[key])
                frames.append([request, state])
            request = None
    return {"frames": frames, "collections": collections}


def export_snapshot(path):
    template = (HERE / "index.html").read_text(encoding="utf-8")
    runs = load_runs()
    replays = {}
    for run in runs:
        try:
            data = json.dumps(load_replay(run["id"]), separators=(",", ":")).encode()
        except FileNotFoundError:
            continue
        replays[run["id"]] = base64.b64encode(gzip.compress(data, mtime=0)).decode("ascii")
    markup = template
    for filename in ("artwork.js", "monitor.js", "replay.js"):
        javascript = (HERE / filename).read_text(encoding="utf-8")
        markup = re.sub(r'<script defer src="' + re.escape(filename) + r'(?:\?[^"]*)?"></script>', "", markup)
        markup = markup.replace("</body>", f"<script>{javascript}</script></body>")
    data = json.dumps(runs, separators=(",", ":")).replace("<", "\\u003c")
    replay_data = json.dumps(replays, separators=(",", ":"))
    checkpoints = json.dumps(load_checkpoints(), separators=(",", ":")).replace("<", "\\u003c")
    model = json.dumps(load_model(), separators=(",", ":")).replace("<", "\\u003c")
    markup = markup.replace("</head>", f"<script>window.EMBEDDED_RUNS={data};"
                            f"window.EMBEDDED_REPLAYS={replay_data};"
                            f"window.EMBEDDED_CHECKPOINTS={checkpoints};"
                            f"window.EMBEDDED_MODEL={model};</script></head>")
    path.write_text(markup, encoding="utf-8")


class Handler(SimpleHTTPRequestHandler):
    training = RemoteControl() if COMPUTE == "remote" else TrainingControl()

    def end_headers(self):
        if urlsplit(self.path).path in {"/", "/index.html", "/monitor.js", "/replay.js", "/artwork.js"}:
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/runs":
            data = load_runs()
        elif path == "/api/checkpoints":
            data = load_checkpoints()
        elif path == "/api/training":
            data = self.training.status()
        elif path == "/api/model":
            data = load_model()
        elif path == "/api/log":
            data = tail_log()
        elif path.startswith("/api/replay/"):
            run_id = path.removeprefix("/api/replay/")
            if not re.fullmatch(r"[0-9A-Za-z-]+", run_id):
                self.send_error(404)
                return
            try:
                data = load_replay(run_id)
            except FileNotFoundError:
                self.send_error(404)
                return
        else:
            return super().do_GET()
        self.send_json(data)

    def do_POST(self):
        path = urlsplit(self.path).path
        host = self.headers.get("Host")
        local_host = f"127.0.0.1:{self.server.server_port}"
        # Require the live page's origin and a custom header so a different
        # webpage cannot submit a form or silently start a local batch.
        if (host != local_host or self.headers.get("Origin") != f"http://{local_host}"
                or self.headers.get("X-Spire-Training") != "1"):
            self.send_json({"error": "Open the live training dashboard on 127.0.0.1."}, 403)
            return
        if path == "/api/training/start":
            continuous = urlsplit(self.path).query == "continuous=1"
            if not self.training.start(continuous):
                self.send_json({"error": "Training is already running."}, 409)
                return
        elif path == "/api/training/stop":
            if not self.training.stop_after_checkpoint():
                self.send_json({"error": "No dashboard training job is running."}, 409)
                return
        else:
            self.send_error(404)
            return
        self.send_json(self.training.status(), 202)

    def send_json(self, data, status=200):
        payload = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def follow_live_branch(interval=60):
    """When config "records_git" is true, RECORDS is a clone of the repo's `live` branch
    (published by simulator/publish_live.py on the training computer): refresh it."""
    import subprocess
    while True:
        subprocess.run(["git", "fetch", "-q", "origin", "live"], cwd=RECORDS, capture_output=True)
        subprocess.run(["git", "reset", "-q", "--hard", "origin/live"], cwd=RECORDS, capture_output=True)
        time.sleep(interval)


if __name__ == "__main__":
    if CONFIG.get("records_git"):
        threading.Thread(target=follow_live_branch, daemon=True).start()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--snapshot", type=Path, metavar="HTML",
                        help="Export a standalone browser report instead of serving.")
    args = parser.parse_args()
    if args.snapshot:
        export_snapshot(args.snapshot)
        print(args.snapshot.resolve())
    else:
        with ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, directory=HERE)) as server:
            print(f"Dashboard: http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
