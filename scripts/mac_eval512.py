"""Whole-game evaluation of the champion on fresh seeds (v10 full evaluation part 1), standard runner, in chunks.
usage: python3 scripts/mac_eval512.py --prefix MEV --games 512 --chunk 64 --workers 6 --out ~/sts2-ai/results/eval512
Each chunk writes <out>/<prefix>_<first>_<last>.json with per-game rows and a stamp (dll sha256, net hash, runner stamp,
load average start/end, wall seconds, runner = standard (not sts2-fastsim)); push is done by the caller."""
import argparse, hashlib, json, os, pathlib, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "simulator"))
import ab_test, train_v6

def sha(path, n=64):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()[:n] if pathlib.Path(path).exists() else "none"

def play_detail(seed):
    """ab_test.play for arm A plus the runner error text and last floor (for the error-seed rerun)."""
    import agent_v6
    from full_run import practice
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent({**params}, learned, 0.0, net=ab_test._state["net"])
    t0 = time.time()
    run = practice(seed, 6000, policy="ab-test", decide=agent.decide, persist=False, keep_trace=False, fetch_map=True)
    return (ab_test.game_score(run), run.get("acts_cleared", 0), run.get("status"), ab_test.visits(run), run.get("act2_entry"),
            run.get("error"), run.get("steps"), round(time.time() - t0, 1))

def load():
    return os.popen("uptime").read().split("load averages:")[-1].strip()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="MEV"); ap.add_argument("--games", type=int, default=512)
    ap.add_argument("--chunk", type=int, default=64); ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", required=True); ap.add_argument("--arm", default="{}", help="JSON param overrides for ab_test arm A"); ap.add_argument("--seedlist"); ap.add_argument("--tag", default=""); ap.add_argument("--start", type=int, default=0)
    a = ap.parse_args()
    out = pathlib.Path(a.out).expanduser(); out.mkdir(parents=True, exist_ok=True)
    net = train_v6.DIRECTORY / "champion_net.json"
    stamp = {"sts2_dll_sha256": sha(ROOT / ".headless/lib/sts2.dll"), "game_version": "0.111.1", "net_sha12": sha(net, 12),
             "runner_stamp": (ROOT / ".headless/setup.sha256").read_text().strip()[:12], "runner": "standard headless runner (NOT sts2-fastsim; not built/validated on the Mac)",
             "policy": "ab_test arm A = {} (train_v6.base_policy + champion net), no search overrides", "machine": "MacBook Air M3, 6 workers, AC", "arm_overrides": json.loads(a.arm), "arm_param_sha256_16": hashlib.sha256(a.arm.encode()).hexdigest()[:16], "agent_v6_sha256_16": sha(ROOT / "simulator/agent_v6.py", 16), "agent_v5_sha256_16": sha(ROOT / "simulator/agent_v5.py", 16), "sandpit_floor_default": 5, "params_override_sha256_16": sha(ROOT / "records/v6/params_override.json", 16), "champion_json_sha256_16": sha(ROOT / "records/v5/champion.json", 16),
             "repo_commit": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()}
    with ProcessPoolExecutor(a.workers, initializer=ab_test.init, initargs=(train_v6.base_policy(), str(net) if net.exists() else None)) as ex:
        if a.seedlist:  # rerun exactly these seeds, with error text
            seeds = json.load(open(a.seedlist)); t0 = time.time(); l0 = load()
            res = list(ex.map(play_detail, seeds))
            rows = [{"seed": s_, "score": r[0], "acts_cleared": r[1], "status": r[2], "visits": r[3], "act2_entry": r[4], "error": r[5], "steps": r[6], "game_seconds": r[7]} for s_, r in zip(seeds, res)]
            f = out / f"rerun_{a.tag or 'seeds'}.json"
            f.write_text(json.dumps({"stamp": {**stamp, "workers": a.workers, "load_start": l0, "load_end": load(), "wall_seconds": round(time.time() - t0)}, "games": rows}))
            print(f.name, len(rows), "games", round(time.time() - t0), "s", flush=True); return
        for lo in range(a.start, a.games, a.chunk):
            seeds = [f"{a.prefix}{i:04d}" for i in range(lo, min(lo + a.chunk, a.games))]
            t0 = time.time(); l0 = load()
            res = list(ex.map(ab_test.play, seeds, [json.loads(a.arm)] * len(seeds)))
            rows = [{"seed": s, "score": r[0], "acts_cleared": r[1], "status": r[2], "visits": r[3], "act2_entry": r[4]} for s, r in zip(seeds, res)]
            f = out / f"{a.prefix}_{lo:04d}_{lo + len(seeds) - 1:04d}.json"
            f.write_text(json.dumps({"stamp": {**stamp, "load_start": l0, "load_end": load(), "wall_seconds": round(time.time() - t0)}, "games": rows}))
            print(f.name, len(rows), "games", round(time.time() - t0), "s", flush=True)

if __name__ == "__main__":
    main()
