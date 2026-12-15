"""Per-turn trace of Act 1 Kin boss fights from gym saves (champion agent). python simulator/kin_log.py --n 40 --out .data/boss_logs/kin.json"""
import argparse, json, random, pathlib
from concurrent.futures import ProcessPoolExecutor
import ab_test, train_v6
from gym import shuffled_ids
from fight_search import AFTER_FIGHT, replay_to
from engine import Engine
from gym import SAVES
import pair_labels


def one(job):
    save, seed = job
    agent = pair_labels.make_agent({"avoid_elites": 1.0})
    eng = Engine(); log = []
    try:
        st = replay_to(eng, str(SAVES / save), [])
        if st.get("decision") != "combat_play": return None
        eng.send({"cmd": "set_draw_order", "cards": shuffled_ids(st, random.Random(seed))})
        st = eng.send({"cmd": "get_state"}); rng = random.Random(seed)
        for _ in range(400):
            d = st.get("decision")
            if d in AFTER_FIGHT or st.get("type") == "error": break
            if d == "combat_play":
                p = st["player"]
                log.append({"round": st.get("round"), "hp": p["hp"], "block": p.get("block"), "energy": p.get("energy"),
                            "powers": [(x.get("id"), x.get("amount")) for x in p.get("powers") or []],
                            "hand": [c["id"].split(".")[-1] + ("+" if c.get("upgraded") else "") for c in p.get("hand") or []],
                            "enemies": [{"id": e.get("id"), "hp": e.get("hp"), "block": e.get("block"), "intent": e.get("intent") or e.get("intents"),
                                         "powers": [(x.get("id"), x.get("amount")) for x in e.get("powers") or []]} for e in st.get("enemies") or []]})
            req = agent.decide(st, rng)
            if d == "combat_play": log[-1]["act"] = req.get("action"), (req.get("args") or {})
            st = eng.send(req)
        died = st.get("decision") == "game_over" and not st.get("victory")
        return {"save": save, "seed": seed, "died": died, "log": log}
    finally:
        eng.close()

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=40); ap.add_argument("--shuffles", type=int, default=2)
    ap.add_argument("--out", required=True); ap.add_argument("--workers", type=int, default=6); a = ap.parse_args()
    idx = [json.loads(l) for l in open(pathlib.Path(__file__).resolve().parent.parent / ".data/gym/index.jsonl")]
    saves = [r["save"] for r in idx if r["act"] == 1 and r["room"] == "Boss" and sorted(r["enemies"]) == ["Kin Priest"]][:a.n]
    jobs = [(s, 1000 + k) for s in saves for k in range(a.shuffles)]
    with ProcessPoolExecutor(a.workers, initializer=ab_test.init, initargs=(train_v6.base_policy(), str(train_v6.DIRECTORY / "champion_net.json"))) as ex:
        res = [r for r in ex.map(one, jobs) if r]
    pathlib.Path(a.out).write_text(json.dumps(res)); print(len(res), sum(r["died"] for r in res))
