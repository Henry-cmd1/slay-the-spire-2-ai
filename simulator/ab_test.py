"""Paired A/B test of agent parameter changes on the v7 champion (process pool).

    python simulator/ab_test.py --seeds 192 --b '{"potion_full": 1}'
"""
import argparse
import json
import math
import pathlib
from concurrent.futures import ProcessPoolExecutor
from statistics import mean, stdev

import agent_v6
import deep_net
from compare import game_score
from full_run import practice
from paths import unthrottle
import train_v6

_state = {}


def init(policy, net_path):
    unthrottle()
    _state["policy"] = policy
    _state["net"] = deep_net.load(pathlib.Path(net_path)) if net_path else None


def play(seed, overrides):
    params, learned = _state["policy"]
    if _state["net"] is not None:
        # "net_risk" overrides the ensemble's pessimism (mean - risk * spread).
        _state.setdefault("risk", _state["net"].risk)
        _state["net"].risk = overrides.get("net_risk", _state["risk"])
    search = overrides.get("boss_search")
    _state["turn_search"] = overrides.get("turn_search")
    overrides = {k: v for k, v in overrides.items() if k not in ("boss_search", "net_risk", "turn_search")}
    if search:
        # Rollout search at boss fights (simulator/fight_search.py); value = shuffles per variant.
        import fight_search
        make = lambda v: agent_v6.Agent({**params, **overrides, **v}, learned, 0.0, net=_state["net"])
        if overrides.get("turn_search") or _state.get("turn_search"):
            fs = fight_search.TurnSearch(make, shuffles=int(search))
        else:
            fs = fight_search.FightSearch(make, shuffles=int(search))
        run = practice(seed, 6000, policy="ab-test", decide=fs.decide, persist=False, keep_trace=False,
                       fetch_map=True, fight_search=fs)
        return game_score(run), run.get("acts_cleared", 0), run.get("status"), visits(run), run.get("act2_entry")
    agent = agent_v6.Agent({**params, **overrides}, learned, 0.0, net=_state["net"])
    run = practice(seed, 6000, policy="ab-test", decide=agent.decide, persist=False, keep_trace=False,
                   fetch_map=True)
    return game_score(run), run.get("acts_cleared", 0), run.get("status"), visits(run), run.get("act2_entry")


def visits(run):
    """(act, room, died) per fight, for death chance per visit (docs/PLAN.md primary metric)."""
    fights = run.get("fights") or []
    out = [(f["at"][0], f.get("room"), 0) for f in fights]
    if run.get("status") == "defeat" and out:
        out[-1] = (out[-1][0], out[-1][1], 1)
    return out


def death_rates(results):
    rows = {}
    for r in results:
        for act, room, died in r[3]:
            key = f"a{act} {room}"
            n, d = rows.get(key, (0, 0))
            rows[key] = (n + 1, d + died)
    return {k: round(100 * d / n, 1) for k, (n, d) in sorted(rows.items()) if n >= 20}


def act2_entry(results):
    """Mean HP fraction, gold, deck size and basics held when entering Act 2."""
    rows = [r[4] for r in results if len(r) > 4 and r[4]]
    if not rows:
        return {}
    n = len(rows)
    return {"n": n, "hp_frac": round(sum(e["hp"] / max(1, e["max_hp"]) for e in rows) / n, 2),
            "gold": round(sum(e["gold"] for e in rows) / n), "deck": round(sum(e["deck"] for e in rows) / n, 1),
            "basics": round(sum(e["basics"] for e in rows) / n, 1)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=192)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--a", default="{}")
    parser.add_argument("--b", required=True)
    parser.add_argument("--prefix", default="AB")
    args = parser.parse_args()
    a, b = json.loads(args.a), json.loads(args.b)
    champion = train_v6.DIRECTORY / "champion_net.json"
    seeds = [f"{args.prefix}{i:04d}" for i in range(args.seeds)]
    with ProcessPoolExecutor(args.workers, initializer=init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex:
        ra = list(ex.map(play, seeds, [a] * len(seeds)))
        rb = list(ex.map(play, seeds, [b] * len(seeds)))
    errors_a = sum(x[2] not in ("defeat", "victory") for x in ra)
    errors_b = sum(y[2] not in ("defeat", "victory") for y in rb)
    # Pairs where either arm errored (timeouts, runner crashes) are left out: an error is not a loss.
    pairs = [(x, y) for x, y in zip(ra, rb) if x[2] in ("defeat", "victory") and y[2] in ("defeat", "victory")]
    ra, rb = [x for x, _ in pairs], [y for _, y in pairs]
    diffs = [y[0] - x[0] for x, y in zip(ra, rb)]
    se = stdev(diffs) / math.sqrt(len(diffs))
    print(json.dumps({"a": a, "b": b, "seeds": len(seeds), "score_a": round(mean(x[0] for x in ra), 3),
                      "score_b": round(mean(x[0] for x in rb), 3), "mean_diff": round(mean(diffs), 3),
                      "t": round(mean(diffs) / se, 2), "act1_a": sum(x[1] >= 1 for x in ra),
                      "act1_b": sum(x[1] >= 1 for x in rb), "act2_a": sum(x[1] >= 2 for x in ra),
                      "act2_b": sum(x[1] >= 2 for x in rb),
                      "errors_a": errors_a, "errors_b": errors_b, "pairs": len(pairs),
                      "death_pct_a": death_rates(ra), "death_pct_b": death_rates(rb),
                      "act2_entry_a": act2_entry(ra), "act2_entry_b": act2_entry(rb)}))


if __name__ == "__main__":
    main()
