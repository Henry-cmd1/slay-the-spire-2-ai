"""Rewind Doctor (v9, docs/PLAN.md): rewind each lost run to its macro decisions and find the cause.

For a seed the champion loses, every macro decision in the last `--floors` floors before death
(map path, rest site, shop, event, card reward) is a branch point. The seed is replayed with the
same earlier actions, an alternative is forced at that point (up to `--alts` per decision), and
the champion plays the rest. The game is deterministic for a seed and action sequence, so the
branches differ only by that decision. `--replays` repeats each branch to average the small
runner noise at event card rewards.

Outputs in .data/rewind/:
- labels.jsonl: per decision, the state snapshot, the options and each option's outcome
  (score, acts cleared, floor). Same state, same future: causal labels for the macro heads.
- runs.jsonl: per lost seed, the death, the decisions tried, and the cause (earliest decision
  whose change survives past the act the run died in).
- cause_report.json: cause counts by decision type and act.

    python simulator/rewind.py --seeds 1000 --workers 24 --tag r1
"""
import argparse
import json
import pathlib
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import ab_test
import agent_v6
from compare import game_score
from features import snapshot
from full_run import action, practice
import train_v6

OUT = pathlib.Path(__file__).resolve().parent.parent / ".data" / "rewind"
MACRO = ("map_select", "rest_site", "shop", "event_choice", "card_reward")


def kind_of(state):
    decision = state.get("decision")
    if decision not in MACRO:
        return None
    if decision == "map_select" and len(state.get("choices") or []) < 2:
        return None
    if decision == "card_reward" and not state.get("cards"):
        return None
    if decision == "event_choice" and state.get("event_name") == "Neow":
        return None
    return decision


def make_agent():
    params, learned = ab_test._state["policy"]
    return agent_v6.Agent({**params, "replay_safe": 1}, learned, 0.0, net=ab_test._state["net"])


def after_forced(agent, request):
    """Keep the agent's follow-up screen in step with a forced choice."""
    name = request.get("action")
    agent.purpose = {"remove_card": "remove", "buy_relic": "best"}.get(name)
    if name == "remove_card":
        agent.removed_here = True


def play(seed, forced, record=False):
    """Play `seed`; `forced` maps the n-th macro decision to a request. With `record`, return
    every macro decision (index, kind, state, default request) as well."""
    agent = make_agent()
    seen, count = [], {"n": -1}

    def decide(state, rng):
        kind = kind_of(state)
        if kind is None:
            return agent.decide(state, rng)
        count["n"] += 1
        n = count["n"]
        if n in forced:
            agent.decide(state, rng)  # keep the agent's own bookkeeping (shop visit, picks)
            request = forced[n]
            after_forced(agent, request)
            return request
        request = agent.decide(state, rng)
        if record:
            seen.append((n, kind, state, request))
        return request

    run = practice(seed, 6000, policy="rewind", decide=decide, persist=False, keep_trace=False, fetch_map=True)
    return run, seen


def alternatives(kind, state, default, rng, cap):
    if kind == "map_select":
        opts = [action("select_map_node", col=c["col"], row=c["row"]) for c in state["choices"]]
    elif kind in ("rest_site", "event_choice"):
        opts = [action("choose_option", option_index=o["index"]) for o in state.get("options") or []
                if o.get("is_enabled", True) and not o.get("is_locked")]
    elif kind == "card_reward":
        opts = [action("select_card_reward", card_index=c["index"]) for c in state["cards"]]
        if state.get("can_skip", True):
            opts.append(action("skip_card_reward"))
    else:  # shop
        gold = state["player"]["gold"]
        opts = [action("leave_room")]
        if state.get("card_removal_cost") and gold >= state["card_removal_cost"]:
            opts.append(action("remove_card"))
        buys = [action("buy_card", card_index=c["index"]) for c in state.get("cards", [])
                if c.get("is_stocked") and c["cost"] <= gold]
        buys += [action("buy_relic", relic_index=r["index"]) for r in state.get("relics", [])
                 if r.get("is_stocked") and r["cost"] <= gold]
        rng.shuffle(buys)
        opts += buys
    if kind == "event_choice":  # never force an option whose card prompt the engine may skip
        opts = [agent_v6.replay_safe_event(state, o) for o in opts]
        opts = list(dict((json.dumps(o, sort_keys=True), o) for o in opts).values())
    opts = [o for o in opts if o != default]
    return opts[:cap - 1]


def describe(kind, state, request):
    args = request.get("args") or {}
    if kind == "map_select":
        node = next((c for c in state["choices"] if c["col"] == args.get("col") and c["row"] == args.get("row")), {})
        return node.get("type", "?")
    if kind in ("rest_site", "event_choice"):
        o = next((o for o in state.get("options") or [] if o["index"] == args.get("option_index")), {})
        return o.get("option_id") or o.get("title") or "?"
    if kind == "card_reward":
        if request["action"] == "skip_card_reward":
            return "SKIP"
        return next((c["name"] for c in state["cards"] if c["index"] == args.get("card_index")), "?")
    if request["action"] == "buy_card":
        return "card:" + next((c["name"] for c in state.get("cards", []) if c["index"] == args.get("card_index")), "?")
    if request["action"] == "buy_relic":
        return "relic:" + next((r["name"] for r in state.get("relics", []) if r["index"] == args.get("relic_index")), "?")
    return request["action"]


def outcome(run):
    return {"score": round(game_score(run), 4), "acts": run.get("acts_cleared", 0),
            "floor": run.get("total_floor", 0), "won": run.get("status") == "victory"}


def doctor(job):
    seed, floors, max_decisions, alts, replays = job
    rng = random.Random(seed)
    base_run, seen = play(seed, {}, record=True)
    result = {"seed": seed, "status": base_run.get("status"), "base": outcome(base_run), "decisions": []}
    if base_run.get("status") != "defeat":
        return result, []
    death_floor = base_run.get("total_floor", 0)
    result["death"] = {"act": base_run.get("acts_cleared", 0) + 1, "floor": death_floor}

    def total_floor(state):
        ctx = state.get("context") or {}
        return ctx.get("total_floor") or ((ctx.get("act", 1) - 1) * 17 + ctx.get("floor", 0))

    window = [s for s in seen if total_floor(s[2]) > death_floor - floors]
    # Prefer the decision types that change HP and the deck; keep their order in time.
    weight = {"rest_site": 3, "shop": 3, "map_select": 2, "event_choice": 2, "card_reward": 1}
    if len(window) > max_decisions:
        keep = sorted(window, key=lambda s: -(weight[s[1]] + rng.random()))[:max_decisions]
        window = sorted(keep, key=lambda s: s[0])
    labels = []
    for n, kind, state, default in window:
        options = [(default, outcome(base_run))]
        for alt in alternatives(kind, state, default, rng, alts):
            outs = []
            for _ in range(replays):
                run, _ = play(seed, {n: alt})
                if run.get("status") in ("defeat", "victory"):
                    outs.append(outcome(run))
            if outs:
                mean = {k: sum(o[k] for o in outs) / len(outs) for k in ("score", "acts", "floor")}
                mean["won"] = any(o["won"] for o in outs)
                options.append((alt, mean))
        if len(options) < 2:
            continue
        ctx = state.get("context") or {}
        entry = {"seed": seed, "n": n, "kind": kind, "act": ctx.get("act"), "floor": ctx.get("floor"),
                 "hp": state["player"]["hp"], "max_hp": state["player"]["max_hp"], "gold": state["player"]["gold"],
                 "snap": snapshot(state), "default": 0,
                 "options": [{"label": describe(kind, state, r), "request": r, **o} for r, o in options]}
        labels.append(entry)
        best = max(entry["options"][1:], key=lambda o: o["score"])
        result["decisions"].append({"n": n, "kind": kind, "act": entry["act"], "floor": entry["floor"],
                                    "default": entry["options"][0]["label"], "best": best["label"],
                                    "gain": round(best["score"] - entry["options"][0]["score"], 3),
                                    "survives": best["acts"] > result["base"]["acts"]})
    cause = next((d for d in result["decisions"] if d["survives"]), None)
    result["cause"] = cause and {k: cause[k] for k in ("kind", "act", "floor", "default", "best", "gain")}
    return result, labels


def report(path):
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l]
    deaths = [r for r in rows if r.get("status") == "defeat"]
    causes = [r["cause"] for r in deaths if r.get("cause")]
    by_kind = Counter(c["kind"] for c in causes)
    by_act = Counter(f"act {r['death']['act']}" for r in deaths)
    gains = Counter()
    tried = Counter()
    for r in deaths:
        for d in r["decisions"]:
            tried[d["kind"]] += 1
            gains[d["kind"]] += d["gain"] > 0.05
    swaps = Counter(f"{c['kind']}: {c['default']} -> {c['best']}" for c in causes)
    return {"lost_runs": len(deaths), "fixable": len(causes), "deaths_by_act": dict(by_act),
            "cause_by_kind": dict(by_kind.most_common()),
            "better_option_exists": {k: f"{gains[k]}/{tried[k]}" for k in tried},
            "top_swaps": swaps.most_common(25)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=1000, help="seeds to play (only losses are rewound)")
    parser.add_argument("--floors", type=int, default=12)
    parser.add_argument("--decisions", type=int, default=10)
    parser.add_argument("--alts", type=int, default=4, help="options per decision, the default included")
    parser.add_argument("--replays", type=int, default=2)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--tag", default="r1")
    parser.add_argument("--report", action="store_true", help="only rebuild cause_report.json")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    runs_path = OUT / f"runs_{args.tag}.jsonl"
    if not args.report:
        champion = train_v6.DIRECTORY / "champion_net.json"
        jobs = [(f"RW{args.tag}{i:05d}", args.floors, args.decisions, args.alts, args.replays)
                for i in range(args.seeds)]
        with ProcessPoolExecutor(args.workers, initializer=ab_test.init,
                                 initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex, \
                runs_path.open("a", encoding="utf-8") as runs, (OUT / "labels.jsonl").open("a", encoding="utf-8") as out:
            for result, labels in ex.map(doctor, jobs):
                runs.write(json.dumps(result) + "\n")
                runs.flush()
                for row in labels:
                    out.write(json.dumps(row, separators=(",", ":")) + "\n")
                out.flush()
    rep = report(runs_path)
    (OUT / f"cause_report_{args.tag}.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep), flush=True)


if __name__ == "__main__":
    main()
