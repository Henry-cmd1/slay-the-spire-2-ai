"""Traces planner fights on HUM/OUR boss specs: per-turn boss HP, Sandpit counter, Frantic Escapes played, damage and HP per turn,
potions used; summarises how deaths happen (docs/specs/boss_rules.md). Fast runner; run quiet.

    python simulator/boss_log.py --specs docs/data/human_deck_fightspecs.jsonl --encounter THE_INSATIABLE_BOSS --shuffles 10 --workers 6 --out .data/boss_logs/insatiable_hum.json"""
import argparse
import json
import pathlib
import random
from concurrent.futures import ProcessPoolExecutor

import transplant_run as T

END = T.END


def snap(state):
    p = state.get("player") or {}
    en = [e for e in (state.get("enemies") or [])]
    boss = en[0] if en else {}
    pw = {x.get("name") or x.get("id"): x.get("amount") for x in (boss.get("powers") or [])}
    mine = {x.get("name") or x.get("id"): x.get("amount") for x in (state.get("player_powers") or [])}
    return {"round": state.get("round"), "hp": p.get("hp"), "energy": state.get("energy"), "block": p.get("block"), "intent": [i.get("type") or i for i in (boss.get("intents") or [])] if isinstance(boss.get("intents"), list) else boss.get("intents"),
            "boss_hp": boss.get("hp"), "boss_block": boss.get("block"), "boss_powers": pw, "my_powers": mine,
            "hand": [c.get("id") for c in state.get("hand") or []], "n_enemies": len(en), "enemies": [{"i": e.get("index"), "name": e.get("name"), "hp": e.get("hp"), "block": e.get("block"), "powers": {(x.get("name") or x.get("id")): x.get("amount") for x in (e.get("powers") or [])}, "intents": [i.get("type") for i in (e.get("intents") or []) if isinstance(i, dict)]} for e in en], "potions": [x.get("name") for x in p.get("potions") or []]}


def play(job):
    from archive.fightspec import build_requests
    spec, shuffle, upgrades = job
    spec = T.normalise(spec)
    if not upgrades:
        spec.pop("deck_upgraded", None)
    runner = T._w["runner"]
    state = runner.send({"cmd": "batch", "requests": build_requests(spec, T._w["template"])})
    if state.get("decision") not in ("combat_play", "card_select"):
        return {"seed": spec["seed"], "built": False, "message": state.get("message")}
    rng = random.Random(f"{spec['seed']}-{shuffle}")
    if state.get("decision") == "combat_play":
        ids = T._w["verify"].deck_ids(state)
        random.Random(shuffle).shuffle(ids)
        runner.send({"cmd": "set_draw_order", "cards": ids})
        state = runner.send({"cmd": "get_state"})
    agent = T._w["agent"]
    trace, steps, last = [], 0, None
    while steps < 700 and state.get("decision") not in END and state.get("type") != "error":
        s = snap(state)
        act = agent.decide(state, rng)
        name = act.get("action")
        args = act.get("args") or {}
        card = None
        if name == "play_card" or "card_index" in args:
            try:
                card = state["hand"][args["card_index"]].get("id")
            except Exception:
                card = None
        trace.append({**s, "act": name, "card": card, "potion": args.get("potion_index", True) if "potion" in str(name) else None,
                      "args": args})
        state = runner.send(act)
        steps += 1
    died = state.get("decision") == "game_over"
    return {"seed": spec["seed"], "shuffle": shuffle, "encounter": spec["encounter"], "built": True, "died": died,
            "end": state.get("decision"), "valid": state.get("type") != "error" and steps < 700, "steps": steps, "trace": trace}


def summarise(rows):
    out = {"fights": len(rows), "wins": sum(1 for r in rows if not r["died"]), "deaths": sum(1 for r in rows if r["died"])}
    sand_dead = 0
    fe_played, turns, last_sand = [], [], []
    for r in rows:
        tr = r["trace"]
        rounds = sorted({s["round"] for s in tr if s["round"] is not None})
        turns.append(len(rounds))
        fe_played.append(sum(1 for s in tr if s["card"] and "FRANTIC" in str(s["card"]).upper()))
        sp = [s["boss_powers"].get("Sandpit") or s["boss_powers"].get("SANDPIT_POWER") or next((v for k, v in s["boss_powers"].items() if k and "and" in str(k).lower() and "pit" in str(k).lower()), None) for s in tr]
        sp = [x for x in sp if x is not None]
        last_sand.append(sp[-1] if sp else None)
        if r["died"] and sp and sp[-1] <= 1:
            sand_dead += 1
    n = max(1, len(rows))
    out.update(deaths_with_sandpit_le_1=sand_dead, mean_turns=round(sum(turns) / n, 2), mean_frantic_escapes_played=round(sum(fe_played) / n, 2),
               potions_used=sum(1 for r in rows for s in r["trace"] if s["potion"] is not None))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs", required=True)
    ap.add_argument("--template", default="../.data/gym/saves/GY516690492_2_16.json")
    ap.add_argument("--encounter", required=True)
    ap.add_argument("--upgrades", type=int, default=1)
    ap.add_argument("--shuffles", type=int, default=10)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", required=True)
    ap.add_argument("--floor", type=float, default=0)
    ap.add_argument("--extra", default="{}")
    a = ap.parse_args()
    specs = [json.loads(l) for l in pathlib.Path(a.specs).read_text(encoding="utf-8").splitlines() if l.strip()]
    specs = [s for s in specs if s["encounter"] == a.encounter][: a.limit]
    jobs = [(s, k, a.upgrades) for s in specs for k in range(a.shuffles)]
    with ProcessPoolExecutor(a.workers, initializer=T.init, initargs=(a.template, {**({"sandpit_floor": a.floor} if a.floor else {}), **json.loads(a.extra)})) as ex:
        rows = [r for r in ex.map(play, jobs, chunksize=1) if r.get("built") and r.get("valid")]
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summarise(rows), "rows": rows}), encoding="utf-8")
    print(json.dumps(summarise(rows)))


if __name__ == "__main__":
    main()
