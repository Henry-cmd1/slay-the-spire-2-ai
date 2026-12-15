"""Records the champion's deck, relics, potions and HP at Act 2 boss entry as fight specs (same schema as
docs/data/human_deck_fightspecs.jsonl), for the transplant test OUR arm.

    python simulator/transplant_record.py --prefix MEV --seeds 512 --workers 4 --out docs/data/our_fightspecs.jsonl
"""
import argparse
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor

import ab_test
import agent_v6
import train_v6
from full_run import practice


class Done(Exception):
    pass


def relic_id(name):
    return re.sub(r"[^A-Z0-9]+", "_", name.upper().replace("'", "").replace("’", "")).strip("_")


def one(seed):
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent({**params, "avoid_elites": 1}, learned, 0.0, net=ab_test._state["net"])
    got = []

    def observe(state):
        ctx = state.get("context") or {}
        if state.get("decision") == "combat_play" and ctx.get("act") == 2 and ctx.get("room_type") == "Boss":
            p = state["player"]
            got.append({"seed": "OUR" + seed, "ascension": 0, "character": "Ironclad",
                        "deck": [c["id"].split(".", 1)[-1] for c in p["deck"]],
                        "deck_upgraded": [int(bool(c.get("upgraded"))) for c in p["deck"]],
                        "relics": [relic_id(r["name"]) for r in p["relics"]],
                        "potions": [relic_id(x["name"]) for x in (p.get("potions") or [])], "hp": p["hp"], "max_hp": p["max_hp"], "gold": p.get("gold", 0),
                        "encounter": ctx["boss"]["id"], "act": 2, "source": "champion avoid_elites=1, " + seed})
            raise Done()

    try:
        practice(seed, 6000, policy="ab-test", decide=agent.decide, persist=False, keep_trace=False, fetch_map=True, observe=observe)
    except Done:
        pass
    except Exception:
        pass
    return got[0] if got else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="MEV")
    ap.add_argument("--seeds", type=int, default=512)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    champion = train_v6.DIRECTORY / "champion_net.json"
    seeds = [f"{a.prefix}{i:04d}" for i in range(a.seeds)]
    n = 0
    with ProcessPoolExecutor(a.workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion))) as ex, open(a.out, "w", encoding="utf-8") as fh:
        for spec in ex.map(one, seeds, chunksize=1):
            if spec:
                fh.write(json.dumps(spec) + "\n")
                fh.flush()
                n += 1
    print(json.dumps({"games": len(seeds), "boss_entries": n}))


if __name__ == "__main__":
    main()
