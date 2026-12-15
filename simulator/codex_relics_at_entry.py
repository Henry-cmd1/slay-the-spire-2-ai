"""Relics held at Act 1 boss entry and Act 2 boss entry, by acquisition source (top-player Codex cache, same runs as codex_relic_sources.py).
usage: python3 simulator/codex_relics_at_entry.py [cache] -> docs/data/codex_relics_at_entry.{json,md}"""
import json, pathlib, sys, statistics as st, collections
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from codex_relic_sources import room_kind  # noqa  (module runs its own report on import; harmless)
cache = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "~/spire-codex/top").expanduser(); root = pathlib.Path(__file__).resolve().parent.parent
GROUP = {"elite": "elite", "ancient": "ancient", "treasure": "treasure", "unknown->treasure": "treasure", "shop": "shop", "unknown->shop": "shop", "event": "event", "boss": "boss"}
SRC = ["elite", "ancient", "treasure", "shop", "event", "boss", "other"]
def pct(v, p): v = sorted(v); return v[int(p * (len(v) - 1))]
rows = {"act1_boss": [], "act2_boss": []}; cum = collections.defaultdict(list)
for f in sorted(cache.glob("*.json")):
    d = json.load(open(f)); mph = d.get("map_point_history", [])
    if len(mph) < 2: continue
    kinds = {}; g = 0
    for pts in mph:
        for pt in pts: g += 1; kinds[g] = room_kind(pt)
    b1 = next((i for i, pt in enumerate(mph[0]) if pt["map_point_type"] == "boss"), None)
    b2 = next((i for i, pt in enumerate(mph[1]) if pt["map_point_type"] == "boss"), None)
    if b2 is None or b1 is None: continue
    floors = {"act1_boss": b1 + 1, "act2_boss": len(mph[0]) + b2 + 1}
    for name, bf in floors.items():
        c = collections.Counter(); starter = 0
        for r in d["players"][0]["relics"]:
            fl = r.get("floor_added_to_deck", 1)
            if fl >= bf: continue
            if r["id"] == "RELIC.BURNING_BLOOD": starter += 1; continue
            c[GROUP.get(kinds.get(fl, "?"), "other")] += 1
        rows[name].append({"starter": starter, "gained": sum(c.values()), "src": c})
    # cumulative at end of each act's last floor before the boss is the same as above; also relics at run start-of-act-2
    cum["start_of_act2"].append(sum(1 for r in d["players"][0]["relics"] if r.get("floor_added_to_deck", 1) <= len(mph[0])))
def tab(rs):
    n = len(rs); tot = [r["starter"] + r["gained"] for r in rs]; gained = [r["gained"] for r in rs]
    out = {"runs": n, "total": {"mean": round(st.mean(tot), 2), "median": st.median(tot), "p10": pct(tot, .1), "p90": pct(tot, .9)},
           "gained": {"mean": round(st.mean(gained), 2), "median": st.median(gained)}, "starter_mean": round(st.mean(r["starter"] for r in rs), 2), "by_source": {}}
    for s in SRC:
        v = [r["src"].get(s, 0) for r in rs]; out["by_source"][s] = {"mean": round(st.mean(v), 2), "median": st.median(v), "p10": pct(v, .1), "p90": pct(v, .9), "share_of_gained": round(100 * sum(v) / max(1, sum(gained)), 1)}
    return out
res = {k: tab(v) for k, v in rows.items()}; res["act2_start_total_mean"] = round(st.mean(cum["start_of_act2"]), 2)
(root / "docs/data/codex_relics_at_entry.json").write_text(json.dumps(res, indent=1))
L = ["# Relics held at boss entry (top-player Codex cohort)", "", f"Same {res['act2_boss']['runs']} runs as codex_relic_sources.md (those that reached the Act 2 boss), only relics added before the boss floor. **Correction to the earlier table:** `codex_relic_sources.md` was already measured at Act 2 boss entry (18.94 total = 0.97 starter + 17.96 gained); it is not a per-complete-run figure. This file adds Act 1 boss entry and the median/p10/p90 per source.", ""]
for name, label in (("act1_boss", "Act 1 boss entry"), ("act2_boss", "Act 2 boss entry")):
    t = res[name]; L += [f"## {label}", f"Total relics (starter included): **mean {t['total']['mean']}, median {t['total']['median']}**, p10 {t['total']['p10']}, p90 {t['total']['p90']}; starter {t['starter_mean']}, gained mean {t['gained']['mean']} (median {t['gained']['median']}).", "",
                         "| source | mean | median | p10 | p90 | share of gained |", "|---|---|---|---|---|---|"]
    for s, v in t["by_source"].items(): L.append(f"| {s} | {v['mean']} | {v['median']} | {v['p10']} | {v['p90']} | {v['share_of_gained']}% |")
    L.append("")
L += [f"Cumulative context: relics held when Act 2 starts (floor added <= end of Act 1) mean {res['act2_start_total_mean']} (includes Act 1 boss relic); Act 1 boss entry {res['act1_boss']['total']['mean']}; Act 2 boss entry {res['act2_boss']['total']['mean']}.",
      "`other` = relics whose floor resolves to a monster, rest or unrecognised room (potion/card effects, events behind `?`).", "Source attribution = room kind of `floor_added_to_deck` (see codex_relic_sources.md notes)."]
(root / "docs/data/codex_relics_at_entry.md").write_text("\n".join(L) + "\n"); print("\n".join(L[3:40]))
