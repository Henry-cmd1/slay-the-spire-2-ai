"""Play one seed with the v5 champion and print every fight turn by turn (for debugging).

    python3 simulator/inspect_run.py FULLEVAL0005 --act 2
"""
import argparse
import json
import random

import agent_v5
from full_run import practice
from paths import RECORDS


def describe(state):
    enemies = "; ".join(
        f'{e["name"]} {e["hp"]}hp b{e["block"]} '
        f'{[(i["type"], i.get("total_damage", i.get("damage"))) for i in e.get("intents") or []]} '
        f'{[(w["name"], w.get("amount")) for w in e.get("powers") or []]}' for e in state["enemies"])
    player = state["player"]
    powers = [(x["name"], x.get("amount")) for x in state.get("player_powers") or []]
    hand = [c["name"] + ("" if c["can_play"] else "(x)") for c in state["hand"]]
    return (f'R{state["round"]} E{state["energy"]} hp{player["hp"]} b{player["block"]} | {enemies} | '
            f'powers {powers} | hand {hand}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("seed")
    parser.add_argument("--act", type=int, help="Only print fights in this act.")
    args = parser.parse_args()
    champion = json.loads((RECORDS / "v5/champion.json").read_text())
    agent = agent_v5.Agent(champion["params"], champion.get("learned"), 0.0)
    log = []

    def decide(state, rng):
        request = agent.decide(state, rng)
        log.append((state, request))
        return request

    run = practice(args.seed, 6000, policy="inspect", decide=decide, persist=False, fetch_map=True)
    for state, request in log:
        context = state.get("context") or {}
        if args.act and context.get("act") != args.act:
            continue
        if state["decision"] == "combat_play":
            print(describe(state))
            print("    ->", request["action"], request.get("args"))
        elif state["decision"] in ("card_reward", "shop", "rest_site", "map_select", "event_choice"):
            print(f'[{context.get("act")}-{context.get("floor")} {state["decision"]}] -> {request["action"]} {request.get("args")}')
    print(json.dumps({k: run.get(k) for k in ("status", "acts_cleared", "total_floor", "last_fight")}))


if __name__ == "__main__":
    main()
