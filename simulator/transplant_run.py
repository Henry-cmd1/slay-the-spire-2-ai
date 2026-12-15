"""Human-deck transplant test (docs/specs/transplant_test.md): the planner (champion policy) plays Act 2 boss fights
built from specs (deck, relics, HP) on the fast runner.

    python simulator/transplant_run.py --arm hum --upgrades 0 --specs docs/data/human_deck_fightspecs.jsonl \
        --template .data/gym/saves/GY516690492_2_16.json --shuffles 20 --workers 4 --out .data/transplant/hum_noupg.json
Arms: hum (specs file), our (specs file from transplant_record.py), starter (starter deck, full HP, the bosses of --specs).
Needs sts2-fastsim next to the repo (built with runner/setup_fast.py)."""
import argparse
import json
import pathlib
import random
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor

FAST = pathlib.Path.home() / "sts2-fastsim"
sys.path[:0] = [str(FAST / "tools"), str(FAST), str(pathlib.Path(__file__).resolve().parent)]

END = {"card_reward", "map_select", "game_over", "rewards", "event_choice", "rest_site", "shop", "treasure"}
STARTER = ["STRIKE_IRONCLAD"] * 5 + ["DEFEND_IRONCLAD"] * 4 + ["BASH"]
_w = {}


def init(template, params_json):
    import verify
    import ab_test
    import train_v6
    import agent_v6
    _w["runner"] = verify.Runner(verify.fast_dir(), env={"STS2_QUIET": "1"})
    _w["verify"] = verify
    champion = train_v6.DIRECTORY / "champion_net.json"
    ab_test.init(train_v6.base_policy(), str(champion))
    params, learned = ab_test._state["policy"]
    _w["agent"] = agent_v6.Agent({**params, "avoid_elites": 1, **(params_json or {})}, learned, 0.0, net=ab_test._state["net"])
    _w["template"] = pathlib.Path(template).read_text(encoding="utf-8")


def _ids(folder):
    root = pathlib.Path(__file__).resolve().parent.parent / ".data" / "decomp" / folder
    import re
    return {re.sub(r"(?<!^)(?=[A-Z])", "_", f.stem).upper() for f in root.glob("*.cs")}


def normalise(spec):
    """Names -> ModelDb ids: fall back to dropping a leading THE_; unmappable relics/potions are dropped and listed."""
    if "relic_ids" not in _w:
        _w["relic_ids"] = _ids("MegaCrit.Sts2.Core.Models.Relics")
        _w["potion_ids"] = _ids("MegaCrit.Sts2.Core.Models.Potions")
    spec = dict(spec)
    unmapped = []
    for key, ids in (("relics", _w["relic_ids"]), ("potions", _w["potion_ids"])):
        out = []
        for r in spec.get(key) or []:
            if r in ids:
                out.append(r)
            elif r.replace("THE_", "", 1) in ids:
                out.append(r.replace("THE_", "", 1))
            elif r + "_POTION" in ids:
                out.append(r + "_POTION")
            elif r.replace("_POTION", "") in ids:
                out.append(r.replace("_POTION", ""))
            else:
                toks = r.split("_")
                hit = next(("_".join(toks[:k]) for k in range(len(toks) - 1, 0, -1) if "_".join(toks[:k]) in ids), None) if key == "potions" else None
                if hit:
                    out.append(hit)
                else:
                    unmapped.append(r)
        spec[key] = out
    spec["unmapped"] = unmapped
    return spec


def play(job):
    from archive.fightspec import build_requests
    spec, shuffle, upgrades = job
    spec = normalise(spec)
    if not upgrades:
        spec.pop("deck_upgraded", None)
    runner = _w["runner"]
    state = runner.send({"cmd": "batch", "requests": build_requests(spec, _w["template"])})
    row = {"seed": spec["seed"], "encounter": spec["encounter"], "shuffle": shuffle}
    if state.get("decision") not in ("combat_play", "card_select"):
        row.update(built=False, message=state.get("message"), decision=state.get("decision"))
        return row
    rng = random.Random(f"{spec['seed']}-{shuffle}")
    hp0 = (state.get("player") or {}).get("hp")
    max_hp = (state.get("player") or {}).get("max_hp")
    if state.get("decision") == "combat_play":
        ids = _w["verify"].deck_ids(state)
        random.Random(shuffle).shuffle(ids)
        runner.send({"cmd": "set_draw_order", "cards": ids})
        state = runner.send({"cmd": "get_state"})
    agent = _w["agent"]
    steps = 0
    while steps < 700 and state.get("decision") not in END and state.get("type") != "error":
        state = runner.send(agent.decide(state, rng))
        steps += 1
    hp1 = (state.get("player") or {}).get("hp")
    died = state.get("decision") == "game_over"
    row.update(built=True, end=state.get("decision"), steps=steps, hp_start=hp0, max_hp=max_hp, hp_end=hp1, died=died,
               error=state.get("message") if state.get("type") == "error" else None,
               valid=state.get("type") != "error" and steps < 700)
    return row


def boot_ci(per_spec, n=2000, seed=0):
    rng = random.Random(seed)
    vals = [statistics.fmean(v) for v in per_spec.values()]
    if not vals:
        return None
    boots = sorted(statistics.fmean(rng.choices(vals, k=len(vals))) for _ in range(n))
    return [round(boots[int(0.025 * n)], 3), round(boots[int(0.975 * n)], 3)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=["hum", "our", "starter"], required=True)
    ap.add_argument("--specs", required=True)
    ap.add_argument("--template", required=True)
    ap.add_argument("--upgrades", type=int, default=0)
    ap.add_argument("--shuffles", type=int, default=20)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    specs = [json.loads(l) for l in pathlib.Path(a.specs).read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.arm == "starter":
        bosses = sorted({s["encounter"] for s in specs})
        specs = [{"seed": f"TXSTART{i}", "ascension": 0, "character": "Ironclad", "deck": STARTER, "relics": ["BURNING_BLOOD"],
                  "potions": [], "hp": 80, "max_hp": 80, "encounter": b} for i, b in enumerate(bosses)]
    if a.limit:
        specs = specs[:a.limit]
    jobs = [(s, k, a.upgrades) for s in specs for k in range(a.shuffles)]
    with ProcessPoolExecutor(a.workers, initializer=init, initargs=(a.template, None)) as pool:
        rows = list(pool.map(play, jobs, chunksize=2))
    built = [r for r in rows if r.get("built") and r.get("valid")]
    per_spec_win, per_spec_lost, by_boss = {}, {}, {}
    for r in built:
        win = 0.0 if r["died"] else 1.0
        per_spec_win.setdefault(r["seed"], []).append(win)
        if not r["died"] and r.get("hp_start") is not None and r.get("hp_end") is not None:
            per_spec_lost.setdefault(r["seed"], []).append(max(0, r["hp_start"] - r["hp_end"]))
        b = by_boss.setdefault(r["encounter"], {"n": 0, "wins": 0})
        b["n"] += 1
        b["wins"] += int(not r["died"])
    for b in by_boss.values():
        b["win_rate"] = round(b["wins"] / b["n"], 3)
    lost = [x for v in per_spec_lost.values() for x in v]
    result = {"arm": a.arm, "upgrades": bool(a.upgrades), "specs": len(specs), "shuffles": a.shuffles, "fights": len(rows),
              "built_valid": len(built), "build_failures": sum(not r.get("built") for r in rows),
              "win_rate": round(statistics.fmean([statistics.fmean(v) for v in per_spec_win.values()]), 3) if per_spec_win else None,
              "win_rate_ci95_over_specs": boot_ci(per_spec_win), "mean_hp_lost_in_wins": round(statistics.fmean(lost), 1) if lost else None,
              "by_boss": by_boss, "ascension_note": "engine runs A0 (spec ascension ignored); enchantments never applied",
              "template": a.template}
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"result": result, "rows": rows}), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
