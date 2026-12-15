"""Per-encounter fight length and damage from the cached top-player Codex runs (~/spire-codex/top).
Answers 'cycle time' (turns per fight) and damage per fight / per turn by act and room type, and per boss/elite.
usage: python3 simulator/codex_fights.py [cache_dir] -> docs/data/codex_top_fights.json + .md"""
import json, glob, pathlib, sys, statistics as st
from collections import defaultdict
cache = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "~/spire-codex/top").expanduser()
root = pathlib.Path(__file__).resolve().parent.parent
by_type = defaultdict(list); by_enc = defaultdict(list); n = 0
for f in cache.glob("*.json"):
    d = json.load(open(f)); n += 1
    for act, floors in enumerate(d.get("map_point_history", []), 1):
        for pt in floors:
            for room, ps in zip(pt.get("rooms", []), pt.get("player_stats", [])):
                if room.get("room_type") not in ("monster", "elite", "boss") or "turns_taken" not in room: continue
                rec = (room["turns_taken"], ps.get("damage_taken", 0), ps.get("max_hp", 0))
                by_type[(act, room["room_type"])].append(rec)
                by_enc[(act, room["room_type"], room.get("model_id", "?"))].append(rec)
def agg(v):
    t = [x[0] for x in v]; dmg = [x[1] for x in v]
    return {"n": len(v), "turns_mean": round(st.mean(t), 2), "turns_p50": st.median(t), "turns_p90": sorted(t)[int(.9 * (len(t) - 1))],
            "damage_mean": round(st.mean(dmg), 1), "damage_per_turn": round(sum(dmg) / max(1, sum(t)), 2),
            "damage_pct_maxhp": round(100 * sum(x[1] for x in v) / max(1, sum(x[2] for x in v)), 1)}
out = {"runs": n, "by_type": {f"act{a}_{t}": agg(v) for (a, t), v in sorted(by_type.items())},
       "by_encounter": {f"act{a}_{t}_{e}": agg(v) for (a, t, e), v in sorted(by_enc.items()) if len(v) >= 15 and t != "monster" or len(v) >= 40}}
(root / "docs/data/codex_top_fights.json").write_text(json.dumps(out, indent=1))
L = [f"# Top-player fight length and damage ({n} runs of the A10 Ironclad top cohort)\n", "Fight length is `turns_taken`; damage is HP lost in that room. `dmg%` is HP lost as % of max HP.\n",
     "## By act and room type", "| act / type | fights | turns mean (p50, p90) | HP lost mean | HP lost per turn | dmg% |", "|---|---|---|---|---|---|"]
for k, a in out["by_type"].items():
    L.append(f"| {k} | {a['n']} | {a['turns_mean']} ({a['turns_p50']}, {a['turns_p90']}) | {a['damage_mean']} | {a['damage_per_turn']} | {a['damage_pct_maxhp']}% |")
L += ["", "## Bosses and elites, and common hallway encounters (n >= 15 / 40)", "| encounter | fights | turns mean (p50, p90) | HP lost mean | HP lost per turn |", "|---|---|---|---|---|"]
for k, a in out["by_encounter"].items():
    L.append(f"| {k} | {a['n']} | {a['turns_mean']} ({a['turns_p50']}, {a['turns_p90']}) | {a['damage_mean']} | {a['damage_per_turn']} |")
(root / "docs/data/codex_top_fights.md").write_text("\n".join(L) + "\n")
print(n, "runs;", len(out["by_encounter"]), "encounters")
