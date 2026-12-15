"""Per-seed deck search (the maintainer's idea): replay one seed many times with different card picks.

For a seed, the champion plays the game. At each of the first `--rewards` card rewards, every
option (each card and skip) is tried by replaying the seed from the start with the same
earlier choices, then playing the rest of the game with the champion. The game is
deterministic for a given seed and action sequence, so the branches differ only by that pick.
The main game then takes the best option (greedy, reward by reward), so each searched seed ends
with an improved deck path.

Outputs (in .data/v6/):
- seedsearch_<tag>.jsonl: every branch as a training run ({"seed", "score", "snaps"}), so the
  value network sees same-seed comparisons of card choices;
- ../seedsearch/<tag>_summary.jsonl: per seed, the champion's score, the searched path's score
  and each reward's option scores.

    python simulator/seed_search.py --seeds 200 --rewards 8 --workers 24
"""
import argparse
import json
import pathlib
import random
from concurrent.futures import ProcessPoolExecutor

import ab_test
import agent_v6
from compare import game_score
from full_run import practice
import train_v6

DATA = pathlib.Path(__file__).resolve().parent.parent / ".data" / "v6"


def make_agent():
    params, learned = ab_test._state["policy"]
    return agent_v6.Agent({**params, "replay_safe": 1}, learned, 0.0, net=ab_test._state["net"], record=True)


def run_with(seed, forced):
    """Play `seed`; `forced` maps the n-th card reward (0-based) to the request to send there."""
    agent = make_agent()
    count = {"reward": -1}

    def decide(state, rng):
        request = agent.decide(state, rng)
        if state.get("decision") == "card_reward" and not state.get("from_event"):
            count["reward"] += 1
            if count["reward"] in forced:
                request = forced[count["reward"]]
        return request

    run = practice(seed, 6000, policy="seed-search", decide=decide, persist=False, keep_trace=False, fetch_map=True)
    return run, agent.snapshots


def options_at(seed, forced, index):
    """The card reward state at reward number `index` on the path given by `forced`."""
    agent = make_agent()
    seen = {"reward": -1, "state": None, "default": None}

    class Found(Exception):
        pass

    def decide(state, rng):
        request = agent.decide(state, rng)
        if state.get("decision") == "card_reward" and not state.get("from_event"):
            seen["reward"] += 1
            if seen["reward"] == index:
                seen["state"], seen["default"] = state, request
                raise Found()
            if seen["reward"] in forced:
                request = forced[seen["reward"]]
        return request

    try:
        practice(seed, 6000, policy="seed-search", decide=decide, persist=False, keep_trace=False, fetch_map=True)
    except Found:
        pass
    return seen["state"], seen["default"]


def search_seed(seed, rewards, only_act2_deaths):
    base_run, base_snaps = run_with(seed, {})
    base = game_score(base_run)
    out = {"seed": seed, "base_score": round(base, 4), "base_acts": base_run.get("acts_cleared", 0),
           "rewards": [], "branches": []}
    if base_run.get("status") not in ("defeat", "victory"):
        out["skipped"] = base_run.get("status")
        return out
    if only_act2_deaths and base_run.get("acts_cleared", 0) != 1:
        out["skipped"] = "not an act 2 death"
        return out
    forced, best_score = {}, base
    out["branches"].append({"seed": seed, "score": round(base, 4), "snaps": base_snaps})
    for index in range(rewards):
        # Try every option at this reward (the run so far follows the best options found).
        state, default = options_at(seed, forced, index)
        if state is None:
            break
        options = [{"cmd": "action", "action": "select_card_reward", "args": {"card_index": c["index"]}}
                   for c in state.get("cards") or []]
        if state.get("can_skip", True):
            options.append({"cmd": "action", "action": "skip_card_reward", "args": {}})
        tried = []
        for option in options:
            if option == default:
                tried.append((best_score, option))  # the current path already takes it
                continue
            run, snaps = run_with(seed, {**forced, index: option})
            if run.get("status") not in ("defeat", "victory"):
                continue
            score = game_score(run)
            tried.append((score, option))
            out["branches"].append({"seed": seed, "score": round(score, 4), "snaps": snaps})
        if not tried:
            break
        names = {c["index"]: c["name"] for c in state.get("cards") or []}
        label = lambda o: names.get(o["args"].get("card_index"), "SKIP") if o["action"] != "skip_card_reward" else "SKIP"
        score, option = max(tried, key=lambda t: (t[0], t[1] == default))
        out["rewards"].append({"index": index, "act": state["context"].get("act"), "floor": state["context"].get("floor"),
                               "default": label(default), "chosen": label(option),
                               "scores": {label(o): round(s, 3) for s, o in tried}})
        forced[index] = option
        best_score = score
    out["searched_score"] = round(best_score, 4)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=200)
    parser.add_argument("--rewards", type=int, default=8)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--all", action="store_true", help="search every seed, not only Act 2 deaths")
    parser.add_argument("--tag", default="r0")
    args = parser.parse_args()
    champion = train_v6.DIRECTORY / "champion_net.json"
    seeds = [f"SS{args.tag}{i:05d}" for i in range(args.seeds)]
    DATA.mkdir(parents=True, exist_ok=True)
    runs_path = DATA / f"seedsearch_{args.tag}.jsonl"
    summary_path = DATA.parent / "seedsearch" / f"{args.tag}_summary.jsonl"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(args.workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex, \
            runs_path.open("a", encoding="utf-8") as runs, summary_path.open("a", encoding="utf-8") as summary:
        jobs = [ex.submit(search_seed, s, args.rewards, not args.all) for s in seeds]
        for job in jobs:
            out = job.result()
            for branch in out.pop("branches"):
                runs.write(json.dumps(branch) + "\n")
            runs.flush()
            summary.write(json.dumps(out) + "\n")
            summary.flush()
            if "searched_score" in out:
                print(json.dumps({k: out[k] for k in ("seed", "base_score", "searched_score")}), flush=True)


if __name__ == "__main__":
    main()
