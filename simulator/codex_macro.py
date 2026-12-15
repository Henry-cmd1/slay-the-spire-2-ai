"""Top-player macro summaries (docs/specs/top_player_questions.md questions 2, 3, 7).

Fetches (and caches in ~/spire-codex/top) the cohort's Ironclad A10 runs via codex_top's API
helpers, then writes docs/data/codex_top_macro.json: elite-vs-other room choice and rest
upgrade-vs-heal by HP, floor and deck state, plus a short markdown table.

    python simulator/codex_macro.py [--max-runs 150] [--fetch-only]
"""
import argparse
import json
import pathlib
from collections import defaultdict

import codex_top

ROOT = pathlib.Path(__file__).resolve().parent.parent
COHORT = json.loads((ROOT / "docs/data/codex_top_ironclad_a10.json").read_text())["cohort"]


def load_runs(max_runs):
    codex_top.CACHE.mkdir(parents=True, exist_ok=True)
    for name in COHORT:
        for summary in codex_top.ironclad_a10_runs(name)[:max_runs]:
            path = codex_top.CACHE / f"{summary['run_hash']}.json"
            if not path.exists():
                run = codex_top.get(f"/runs/shared/{summary['run_hash']}")
                if run:
                    path.write_text(json.dumps(run), encoding="utf-8")
            if path.exists():
                yield name, json.loads(path.read_text(encoding="utf-8"))


def band(x, cuts):
    for c in cuts:
        if x < c:
            return f"<{c}"
    return f">={cuts[-1]}"


def analyse(runs):
    elite = defaultdict(lambda: [0, 0])   # key -> [elites, fights]
    rest = defaultdict(lambda: defaultdict(int))
    n = 0
    for name, run in runs:
        n += 1
        floor = 0
        for act_i, act in enumerate(run.get("map_point_history") or [], 1):
            for point in act:
                floor += 1
                stats = (point.get("player_stats") or [{}])[0]
                kind = point.get("map_point_type")
                hp = (stats.get("current_hp", 0) + stats.get("damage_taken", 0) - stats.get("hp_healed", 0)) \
                    / max(1, stats.get("max_hp", 80))
                if kind in ("monster", "elite"):
                    cell = elite[f"act{act_i} hp_before {band(hp, (0.5, 0.7, 0.85))}"]
                    cell[0] += kind == "elite"
                    cell[1] += 1
                if kind == "rest_site":
                    picks = stats.get("rest_site_choices") or []
                    c = rest[f"act{act_i} hp {band(hp, (0.4, 0.6, 0.8))}"]
                    c["rests"] += 1
                    c["heal"] += "HEAL" in picks
                    c["smith"] += "SMITH" in picks
    return {"runs": n,
            "elite_share_of_elite_or_monster": {k: {"elite": e, "fights": f, "pct": round(100 * e / f, 1)}
                                                for k, (e, f) in sorted(elite.items())},
            "rest_choice": {k: {**v, "heal_pct": round(100 * v["heal"] / v["rests"], 1),
                                "smith_pct": round(100 * v["smith"] / v["rests"], 1)} for k, v in sorted(rest.items())}}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--max-runs", type=int, default=150)
    p.add_argument("--fetch-only", action="store_true")
    a = p.parse_args()
    runs = load_runs(a.max_runs)
    if a.fetch_only:
        print(sum(1 for _ in runs), "runs cached")
        return
    out = analyse(runs)
    (ROOT / "docs/data/codex_top_macro.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
