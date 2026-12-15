"""Paired labels for the reranker (docs/specs/reranker.md): same-state, same-shuffle comparison of the top candidate plays.

Unit = (save, shuffle seed). The current policy plays the fight once and records its decisions. At up to M sampled
decisions we replay the recorded prefix, play each of the top-K candidate actions instead, let the same policy finish,
and label each candidate with the HP it lost (death costs extra). Advantage = mean label - label (higher is better).
Held-out fights (collect_bc2.held_out) are never labelled.

    python simulator/pair_labels.py --policy '{"reranker":1}' --minutes 60 --workers 18 --out .data/labels/r1.jsonl
"""
import argparse
import json
import os
import math
import random
import statistics
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from statistics import mean

import combat_v8
from engine import Engine
from fight_search import AFTER_FIGHT, replay_to
from gym import GYM, SAVES, shuffled_ids

DEATH_EXTRA = 15.0
DRAWS = 3     # different future draw orders per candidate (same set for every candidate)
WORST = ("Byrdonis", "Leaf Slime", "Twig Slime", "Strangler", "Axe Raider", "Tracker Raider")


def make_agent(overrides):
    import ab_test
    import agent_v6
    params, learned = ab_test._state["policy"]
    return agent_v6.Agent({**params, **overrides}, learned, 0.0, net=ab_test._state["net"])


def run(save, seed, agent, rng, prefix, first=None, draw_seed=None):
    """Fresh engine: load, shuffle, replay prefix (+ first action), then let the agent finish."""
    engine = Engine()
    try:
        return _run(engine, save, seed, agent, rng, prefix, first, draw_seed)
    except (RuntimeError, OSError):
        return None
    finally:
        engine.close()


def _run(engine, save, seed, agent, rng, prefix, first, draw_seed=None):
    state = replay_to(engine, str(SAVES / save), [])
    if state.get("decision") != "combat_play":
        return None
    start = state["player"]["hp"]
    engine.send({"cmd": "set_draw_order", "cards": shuffled_ids(state, random.Random(seed))})
    state = engine.send({"cmd": "get_state"})
    hp, requests = start, []
    script = list(prefix) + ([first] if first is not None else [])
    for step in range(400):
        decision = state.get("decision")
        if decision in AFTER_FIGHT or state.get("type") == "error":
            break
        if decision == "combat_play":
            hp = state["player"]["hp"]
        if step < len(script):
            request = script[step]
            if draw_seed is not None and first is not None and step == len(prefix) and decision == "combat_play":
                # same future draws for every candidate, different across draw_seed: reshuffle what is left to draw
                engine.send({"cmd": "set_draw_order", "cards": shuffled_ids(state, random.Random(draw_seed))})
            if decision == "combat_play":      # keep the pile tracker in step with the scripted plays
                try:
                    agent._pl = agent._observe_piles(state)
                    agent._last_choice = request
                except Exception:
                    pass
        else:
            seen = len(agent.trace) if getattr(agent, "trace", None) is not None else 0
            request = agent.decide(state, rng)
            if getattr(agent, "trace", None) is not None and len(agent.trace) > seen:
                agent.trace[-1]["prefix"] = list(requests)
        requests.append(request)
        state = engine.send(request)
    if state.get("type") == "error" or state.get("decision") not in AFTER_FIGHT:
        return None
    died = state.get("decision") == "game_over" and not state.get("victory")
    return (start if died else start - hp) + (DEATH_EXTRA if died else 0.0), died, requests


def unit(job):
    save, seed, overrides, points, topk = job[:5]
    offset = job[5] if len(job) > 5 else 0
    out = []
    try:
        rng = random.Random(seed)
        agent = make_agent(overrides)
        agent.trace = []
        base = run(save, seed, agent, random.Random(seed), [])
        if base is None:
            return out
        cands = []
        for r in agent.trace:
            if "prefix" not in r:
                continue
            idx = [i for i, o in enumerate(r["options"]) if o["action"] in ("play_card", "end_turn") and r["scores"][i] is not None]
            idx.sort(key=lambda i: -r["scores"][i])
            if len(idx) >= 2:
                cands.append((r, idx[:topk]))
        rng.shuffle(cands)
        for r, idx in cands[:points]:
            labels, ses = [], []
            for i in idx:
                vals = []
                for j in range(DRAWS):
                    res = run(save, seed, make_agent(overrides), random.Random(seed), r["prefix"], r["options"][i],
                              draw_seed=seed * 10 + j + offset)
                    vals.append(None if res is None else res[0])
                labels.append(None if any(v is None for v in vals) else mean(vals))
                ses.append(0.0 if any(v is None for v in vals) or len(vals) < 2 else statistics.stdev(vals) / math.sqrt(len(vals)))
            if any(x is None for x in labels):
                continue
            m = mean(labels)
            out.append({"save": save, "seed": seed, "t": len(r["prefix"]), "s": r["s"],
                        "a": [combat_v8.compact_action(r["options"][i]) for i in idx],
                        "q": [round(r["scores"][i], 4) for i in idx],
                        "label": [round(x, 2) for x in labels], "se": [round(x, 2) for x in ses], "adv": [round(m - x, 2) for x in labels]})
    except (RuntimeError, OSError, KeyError, ValueError, TypeError):
        pass
    return out


def retest(n_units=150, workers=18):
    """Label test-retest: the same decisions labelled twice with different future draws; reports the correlation
    of the paired advantages (a good label is above 0.5)."""
    import collect_bc2
    import train_v6
    import numpy as np
    rows = [json.loads(l) for l in (GYM / "index.jsonl").read_text(encoding="utf-8").splitlines() if l]
    rows = [r for r in rows if not collect_bc2.held_out(r["save"]) and r["room"] != "Monster"][:]
    rng = random.Random(3)
    chosen = rng.sample(rows, min(n_units, len(rows)))
    champion = train_v6.DIRECTORY / "champion_net.json"
    with ProcessPoolExecutor(workers, initializer=init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex:
        a = list(ex.map(unit, [(f["save"], 900000 + i, {}, 3, 3, 0) for i, f in enumerate(chosen)]))
        b = list(ex.map(unit, [(f["save"], 900000 + i, {}, 3, 3, 500) for i, f in enumerate(chosen)]))
    xa, xb = [], []
    for ra, rb in zip(a, b):
        mb = {x["t"]: x for x in rb}
        for x in ra:
            y = mb.get(x["t"])
            if y and len(x["adv"]) == len(y["adv"]):
                # the first candidate is the planner's top choice; compare each alternative's gap to it
                xa += [v - x["adv"][0] for v in x["adv"][1:]]
                xb += [v - y["adv"][0] for v in y["adv"][1:]]
    print(json.dumps({"matched_pairs": len(xa), "corr": round(float(np.corrcoef(xa, xb)[0, 1]), 3) if len(xa) > 2 else None,
                      "sd_a": round(float(np.std(xa)), 2), "sd_b": round(float(np.std(xb)), 2)}))


def init(policy, net):
    os.environ["SPIRE_PILES"] = "1"
    os.environ.setdefault("SPIRE_COMBAT_LOG", "")
    import ab_test
    ab_test.init(policy, net)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--policy", default='{"reranker":1}')
    parser.add_argument("--minutes", type=float, default=60)
    parser.add_argument("--workers", type=int, default=18)
    parser.add_argument("--points", type=int, default=3)
    parser.add_argument("--topk", type=int, default=3)
    parser.add_argument("--out", default="")
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--retest", action="store_true")
    args = parser.parse_args()
    if args.retest:
        retest(workers=args.workers)
        return
    import collect_bc2
    import train_v6
    overrides = json.loads(args.policy)
    rows = [json.loads(l) for l in (GYM / "index.jsonl").read_text(encoding="utf-8").splitlines() if l]
    rows = [r for r in rows if not collect_bc2.held_out(r["save"])
            and (r["room"] != "Monster" or r["act"] >= 2 or any(w in "+".join(r["enemies"]) for w in WORST))]
    weights = [3.0 if any(w in "+".join(r["enemies"]) for w in WORST) else 1.0 for r in rows]
    rng = random.Random(args.seed)
    champion = train_v6.DIRECTORY / "champion_net.json"
    pathlib_out = __import__("pathlib").Path(args.out)
    pathlib_out.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + args.minutes * 60
    written = 0
    with ProcessPoolExecutor(args.workers, initializer=init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex, \
            pathlib_out.open("a", encoding="utf-8") as handle:
        pending = set()
        seed = args.seed * 100000
        while time.time() < deadline or pending:
            while time.time() < deadline and len(pending) < args.workers * 2:
                f = rng.choices(rows, weights)[0]
                seed += 1
                pending.add(ex.submit(unit, (f["save"], seed, overrides, args.points, args.topk)))
            done = [p for p in pending if p.done()]
            for p in done:
                pending.discard(p)
                for row in p.result():
                    handle.write(json.dumps(row, separators=(",", ":")) + "\n")
                    written += 1
                handle.flush()
            time.sleep(0.5)
    print(json.dumps({"labelled_decisions": written, "file": args.out}))


if __name__ == "__main__":
    main()
