"""Plays whole games for a policy arm and records, per game: score, acts cleared, relics gained by source, and the
Act 2 boss-entry spec (deck, relics, potions, HP) for the transplant OUR arm. Elite-policy experiment (docs/specs/elite_policy.md).

    python simulator/arm_eval.py --arm E1 --seeds 512 --prefix MEV --workers 18 --out .data/elite/E1.json
Arms are parameter overrides on the champion policy (E0 = avoid_elites)."""
import argparse
import json
import pathlib
import re
import sys
from concurrent.futures import ProcessPoolExecutor

import ab_test
import agent_v6
import train_v6
from full_run import RUNNER_STAMP, practice
from transplant_record import relic_id

ARMS = {
    "E0": {"avoid_elites": 1},
    "E1": {"avoid_elites": 1, "avoid_from_act": 2, "map_elite_a1": 9.0},
    "E2": {"avoid_elites": 1, "avoid_from_act": 2, "map_elite_a1": 9.0, "elite_ready_T": 0.15, "elite_ready_floor": 0.7},
    "E1h": {"avoid_elites": 1, "elite_ready_T": 1.0, "elite_ready_hp_after": 0.6, "elite_ready_fixed_loss": 22, "elite_ready_priority": 9.0},
    "R1": {"avoid_elites": 1, "shop_relic_first": 1},
    "R2": {"avoid_elites": 1, "shop_relic_first": 1, "shop_save_bar": 7.0, "shop_gold": 200},
    "R3": {"avoid_elites": 1, "ancient_prior": 1},
    "G1a": {"avoid_elites": 1, "shop_relic_first": 1, "shop_save_bar": 99.0, "shop_save_reach": 120},
    "G1b": {"avoid_elites": 1, "shop_relic_first": 1, "shop_save_bar": 99.0, "shop_save_reach": 250},
    "M1": {"avoid_elites": 1, "macro_student": 1},
    "M2": {"avoid_elites": 1, "macro_rest": 1},
    "M3": {"avoid_elites": 1, "macro_ancient": 1},
    "M4": {"avoid_elites": 1, "macro_student": 1, "macro_rest": 1, "macro_ancient": 1},
    "L25": {"avoid_elites": 1, "macro_lambda": 0.25},
    "L50": {"avoid_elites": 1, "macro_lambda": 0.5},
    "L100": {"avoid_elites": 1, "macro_lambda": 1.0},
    "L200": {"avoid_elites": 1, "macro_lambda": 2.0},
    "W1": {"avoid_elites": 1, "heal_fraction": 0.4},
    "W2": {"avoid_elites": 1, "boss_heal_fraction": 0.65},
    "B1": {"avoid_elites": 1, "boss_heal_fraction": 0.95},
    "UP1": {"avoid_elites": 1, "path_gain_smith": 3.0},
    "UP2": {"avoid_elites": 1, "path_gain_smith": 5.0, "path_rest_heal": 1.0},
    "HS1": {"avoid_elites": 1, "hall_search": 3, "hall_budget": 27, "hall_margin": 0.3},
    "HS1c": {"avoid_elites": 1, "hall_search": 3, "hall_top": 2, "hall_budget": 12, "hall_margin": 0.1},
    "HS1b": {"avoid_elites": 1, "hall_search": 3, "hall_budget": 18, "hall_margin": 0.15},
    "W3": {"avoid_elites": 1, "heal_fraction": 0.4, "boss_heal_fraction": 0.65},
    "E3": {"avoid_elites": 0, "map_elite": -4.0, "elite_bonus": 13.0, "elite_hp_fraction": 0.6},
}


def one(job):
    seed, overrides = job
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent({**params, **overrides}, learned, 0.0, net=ab_test._state["net"])
    st = {"relics": None, "where": ("start", "start"), "gained": [], "spec": None, "elites": [0, 0]}

    def observe(state):
        ctx = state.get("context") or {}
        p = state.get("player") or {}
        names = sorted(r["name"] for r in p.get("relics") or [])
        if st["relics"] is not None and len(names) > len(st["relics"]):
            new = [n for n in names if n not in st["relics"]] or names[-1:]
            for n in new:
                st["gained"].append({"relic": n, "act": ctx.get("act"), "from": st["where"][0], "room": st["where"][1]})
        if p:
            st["relics"] = names
        if state.get("decision") == "combat_play":
            if st["where"][0] != "combat" or st["where"][2:] != (ctx.get("floor"),):
                pass
            st["where"] = ("combat:" + str(ctx.get("room_type")), ctx.get("room_type"), ctx.get("floor"))
            if ctx.get("act") == 2 and ctx.get("room_type") == "Boss" and st["spec"] is None:
                st["spec"] = {"seed": "ARM" + seed, "ascension": 0, "character": "Ironclad",
                              "deck": [c["id"].split(".", 1)[-1] for c in p["deck"]],
                              "deck_upgraded": [int(bool(c.get("upgraded"))) for c in p["deck"]],
                              "relics": [relic_id(r["name"]) for r in p["relics"]],
                              "potions": [relic_id(x["name"]) for x in (p.get("potions") or [])],
                              "hp": p["hp"], "max_hp": p["max_hp"], "gold": p.get("gold", 0),
                              "encounter": ctx["boss"]["id"], "act": 2, "source": seed}
        elif state.get("decision") in ("shop", "event_choice", "treasure", "rest_site", "rewards", "card_reward", "map_select"):
            st["where"] = (state["decision"], ctx.get("room_type"), ctx.get("floor"))

    audit = {"rooms": {}, "shops": [], "ancients": [], "treasures": []}
    seen = set()
    raw_decide = agent.decide

    def audited(state, rng):
        req = raw_decide(state, rng)
        try:
            ctx = state.get("context") or {}
            dec = state.get("decision")
            key = (ctx.get("act"), ctx.get("floor"))
            rt = ctx.get("room_type")
            if dec in ("combat_play", "shop", "event_choice", "treasure", "rest_site", "rewards", "card_reward", "card_select") and key not in seen and rt:
                seen.add(key)
                audit["rooms"][rt] = audit["rooms"].get(rt, 0) + 1
            p = state.get("player") or {}
            if dec == "map_select" and req.get("action") == "select_map_node":
                a2 = req.get("args") or {}
                pick = next((c.get("type") for c in state.get("choices", []) if c.get("col") == a2.get("col") and c.get("row") == a2.get("row")), None)
                audit.setdefault("picked", {})
                audit["picked"][pick] = audit["picked"].get(pick, 0) + 1
                for t in {c.get("type") for c in state.get("choices", [])}:
                    audit.setdefault("offered", {})
                    audit["offered"][t] = audit["offered"].get(t, 0) + 1
            if dec == "rest_site" and req.get("action") == "choose_option":
                idx = (req.get("args") or {}).get("option_index")
                opt = next((o for o in state.get("options", []) if o.get("index") == idx), {})
                audit.setdefault("rests", []).append({"act": ctx.get("act"), "hp_frac": round(p.get("hp", 0) / max(1, p.get("max_hp", 1)), 2),
                                                      "choice": (opt.get("option_id") or "").upper()})
            if dec == "card_select" and rt == "RestSite" and req.get("action") == "select_cards":
                cards = state.get("cards") or []
                picked = [c for c in cards if str(c.get("index")) in str((req.get("args") or {}).get("indices", "")).split(",")]
                audit.setdefault("upgraded", []).append({"act": ctx.get("act"), "cards": [c.get("id") for c in picked]})
            if dec == "shop":
                if not audit["shops"] or audit["shops"][-1]["key"] != list(key):
                    audit["shops"].append({"key": list(key), "gold_entry": p.get("gold"), "removal_cost": state.get("card_removal_cost"),
                                           "relics_offered": [(r["name"], r["cost"]) for r in state.get("relics", []) if r.get("is_stocked")],
                                           "bought": []})
                a = req.get("action", "")
                if a.startswith("buy") or a == "remove_card":
                    audit["shops"][-1]["bought"].append([a, (p.get("gold"))])
                if a == "leave_room":
                    audit["shops"][-1]["gold_exit"] = p.get("gold")
                    audit["shops"][-1]["relics_affordable_at_exit"] = [r["name"] for r in state.get("relics", []) if r.get("is_stocked") and r["cost"] <= (p.get("gold") or 0)]
            elif dec == "event_choice":
                audit["ancients"].append({"event": state.get("event_name"), "options": [o.get("title") for o in state.get("options", [])],
                                          "act": ctx.get("act"), "floor": ctx.get("floor"), "room": rt, "chosen_index": (req.get("args") or {}).get("option_index")})
            elif dec == "treasure":
                audit["treasures"].append({"act": ctx.get("act"), "action": req.get("action")})
        except Exception as e:
            audit["error"] = repr(e)
        return req

    fs = None
    if overrides.get("hall_search"):
        import live_search
        base = {k: v for k, v in overrides.items() if k not in ("hall_search", "hall_margin", "hall_budget", "hall_room", "hall_acts", "hall_top")}
        make = lambda v: agent_v6.Agent({**params, **base, **v}, learned, 0.0, net=ab_test._state["net"])
        fs = live_search.HallSearch(make, shuffles=int(overrides["hall_search"]), budget=int(overrides.get("hall_budget", 45)), top=int(overrides.get("hall_top", 3)),
                                    margin=float(overrides.get("hall_margin", 1.0)), room=overrides.get("hall_room", "Monster"),
                                    acts=tuple(overrides.get("hall_acts", [2])))
        agent.decide = audited          # the search wraps the audited agent
        fs.agent = agent
        run = practice(seed, 6000, policy="arm-eval", decide=fs.decide, persist=False, keep_trace=False, fetch_map=True, observe=observe, fight_search=fs)
    else:
        run = practice(seed, 6000, policy="arm-eval", decide=audited, persist=False, keep_trace=False, fetch_map=True, observe=observe)
    fights = run.get("fights") or []
    elites = [f for f in fights if f.get("room") == "Elite"]
    return {"seed": seed, "score": ab_test.game_score(run),
            "acts": run.get("acts_cleared", 0), "status": run.get("status"), "error": run.get("error"),
            "search": (fs.stats if fs else None), "gained": st["gained"], "spec": st["spec"], "audit": audit, "elite_fights": [(f["at"][0]) for f in elites],
            "died_at": (fights[-1].get("room"), fights[-1]["at"][0]) if run.get("status") == "defeat" and fights else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True)
    ap.add_argument("--seeds", type=int, default=512)
    ap.add_argument("--prefix", default="MEV")
    ap.add_argument("--workers", type=int, default=18)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds-file", help="text/json file with one seed name per line (or a JSON list); overrides --seeds/--prefix")
    a = ap.parse_args()
    champion = train_v6.DIRECTORY / "champion_net.json"
    seeds = [f"{a.prefix}{i:04d}" for i in range(a.seeds)]
    if a.seeds_file:
        import json as _j
        txt = open(a.seeds_file, encoding="utf-8").read().strip()
        seeds = _j.loads(txt) if txt.startswith("[") else [l.strip() for l in txt.splitlines() if l.strip()]
    with ProcessPoolExecutor(a.workers, initializer=ab_test.init, initargs=(train_v6.base_policy(), str(champion))) as ex:
        rows = list(ex.map(one, [(s, ARMS[a.arm]) for s in seeds], chunksize=1))
    ok = [r for r in rows if r["status"] in ("defeat", "victory")]
    n = max(1, len(ok))
    specs = [r["spec"] for r in ok if r["spec"]]
    by_src = {}
    for r in ok:
        if r["spec"] is None:
            continue
        for g in r["gained"]:
            by_src.setdefault(g["from"].split(":")[-1] if g["from"].startswith("combat") else g["from"], 0)
            by_src[g["from"].split(":")[-1] if g["from"].startswith("combat") else g["from"]] += 1
    summary = {"arm": a.arm, "overrides": ARMS[a.arm], "stamp": RUNNER_STAMP, "valid_over_run": [len(ok), len(rows)],
               "score": round(sum(r["score"] for r in ok if r["score"] is not None) / n, 3),
               "act1_clear": round(sum(r["acts"] >= 1 for r in ok) / n, 3),
               "boss_entries_act2": len(specs), "act2_clear": round(sum(r["acts"] >= 2 for r in ok) / n, 4),
               "act2_boss_clear_given_entry": round(sum(r["acts"] >= 2 for r in ok if r["spec"]) / max(1, len(specs)), 3),
               "relics_at_entry_mean": round(sum(len(s["relics"]) for s in specs) / max(1, len(specs)), 2),
               "potions_at_entry_mean": round(sum(len(s["potions"]) for s in specs) / max(1, len(specs)), 2),
               "relics_gained_by_source_per_entry": {k: round(v / max(1, len(specs)), 2) for k, v in sorted(by_src.items(), key=lambda kv: -kv[1])},
               "elite_fights_per_game": round(sum(len(r["elite_fights"]) for r in ok) / n, 2)}
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "rows": rows}), encoding="utf-8")
    (out.with_suffix(".specs.jsonl")).write_text("\n".join(json.dumps(s) for s in specs) + "\n", encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
