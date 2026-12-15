"""Gym save -> fight spec (for rollout_search on elites/bosses at the entry states our own runs produced).
    python simulator/gym_specs.py --out .data/elite/gym_elite_specs.jsonl --per 40"""
import argparse, json, pathlib, collections
ROOT = pathlib.Path(__file__).resolve().parent.parent

def spec_of(entry):
    s = json.loads((ROOT / ".data/gym/saves" / entry["save"]).read_text(encoding="utf-8"))
    p = s["players"][0]
    mp = s["map_point_history"][-1] if s["map_point_history"] else None
    flat = [x for a in s["map_point_history"] for x in (a if isinstance(a, list) else [a])]
    room = flat[-1]["rooms"][0] if flat else {}
    enc = (room.get("model_id") or "").replace("ENCOUNTER.", "")
    if not enc:
        return None
    strip = lambda i: i.split(".", 1)[-1]
    return {"seed": entry["save"][:-5], "ascension": 0, "character": "Ironclad", "deck": [strip(c["id"]) for c in p["deck"]],
            "deck_upgraded": [int(c.get("current_upgrade_level", 0) or 0) for c in p["deck"]],
            "relics": [strip(r["id"]) for r in (p.get("relics") or [])], "potions": [strip(x["id"]) for x in (p.get("potions") or [])],
            "hp": p["current_hp"], "max_hp": p["max_hp"], "gold": p["gold"], "encounter": enc, "act": entry["act"],
            "source": entry["save"], "room": entry["room"], "enemies": entry["enemies"]}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--per", type=int, default=40); a = ap.parse_args()
    idx = [json.loads(l) for l in open(ROOT / ".data/gym/index.jsonl")]
    held = set()
    got = collections.Counter(); out = []
    for e in idx:
        if e["room"] not in ("Elite", "Boss"): continue
        sp = spec_of(e)
        if sp is None or got[sp["encounter"]] >= a.per: continue
        got[sp["encounter"]] += 1; out.append(sp)
    pathlib.Path(a.out).write_text("\n".join(json.dumps(x) for x in out) + "\n")
    print(dict(got))
