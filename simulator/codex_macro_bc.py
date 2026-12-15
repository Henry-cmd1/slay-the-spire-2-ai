"""Macro-decision shards from the cached top-player Codex runs, for v11 behaviour cloning (docs/specs/v11_prep.md package C).

One row per decision: card reward (offered ids, picked index or -1 for skip), rest site, shop purchases, relic choice, event/Neow choice.
State before the decision: act, global floor, hp, max_hp, gold, deck (card id + upgraded count, rebuilt from the run log), relics owned.
Rows carry run id, player and a split (run-level crc32 % 10 == 0 held out, same rule as student_bc.held_out, never mixed with training runs).
usage: python3 simulator/codex_macro_bc.py [cache_dir] [out_dir]   (no network; reads the cache made by codex_top.py)
"""
import gzip, json, pathlib, sys, collections, zlib
cache = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "~/spire-codex/top").expanduser()
out = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else ".data/v11/codex_macro")
out.mkdir(parents=True, exist_ok=True)
STARTER = ["CARD.STRIKE_IRONCLAD"] * 5 + ["CARD.DEFEND_IRONCLAD"] * 4 + ["CARD.BASH"]

def split(run_id): return "heldout" if zlib.crc32(run_id.encode("utf-8")) % 10 == 0 else "train"  # same rule as student_bc.held_out

import random
def shuffled(options, choice, run, floor, kind):
    """The export lists the picked option first (index 0 in 100% of relic rows, 68% of card rows): the screen order is lost, so
    shuffle with a fixed per-row seed and move the choice index with it; never train on the raw order."""
    order = list(range(len(options))); random.Random(zlib.crc32(f"{run}|{floor}|{kind}".encode())).shuffle(order)
    new = [options[i] for i in order]
    return new, (order.index(choice) if choice >= 0 else -1)

def title(x): return (x.get("title") or {}).get("key", "").split(".")[0] if isinstance(x, dict) else str(x)

rows = []; counts = collections.Counter()
for f in sorted(cache.glob("*.json")):
    d = json.load(open(f)); run = f.stem
    deck = collections.Counter({c: 1 for c in []}); cards = {}  # id -> [count, upgraded]
    for c in STARTER: cards.setdefault(c, [0, 0])[0] += 1
    relics = ["RELIC.BURNING_BLOOD"]; floor = 0; potions = []
    pl0 = (d.get("players") or [{}])[0]; slots = pl0.get("max_potion_slot_count")
    meta = {"ascension": d.get("ascension"), "build": d.get("build_id"), "acts": d.get("acts"), "modifiers": d.get("modifiers"), "potion_slots": slots}
    act_counts = collections.Counter(); last_dmg = 0
    for act, pts in enumerate(d.get("map_point_history", []), 1):
        act_counts = collections.Counter()  # per act: rooms visited before this one
        for pt in pts:
            floor += 1
            ps = (pt.get("player_stats") or [{}])[0]
            ty = pt["map_point_type"]
            base = {"run": run, "split": split(run), "act": act, "floor": floor, "room": ty,
                    "hp": ps.get("current_hp", 0) - (ps.get("hp_healed", 0) if ty == "rest_site" else 0),  # hp at decision time (after the fight for rewards)
                    "max_hp": ps.get("max_hp"), "gold": ps.get("current_gold", 0) + (ps.get("gold_spent", 0) if ty in ("shop", "unknown") else 0),
                    **meta, "potions": list(potions), "floor_in_act": sum(act_counts.values()) + 1, "elites_act": act_counts["elite"], "fights_act": act_counts["monster"], "rests_act": act_counts["rest_site"],
                    "shops_act": act_counts["shop"], "unknowns_act": act_counts["unknown"], "hp_lost_last_fight": last_dmg, "boss_relic": ty in ("boss", "treasure_boss"),
                    "deck": sorted((c, v[0], v[1]) for c, v in cards.items() if v[0] > 0), "relics": list(relics), "win": d.get("win")}
            cc = ps.get("card_choices")
            if cc and ty != "shop":
                ids = [x["card"]["id"] for x in cc]; picked = [i for i, x in enumerate(cc) if x.get("was_picked")]
                ids, ch = shuffled(ids, picked[0] if picked else -1, run, floor, "card_reward")
                rows.append({**base, "type": "card_reward", "options": ids, "choice": ch})
            if ps.get("rest_site_choices"):
                rows.append({**base, "type": "rest", "choice": ps["rest_site_choices"]})
            if ty == "shop":
                rows.append({**base, "type": "shop", "offered_cards": shuffled([x["card"]["id"] for x in (cc or [])], -1, run, floor, "shop_c")[0],
                             "offered_relics": shuffled([x["choice"] for x in ps.get("relic_choices", [])], -1, run, floor, "shop_r")[0], "offered_potions": shuffled([x["choice"] for x in ps.get("potion_choices", [])], -1, run, floor, "shop_p")[0],
                             "bought": {"cards": [c["id"] for c in ps.get("cards_gained", [])], "relics": ps.get("bought_relics", []), "potions": ps.get("bought_potions", []),
                                        "colorless": ps.get("bought_colorless", []), "removed": [c.get("id") if isinstance(c, dict) else c for c in ps.get("cards_removed", [])]}})
            rc = ps.get("relic_choices")
            if rc and ty not in ("shop", "ancient"):
                ro, ch = shuffled([x["choice"] for x in rc], next((i for i, x in enumerate(rc) if x.get("was_picked")), -1), run, floor, "relic")
                rows.append({**base, "type": "relic_choice", "options": ro, "choice": ch})
            if ty == "ancient" and ps.get("ancient_choice"):
                ac = ps["ancient_choice"]; ao, ch = shuffled([x.get("TextKey") for x in ac], next((i for i, x in enumerate(ac) if x.get("was_chosen")), -1), run, floor, "ancient")
                rows.append({**base, "type": "ancient", "options": ao, "choice": ch})
            elif ty == "unknown" and ps.get("event_choices"):
                rows.append({**base, "type": "event", "event": (pt.get("rooms") or [{}])[0].get("model_id"), "choice": [title(x) for x in ps["event_choices"]]})
            # update potions, per-act room counts and last fight damage after the decision
            for x in (ps.get("potion_choices") or []):
                if x.get("was_picked") and len(potions) < (slots or 3): potions.append(x["choice"])
            for x in ps.get("bought_potions", []): potions.append(x)
            for x in list(ps.get("potion_used", [])) + list(ps.get("potion_discarded", [])):
                if x in potions: potions.remove(x)
            act_counts[ty] += 1
            if ty in ("monster", "elite", "boss"): last_dmg = ps.get("damage_taken", 0)
            # update deck / relics after the decision
            for c in ps.get("cards_gained", []): cards.setdefault(c["id"], [0, 0])[0] += 1
            for c in ps.get("cards_removed", []):
                cid = c.get("id") if isinstance(c, dict) else c
                if cid in cards and cards[cid][0] > 0: cards[cid][0] -= 1
            for c in ps.get("upgraded_cards", []):
                if c in cards: cards[c][1] += 1
            for x in (ps.get("relic_choices") or []):
                if x.get("was_picked"): relics.append(x["choice"])
            for x in (ps.get("ancient_choice") or []):
                if x.get("was_chosen"): relics.append("RELIC." + x["TextKey"])
for r in rows: counts[(r["type"], r["split"])] += 1
by = collections.defaultdict(list)
for r in rows: by[r["type"]].append(r)
for t, rs in by.items():
    with gzip.open(out / f"{t}.jsonl.gz", "wt") as g:
        for r in rs: g.write(json.dumps(r, separators=(",", ":")) + "\n")
(out / "README.json").write_text(json.dumps({"source": "Spire Codex top cohort cache (A10 Ironclad, game builds 0.109-0.115 mixed, see build_id per run)", "rows": {f"{t}/{s}": n for (t, s), n in sorted(counts.items())}}, indent=1))
print(json.dumps({f"{t}/{s}": n for (t, s), n in sorted(counts.items())}))
