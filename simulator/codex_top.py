"""v9 step 2a, top players (docs/PLAN.md): profile Spire Codex's best Ironclad players.

Uses the live API (no key; stays under 60 requests a minute): the Elo leaderboard gives
candidate players, /api/runs/list their Ironclad A10 runs (win rate, run hashes), and
/api/runs/shared/<hash> the full run. Players with an Ironclad A10 win rate >= 70% over >= 50
runs form the top cohort. Runs are cached in ~/spire-codex/top/<hash>.json for v11 (kept out
of the repo). The report uses codex_profile.profile, same table as the average cohort.

    python simulator/codex_top.py [--players 60] [--max-runs 150]
"""
import argparse
import json
import pathlib
import time
import urllib.parse
import urllib.request
from collections import defaultdict

import codex_profile

BASE = "https://spire-codex.com/api"
CACHE = pathlib.Path.home() / "spire-codex" / "top"
_last = [0.0]


def get(path, **params):
    wait = 1.05 - (time.time() - _last[0])  # <= 57 requests a minute
    if wait > 0:
        time.sleep(wait)
    url = f"{BASE}{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    for attempt in range(4):
        try:
            _last[0] = time.time()
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "sts-research"}),
                                        timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception:
            time.sleep(5 * (attempt + 1))
    return None


def ironclad_a10_runs(name, limit=400):
    runs, page = [], 1
    while len(runs) < limit:
        data = get("/runs/list", username=name, character="Ironclad", ascension=10, game_mode="standard",
                   limit=100, page=page)
        batch = (data or {}).get("runs") or []
        runs += [r for r in batch if not r.get("was_abandoned")]
        if len(batch) < 100:
            break
        page += 1
    return runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--players", type=int, default=60)
    parser.add_argument("--max-runs", type=int, default=150, help="full runs fetched per player")
    args = parser.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    board = (get("/leaderboards/elo", limit=100, min_runs=50) or {}).get("players") or []
    stats, top = {}, []
    for player in board[:args.players]:
        name = player["username"]
        runs = ironclad_a10_runs(name)
        wins = sum(bool(r.get("win")) for r in runs)
        stats[name] = {"ironclad_a10_runs": len(runs), "wins": wins}
        if len(runs) >= 50 and wins / len(runs) >= 0.7:
            top.append((name, runs))
        print(name, len(runs), wins, flush=True)
    acc = defaultdict(lambda: defaultdict(float))
    won = [0, 0]
    for name, runs in top:
        for summary in runs[:args.max_runs]:
            path = CACHE / f"{summary['run_hash']}.json"
            if not path.exists():
                run = get(f"/runs/shared/{summary['run_hash']}")
                if not run:
                    continue
                path.write_text(json.dumps(run), encoding="utf-8")
            run = json.loads(path.read_text(encoding="utf-8"))
            codex_profile.profile(run, acc)
            won[0] += 1
            won[1] += bool(run.get("win"))
    report = {"cohort": [n for n, _ in top], "candidates": stats,
              "runs": won[0], "win_pct": round(100 * won[1] / max(1, won[0]), 1),
              "by_act": codex_profile.summarize(acc)}
    out = pathlib.Path(__file__).resolve().parent.parent / "docs" / "data" / "codex_top_ironclad_a10.json"
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
