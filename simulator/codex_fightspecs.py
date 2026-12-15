"""Fight specs from top-player Act 2 boss entries (human-deck transplant test; format = sts2-fastsim archive/fightspec.py).
usage: python3 simulator/codex_fightspecs.py [--n 50] [--decomp ~/sts2-ai/decomp] -> docs/data/human_deck_fightspecs.jsonl (+ notes in docs/data/human_deck_fightspecs.md)
Deck at boss entry = the run's final deck restricted to cards added on a floor before the Act 2 boss, with upgrade counts taken from the run log
(upgraded_cards before the boss), so later Act 3 smiths and removals do not leak in. Relics: final relics added before the boss. Potions: rebuilt from
picks/purchases/uses (approximate). HP/max HP/gold: the state after the last room before the boss (rest sites included).
Ids are the game's own ModelId entries (CARD.X -> X); checked against the class names in the decompiled sts2.dll (--decomp); unmatched ids are flagged per row."""
import argparse, collections, json, pathlib, re, sys
ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=50)
ap.add_argument("--cache", default="~/spire-codex/top"); ap.add_argument("--decomp", default="~/sts2-ai/decomp"); ap.add_argument("--prefer", default="v0.111")
a = ap.parse_args(); root = pathlib.Path(__file__).resolve().parent.parent
dec = pathlib.Path(a.decomp).expanduser() / "MegaCrit.Sts2.Core.Models"
def snake(n): return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", n).upper()
known = {k: {snake(p.stem) for p in pathlib.Path(str(dec) + "." + d).glob("*.cs")} for k, d in (("card", "Cards"), ("relic", "Relics"), ("potion", "Potions"), ("enc", "Encounters"))}
runs = []
for f in sorted(pathlib.Path(a.cache).expanduser().glob("*.json")):
    d = json.load(open(f)); mph = d.get("map_point_history", [])
    if len(mph) < 2: continue
    boss = next((i for i, pt in enumerate(mph[1]) if pt["map_point_type"] == "boss"), None)
    if boss is None or boss == 0: continue
    runs.append((f.stem, d, boss))
def build_spec(run, d, boss):
    mph = d["map_point_history"]; floor_before = sum(len(x) for x in mph[0]) + boss  # global floor index of the point before the boss
    boss_floor = floor_before + 1; pre = mph[1][boss - 1]["player_stats"][0]
    upg = collections.Counter(); potions = []; slots = d["players"][0].get("max_potion_slot_count") or 3
    for act in mph:
        for i, pt in enumerate(act):
            ps = (pt.get("player_stats") or [{}])[0]
            for x in ps.get("potion_choices") or []:
                if x.get("was_picked") and len(potions) < slots: potions.append(x["choice"])
            potions += ps.get("bought_potions", [])
            for x in list(ps.get("potion_used", [])) + list(ps.get("potion_discarded", [])):
                if x in potions: potions.remove(x)
            if act is mph[1] and i == boss - 1: break
            if act is mph[1] and i >= boss: break
            for c in ps.get("upgraded_cards", []): upg[c] += 1
        else: continue
        break
    deck, ups, flags, enchanted = [], [], [], []
    left = dict(upg)
    for c in d["players"][0]["deck"]:
        if c.get("floor_added_to_deck", 1) > boss_floor - 1: continue
        cid = c["id"].split(".", 1)[1]; deck.append(cid)
        u = 1 if left.get(c["id"], 0) > 0 else 0
        if u: left[c["id"]] -= 1
        ups.append(u)
        if cid not in known["card"]: flags.append("card:" + cid)
        if c.get("enchantment"): enchanted.append(cid)
    relics = [r["id"].split(".", 1)[1] for r in d["players"][0]["relics"] if r.get("floor_added_to_deck", 1) <= boss_floor - 1]
    flags += ["relic:" + r for r in relics if r not in known["relic"]]
    pots = [p.split(".", 1)[1] for p in potions]; flags += ["potion:" + p for p in pots if p not in known["potion"]]
    enc = mph[1][boss]["rooms"][0]["model_id"].split(".", 1)[1]
    if enc not in known["enc"]: flags.append("encounter:" + enc)
    return {"seed": f"TX{run[:8]}", "ascension": d.get("ascension"), "character": "Ironclad", "deck": deck, "deck_upgraded": ups, "relics": relics, "potions": pots,
            "hp": pre["current_hp"], "max_hp": pre["max_hp"], "gold": pre["current_gold"], "encounter": enc, "room": "combat",
            "codex": {"run": run, "player": d.get("username"), "build": d.get("build_id"), "won_run": d.get("win"), "act2_boss_floor": boss_floor,
                      "outcome_at_boss": "died" if d.get("killed_by_encounter", "").endswith(enc) else "survived"},
            "enchanted_cards": enchanted, "unmapped": flags}
specs = [build_spec(*r) for r in runs]
specs = [s for s in specs if s["hp"] and 12 <= len(s["deck"]) <= 45]
# core mapped = no unmapped card/relic/encounter; prefer our build family, then spread across players
good = [s for s in specs if not any(f.startswith(("card:", "relic:", "encounter:")) for f in s["unmapped"])]
good.sort(key=lambda s: (not str(s["codex"]["build"]).startswith(a.prefer), s["codex"]["run"]))
n_good_all = len(good)
pref = [s for s in good if str(s["codex"]["build"]).startswith(a.prefer)]
if len(pref) >= a.n: good = pref  # same build family as our dll (0.111.x) when there are enough
byp = collections.defaultdict(list)
for s in good: byp[s["codex"]["player"]].append(s)
pick = []
while len(pick) < a.n and any(byp.values()):
    for p in sorted(byp):
        if byp[p] and len(pick) < a.n: pick.append(byp[p].pop(0))
out = root / "docs/data/human_deck_fightspecs.jsonl"
out.write_text("\n".join(json.dumps(s, separators=(",", ":")) for s in pick) + "\n")
tot = collections.Counter(); 
for s in specs:
    for f in s["unmapped"]: tot[f.split(":")[0]] += 1
print(json.dumps({"runs_with_act2_boss": len(runs), "specs_built": len(specs), "specs_fully_mapped_all_builds": n_good_all, "written": len(pick), "by_player": dict(collections.Counter(s["codex"]["player"] for s in pick)),
                  "builds": dict(collections.Counter(s["codex"]["build"] for s in pick)), "flag_counts_all_specs": dict(tot), "boss": dict(collections.Counter(s["encounter"] for s in pick)),
                  "outcome": dict(collections.Counter(s["codex"]["outcome_at_boss"] for s in pick)), "deck_mean": round(sum(len(s["deck"]) for s in pick) / max(1, len(pick)), 1), "unmapped_in_written": sum(bool(s["unmapped"]) for s in pick), "specs_with_enchanted_cards": sum(bool(s["enchanted_cards"]) for s in pick), "preferred_pool": len(pref)}))
