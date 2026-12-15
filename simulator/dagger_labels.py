"""DAgger-style labels for card rewards (docs/PLANNING_LOG entry 44): for each champion card-reward screen in Acts 1-2, play
every option (including skip) from the same seed with the champion continuing, and record the outcome per option.

    python simulator/dagger_labels.py --prefix DG --start 0 --count 256 --workers 6 --out .data/dagger/labels_rog.jsonl

Each output line = one screen: seed, index, act, floor, `row` (macro_student._row: deck/relics/hp/gold/floor as the student sees it),
`options` (card ids + SKIP), `default` (champion's pick as an index into options), and per option `score`, `acts`, `status`, `entry` (Act 2 boss entry dict if reached).
The game is deterministic for fixed actions, so there is one sample per option; noise = event-page race (see `retest`)."""
import argparse
import json
import pathlib
from concurrent.futures import ProcessPoolExecutor

import ab_test
from full_run import RUNNER_STAMP
import macro_student
import seed_search
import train_v6
from compare import game_score
from full_run import practice


STAMP = {"runner": RUNNER_STAMP, "net": "3c133258bb89", "note": "champion = records/v5 champion + v6 params_override + agent_v6 defaults (sandpit 5, rocket first)"}


def collect(seed, max_reward):
    """Play the champion once, capturing the first `max_reward` card-reward screens (not from events)."""
    agent = seed_search.make_agent()
    screens = []

    def decide(state, rng):
        request = agent.decide(state, rng)
        if state.get("decision") == "card_reward" and not state.get("from_event") and len(screens) < max_reward \
                and state["context"].get("act", 1) <= 2:
            cards = state.get("cards") or []
            ids = [c["id"] for c in cards] + (["SKIP"] if state.get("can_skip", True) else [])
            if request.get("action") == "skip_card_reward":
                default = len(cards)
            else:
                default = next((k for k, c in enumerate(cards) if c["index"] == request["args"].get("card_index")), None)
            screens.append({"index": len(screens), "act": state["context"].get("act"), "floor": state["context"].get("floor"),
                            "row": macro_student._row(state, "card_reward"), "options": ids, "default": default,
                            "requests": [{"cmd": "action", "action": "select_card_reward", "args": {"card_index": c["index"]}} for c in cards]
                            + ([{"cmd": "action", "action": "skip_card_reward", "args": {}}] if state.get("can_skip", True) else [])})
        return request

    run = practice(seed, 6000, policy="dagger", decide=decide, persist=False, keep_trace=False, fetch_map=True)
    return run, screens


class Stop(Exception):
    pass


def cont(seed, forced, k, horizon_act):
    """Continue `seed` with the screen's forced pick; continuation seed k>0 re-shuffles every fight's draw order (later RNG only).
    Stops at the horizon act's boss fight. Outcome: readiness at that boss entry, or how far we got if we died first."""
    from gym import shuffled_ids
    import random
    agent = seed_search.make_agent()
    st = {"reward": -1, "fight": None, "floor": 0, "res": None}

    def decide(state, rng):
        ctx = state.get("context") or {}
        if ctx.get("floor") is not None:
            st["floor"] = max(st["floor"], ctx["floor"] + 17 * (ctx.get("act", 1) - 1))
        dec = state.get("decision")
        if dec == "combat_play" and ctx.get("room_type") == "Boss" and ctx.get("act") == horizon_act:
            p = state["player"]
            st["res"] = {"reached": True, "hp": p["hp"], "max_hp": p["max_hp"], "upg": sum(1 for c in p.get("deck") or [] if c.get("upgraded")),
                         "relics": len(p.get("relics") or []), "deck": len(p.get("deck") or [])}
            raise Stop()
        if dec == "combat_play" and k > 0 and state.get("round") == 1 and st["fight"] != (ctx.get("act"), ctx.get("floor")):
            st["fight"] = (ctx.get("act"), ctx.get("floor"))
            ids = shuffled_ids(state, random.Random(f"{seed}-{k}-{st['fight']}"))
            pre = [{"cmd": "set_draw_order", "cards": ids}]
            request = agent.decide(state, rng)
            return {**request, "_pre": pre}
        request = agent.decide(state, rng)
        if dec == "card_reward" and not state.get("from_event"):
            st["reward"] += 1
            if st["reward"] in forced:
                request = forced[st["reward"]]
        return request

    try:
        run = practice(seed, 6000, policy="dagger", decide=decide, persist=False, keep_trace=False, fetch_map=True)
    except Stop:
        return st["res"]
    return {"reached": False, "floor": st["floor"], "status": run.get("status")}


def readiness(res, screen_floor, boss_floor):
    if res is None:
        return None
    if res.get("reached"):
        return round(1.0 + res["hp"] / max(1, res["max_hp"]), 4)
    return round(0.5 * max(0, res["floor"] - screen_floor) / max(1, boss_floor - screen_floor), 4)


def label_seed(job):
    seed, max_reward, K = job
    base, screens = collect(seed, max_reward)
    if base.get("status") not in ("defeat", "victory"):
        return []
    out = []
    for sc in screens:
        boss_floor = 17 if sc["act"] == 1 else 34
        res = []
        for kk, req in enumerate(sc["requests"]):
            outs = [cont(seed, {sc["index"]: req}, c, sc["act"]) for c in range(1, K + 1)]
            res.append({"outcomes": outs, "readiness": [readiness(o, sc["row"]["floor"], boss_floor) for o in outs]})
        out.append({"seed": seed, "index": sc["index"], "act": sc["act"], "floor": sc["floor"], "row": sc["row"], "options": sc["options"],
                    "default": sc["default"], "K": K, "results": res})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="DG")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--count", type=int, default=256)
    ap.add_argument("--max-reward", type=int, default=8)
    ap.add_argument("--K", type=int, default=4)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--mod", type=int, default=1)
    ap.add_argument("--rems", default="0", help="keep seed indexes i with i%mod in this comma list (Windows host 0,1,2 / Mac 3 with --mod 4)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    champion = train_v6.DIRECTORY / "champion_net.json"
    rems = {int(x) for x in a.rems.split(",")}
    seeds = [f"{a.prefix}{i:05d}" for i in range(a.start, a.start + a.count) if i % a.mod in rems]
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        done = {json.loads(l)["seed"] for l in out.open(encoding="utf-8") if l.strip()}
    todo = [(s, a.max_reward, a.K) for s in seeds if s not in done]
    with ProcessPoolExecutor(a.workers, initializer=ab_test.init, initargs=(train_v6.base_policy(), str(champion))) as ex, out.open("a", encoding="utf-8") as fh:
        for rows in ex.map(label_seed, todo, chunksize=1):
            for r in rows:
                r["stamp"] = STAMP
                fh.write(json.dumps(r) + "\n")
            fh.flush()
    print(json.dumps({"seeds": len(todo), "out": str(out)}))


if __name__ == "__main__":
    main()
