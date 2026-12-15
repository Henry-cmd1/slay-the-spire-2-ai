"""Relic acquisition by source for runs that reach the Act 2 boss (top-player Codex cache).
usage: python3 simulator/codex_relic_sources.py [cache] -> docs/data/codex_relic_sources.{json,md}
Source = the room of the floor in `floor_added_to_deck` (global floor index over map_point_history): ancient (Neow / act-start ancient), elite, treasure, shop, event
(unknown room resolving to an event), monster (hallway), rest, boss (boss relic reward). Only relics added before the Act 2 boss floor are counted; starter relic = BURNING_BLOOD."""
import json, pathlib, sys, statistics as st, collections
cache = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "~/spire-codex/top").expanduser(); root = pathlib.Path(__file__).resolve().parent.parent
STARTER = {"RELIC.BURNING_BLOOD"}
def room_kind(pt):
    ty = pt["map_point_type"]; rt = ((pt.get("rooms") or [{}])[0]).get("room_type", ty)
    if ty == "unknown": return {"event": "event", "monster": "unknown->monster", "shop": "unknown->shop", "treasure": "unknown->treasure", "elite": "unknown->elite"}.get(rt, "unknown->" + str(rt))
    return {"ancient": "ancient", "elite": "elite", "treasure": "treasure", "shop": "shop", "monster": "monster", "rest_site": "rest", "boss": "boss"}.get(ty, ty)
players = collections.defaultdict(list); allruns = []
for f in sorted(cache.glob("*.json")):
    d = json.load(open(f)); mph = d.get("map_point_history", [])
    if len(mph) < 2: continue
    bi = next((i for i, pt in enumerate(mph[1]) if pt["map_point_type"] == "boss"), None)
    if bi is None: continue
    floors = {}; g = 0
    for act, pts in enumerate(mph, 1):
        for pt in pts: g += 1; floors[g] = (act, room_kind(pt))
    boss_floor = sum(len(x) for x in mph[0]) + bi + 1
    rel = collections.Counter(); per_act = collections.defaultdict(collections.Counter); visits = collections.Counter(); starters = 0; gained = 0
    for fl, (act, k) in floors.items():
        if fl < boss_floor: visits[k] += 1
    for r in d["players"][0]["relics"]:
        fl = r.get("floor_added_to_deck", 1)
        if fl >= boss_floor: continue
        if r["id"] in STARTER: starters += 1; continue
        act, k = floors.get(fl, (0, "unknown floor")); rel[k] += 1; per_act[act][k] += 1; gained += 1
    run = {"player": d.get("username"), "win": d.get("win"), "total": gained + starters, "gained": gained, "starter": starters, "src": rel, "act": per_act, "visits": visits}
    players[d.get("username")].append(run); allruns.append(run)
def pct(v, p): v = sorted(v); return v[int(p * (len(v) - 1))]
def table(runs):
    n = len(runs); tot = [r["total"] for r in runs]; src = collections.Counter(); a1 = collections.Counter(); a2 = collections.Counter(); vis = collections.Counter()
    for r in runs:
        src.update(r["src"]); a1.update(r["act"].get(1, {})); a2.update(r["act"].get(2, {})); vis.update(r["visits"])
    gained = sum(r["gained"] for r in runs)
    rows = {k: {"relics": c, "per_run": round(c / n, 2), "share_of_gained": round(100 * c / gained, 1), "act1_per_run": round(a1[k] / n, 2), "act2_per_run": round(a2[k] / n, 2),
                "visits_per_run": round(vis[k] / n, 2), "relics_per_visit": round(c / vis[k], 2) if vis[k] else None} for k, c in sorted(src.items(), key=lambda x: -x[1])}
    return {"runs": n, "wins": sum(bool(r["win"]) for r in runs), "total_relics_mean": round(st.mean(tot), 2), "total_median": st.median(tot), "p10": pct(tot, .1), "p90": pct(tot, .9),
            "starter_mean": round(st.mean(r["starter"] for r in runs), 2), "gained_mean": round(st.mean(r["gained"] for r in runs), 2), "by_source": rows}
out = {"all": table(allruns), "by_player": {p: table(rs) for p, rs in sorted(players.items(), key=lambda x: -sum(bool(r["win"]) for r in x[1]) / len(x[1]))}}
(root / "docs/data/codex_relic_sources.json").write_text(json.dumps(out, indent=1))
A = out["all"]
L = ["# Relic sources before the Act 2 boss (top-player Codex cohort)", "",
     f"{A['runs']} runs that reached the Act 2 boss (A10 Ironclad, 6 players). Only relics added before the Act 2 boss floor; the starter relic (Burning Blood) is counted separately.",
     f"**Total relics at the Act 2 boss: mean {A['total_relics_mean']}, median {A['total_median']}, p10 {A['p10']}, p90 {A['p90']}** (starter {A['starter_mean']} + gained {A['gained_mean']}).", "",
     "## By source (all runs)", "| source | relics | per run | share of gained | Act 1 per run | Act 2 per run | room visits per run | relics per visit |", "|---|---|---|---|---|---|---|---|"]
for k, r in A["by_source"].items(): L.append(f"| {k} | {r['relics']} | {r['per_run']} | {r['share_of_gained']}% | {r['act1_per_run']} | {r['act2_per_run']} | {r['visits_per_run']} | {r['relics_per_visit']} |")
L += ["", "## By player (skill split: ordered by win rate of the run)", "| player | runs | win rate | total mean (median) | gained | " + " | ".join(["ancient", "elite", "treasure", "shop", "event", "boss"]) + " |", "|---|---|---|---|---|" + "---|" * 6]
for p, t in out["by_player"].items():
    b = t["by_source"]; L.append(f"| {p} | {t['runs']} | {round(100 * t['wins'] / t['runs'])}% | {t['total_relics_mean']} ({t['total_median']}) | {t['gained_mean']} | " + " | ".join(str(b.get(k, {}).get("per_run", 0)) for k in ["ancient", "elite", "treasure", "shop", "event", "boss"]) + " |")
L += ["", "## Notes", "- Source = room kind of the floor in `floor_added_to_deck`; `unknown` rooms are resolved through the room's own type (event, or a monster/shop/treasure/elite hiding behind the ? room).",
      "- The export does not say *why* a relic arrived on a floor: relics from events, from elite/boss rewards and from shop purchases are attributed by room, so an event that grants a relic counts as `event`; a relic gained by a card or potion effect mid-fight counts as the fight's room (`monster`/`elite`/`boss`).",
      "- `ancient` includes the Neow choice at floor 1 and the act-start ancients of Acts 2 (Act 3 is beyond the boss). Boss relics from the Act 1 boss count under `boss` (Act 1).", "- Our own agent's 6.1 relics is not measured here; compare with the same breakdown on our run logs."]
(root / "docs/data/codex_relic_sources.md").write_text("\n".join(L) + "\n"); print("\n".join(L[:30]))
