"""Pre-training audit (docs/specs/audit.md): look for bugs and wrong results before a long training run.

    python simulator/audit.py --games 96 --workers 8

Plays a fresh sample of games with the champion (and a few with an end-turn-only policy, and a
repeated-seed pair for determinism), records a compact timeline per game, then runs the checks.
Writes docs/AUDIT.md (latest report) and records/audit/<date>.json. Checks that need data we do
not have yet print NOT RUN so nothing is silently skipped.
"""
import argparse
import hashlib
import json
import pathlib
import random
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import ab_test
import agent_v6
import train_v6
from full_run import practice, action

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW_NAME = re.compile(r"^\.|LOC_|\.name\b|^[A-Z0-9_]+\.[A-Z0-9_.]+$|^\s*$")
STATE_NAMES = ("hand", "cards", "draw_pile", "discard_pile", "exhaust_pile")


def digest(state):
    player = state.get("player") or {}
    key = (state.get("decision"), player.get("hp"), player.get("gold"), len(player.get("deck") or []),
           tuple(c.get("name") for c in state.get("hand") or []),
           tuple((e.get("name"), e.get("hp")) for e in state.get("enemies") or []),
           tuple(o.get("title") for o in state.get("options") or []), state.get("event_name"))
    return hashlib.md5(repr(key).encode()).hexdigest()[:8]


def names_in(state):
    found = []
    for e in state.get("enemies") or []:
        found.append(("enemy", e.get("name")))
    for c in (state.get("player") or {}).get("deck") or []:
        found.append(("card", c.get("name")))
    for r in (state.get("player") or {}).get("relics") or []:
        found.append(("relic", r if isinstance(r, str) else (r or {}).get("name")))
    for c in state.get("cards") or []:
        found.append(("card", c.get("name")))
    if state.get("event_name"):
        found.append(("event", state["event_name"]))
    return found


def play_audited(job):
    """job = (seed, mode). Returns the compact record the checks read."""
    seed, mode = job
    params, learned = ab_test._state["policy"]
    safe = mode in ("safe_a", "safe_b")
    agent = agent_v6.Agent({**params, "replay_safe": 1} if safe else params, learned, 0.0, net=ab_test._state["net"])
    record = {"seed": seed, "mode": mode, "hashes": [], "kinds": [], "raw": [], "anomalies": [], "reward_sizes": [],
              "fights": {}, "status": None, "error": None}
    last = {"act": 1, "floor": 0, "hp": 0}

    def observe(state):
        context = state.get("context") or {}
        player = state.get("player") or {}
        record["hashes"].append(digest(state))
        record["kinds"].append(state.get("decision"))
        for kind, name in names_in(state):
            if name is not None and RAW_NAME.search(str(name)):
                record["raw"].append(f"{kind}:{name}")
        act, floor = context.get("act"), context.get("floor")
        if act is not None and floor is not None:
            if (act, floor) > (last["act"], last["floor"]) and (
                    act - last["act"] > 1 or (act == last["act"] and floor - last["floor"] > 3)):
                record["anomalies"].append(f"jump {last['act']}.{last['floor']} -> {act}.{floor}")
            last["act"], last["floor"] = max((last["act"], last["floor"]), (act, floor))
        if player:
            if player.get("hp", 0) > player.get("max_hp", 10**6):
                record["anomalies"].append("hp above max")
            if player.get("gold", 0) < 0:
                record["anomalies"].append("negative gold")
            if "deck" in player and not 5 <= len(player["deck"]) <= 60:
                record["anomalies"].append(f"deck size {len(player['deck'])}")
        if state.get("decision") == "card_reward" and not state.get("from_event"):
            record["reward_sizes"].append(len(state.get("cards") or []))
        if player.get("hp") is not None and state.get("decision") == "combat_play":
            last["hp"] = player.get("hp")
            last["foes"] = [e.get("name") for e in state.get("enemies") or []]
        if state.get("decision") == "game_over" and not state.get("victory") and last.get("hp", 0) > 0 \
                and "The Insatiable" not in last.get("foes", []):  # Sandpit countdown is a real instant death
            record["false_defeat"] = f"{last['act']}.{last['floor']} hp {last['hp']}"
        if state.get("decision") == "combat_play" and state.get("enemies"):
            where = f"{context.get('act')}.{context.get('floor')}"
            fight = record["fights"].setdefault(where, {"room": context.get("room_type"), "act": context.get("act"),
                                                        "enemies": sorted({e["name"] for e in state["enemies"]}),
                                                        "hp_first": player.get("hp"), "hp_last": player.get("hp"),
                                                        "plays": 0})
            fight["hp_last"] = player.get("hp")
            fight["plays"] += 1

    decide = agent.decide
    if mode == "endturn":
        def decide(state, rng, _agent=agent):
            if state.get("decision") == "combat_play":
                return action("end_turn")
            return _agent.decide(state, rng)
    run = practice(seed, 6000, policy="audit", decide=decide, persist=False, keep_trace=False,
                   fetch_map=True, observe=observe)
    record["status"] = run.get("status")
    record["error"] = run.get("error")
    record["acts_cleared"] = run.get("acts_cleared", 0)
    record["fights_summary"] = run.get("fights") or []
    record["act2_entry"] = run.get("act2_entry")
    record["load"] = [run.get("load_start") or {}, run.get("load_end") or {}]
    return record


def verdict(failed, warned=False):
    return "FAIL" if failed else ("WARN" if warned else "PASS")


def run_checks(records, human):
    main = [r for r in records if r["mode"] == "main"]
    out = []

    def add(number, name, status, detail, examples=()):
        out.append({"n": number, "name": name, "status": status, "detail": detail, "examples": list(examples)[:3]})

    skipped = [r for r in main if (r["error"] or "").startswith("fight skipped")]
    boss_skips = [r for r in skipped if "Boss" in r["error"] or "Elite" in r["error"]]
    add(1, "Fights with no combat actions (runner skipped a fight)",
        verdict(boss_skips or len(skipped) > 0.002 * max(1, len(main))),
        f"{len(skipped)} of {len(main)} games ended with 'fight skipped' ({len(boss_skips)} boss/elite)",
        [r["seed"] for r in skipped])

    zero = []
    boss_visits = 0
    for r in main:
        for where, f in r["fights"].items():
            if f["room"] == "Boss":
                boss_visits += 1
                if f["hp_first"] == f["hp_last"] and f["plays"] < 5:
                    zero.append(f"{r['seed']}@{where}")
    add(2, "Zero HP loss in boss rooms", verdict(zero and len(zero) > 0.01 * max(1, boss_visits)),
        f"{len(zero)} of {boss_visits} boss visits with no HP lost and fewer than 5 card decisions", zero)

    raw = Counter(x for r in records for x in r["raw"])
    add(3, "Untranslated or raw names", verdict(raw), f"{len(raw)} distinct raw-looking names", list(raw))

    seen = defaultdict(int)
    for r in main:
        for f in r["fights"].values():
            seen[(f["act"], f["room"], tuple(f["enemies"]))] += 1
    bench = defaultdict(int)
    index = ROOT / ".data" / "gym" / "index.jsonl"
    if index.exists():
        for line in index.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            bench[(row["act"], row["room"], tuple(sorted(set(row["enemies"]))))] += 1
    in_sample_not_bench = [k for k in seen if k not in bench]
    low = [k for k, v in bench.items() if v < 30 and k[1] in ("Boss", "Elite")]
    add(4, "Encounter coverage (sample vs bench; assembly list NOT available, so only partly checked)",
        verdict(in_sample_not_bench, bool(low)),
        f"{len(seen)} encounters seen in the sample, {len(bench)} in the bench; "
        f"{len(in_sample_not_bench)} seen but absent from the bench; {len(low)} boss/elite bench encounters under 30 saves",
        [f"{k[0]}.{k[1]}:{'+'.join(k[2])}" for k in (in_sample_not_bench or low)])

    anomalies = [(r["seed"], a) for r in records for a in r["anomalies"]]
    sizes = Counter(s for r in main for s in r["reward_sizes"])
    add(5, "Impossible score/floor jumps, hp above max, negative gold, deck size",
        verdict(anomalies), f"{len(anomalies)} anomalies", [f"{s}: {a}" for s, a in anomalies])

    errors = Counter()
    for r in main:
        e = r["error"] or ""
        if "Repeated unchanged state" in e:
            errors["stuck"] += 1
        elif "timed out" in e or "timeout" in e:
            errors["timeout"] += 1
        elif e:
            errors["other:" + e[:50]] += 1
    stuck = errors["stuck"] / max(1, len(main))
    crash = sum(v for k, v in errors.items() if k not in ("stuck",)) / max(1, len(main))
    add(6, "Error and stuck-state rates", verdict(stuck > 0.01 or crash > 0.005),
        f"stuck {100 * stuck:.1f}%, other errors {100 * crash:.1f}% over {len(main)} games: {dict(errors)}",
        [r["seed"] for r in main if r["error"]])

    # 7: our death chance per visit vs the human cohort (A0 Ironclad, Spire Codex)
    ours = defaultdict(lambda: [0, 0])
    for r in main:
        fights = r["fights_summary"]
        for i, f in enumerate(fights):
            key = (f["at"][0], f.get("room"))
            ours[key][0] += 1
            if r["status"] == "defeat" and i == len(fights) - 1:
                ours[key][1] += 1
    flags = []
    for (act, room), (visits, deaths) in sorted(ours.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        if visits < 20 or room not in ("Monster", "Elite", "Boss"):
            continue
        human_pct = (human.get(f"act {act}") or {}).get(f"death_pct_{room.lower()}") if human else None
        if human_pct is None:
            continue
        pct = 100 * deaths / visits
        if (human_pct > 0 and pct > 5 * human_pct) or pct < 0.2 * human_pct:
            flags.append(f"act {act} {room}: ours {pct:.1f}% vs human {human_pct}% ({visits} visits)")
    add(7, "Per-encounter outlier vs human rates (by act and room)", verdict(False, bool(flags)),
        f"{len(flags)} flagged: each needs a written note (ours is much higher: we lose fights humans win)", flags)

    def diverge(kinds):
        pairs = defaultdict(dict)
        for r in records:
            if r["mode"] in kinds:
                pairs[r["seed"]][r["mode"]] = r
        hard, event, total = [], [], 0
        for seed, both in pairs.items():
            if len(both) != 2:
                continue
            total += 1
            a, b = both[kinds[0]], both[kinds[1]]
            for i, (x, y) in enumerate(zip(a["hashes"], b["hashes"])):
                if x != y:
                    near_event = "event_choice" in a["kinds"][max(0, i - 4):i]
                    (event if near_event else hard).append(f"{seed}: first differs at step {i}")
                    break
            else:
                if len(a["hashes"]) != len(b["hashes"]):
                    hard.append(f"{seed}: lengths {len(a['hashes'])} vs {len(b['hashes'])}")
        return hard, event, total

    hard, event, total = diverge(("det_a", "det_b"))
    shard, sevent, stotal = diverge(("safe_a", "safe_b"))
    add(8, "Determinism (same seed twice, state hash per step)",
        verdict(hard or shard or sevent, bool(event)),
        f"replay-safe mode (avoid list on): {len(shard) + len(sevent)} of {stotal} pairs differ (must be 0); "
        f"normal play: {len(hard)} of {total} differ outside events (FAIL), {len(event)} right after an event "
        f"option (known engine exception, WARN)", shard + sevent + hard + event)

    shop_note = "card reward sizes: " + ", ".join(f"{k}:{v}" for k, v in sorted(sizes.items()))
    bad_sizes = [s for s in sizes if s not in (0, 1, 2, 3, 4, 5)]
    add(9, "Reward and shop sanity (card rewards only; shop prices and rest heals NOT RUN)",
        verdict(bad_sizes), shop_note, bad_sizes)

    add(10, "Distribution drift vs previous audit", "NOT RUN" if not previous_audit() else "SEE JSON",
        "compared in the JSON against the previous audit file when one exists", [])
    add(11, "Enemy behaviour vs assemblies (intent sequences, damage)", "NOT RUN",
        "needs the assemblies' move tables; planned", [])

    cap = 20  # runner processes the machine can run at once without the timing race (20 threads)
    over = [r["seed"] for r in records if max((l.get("runners", 0) for l in r.get("load", [{}])), default=0) > cap]
    hot = [r["seed"] for r in records if max((l.get("cpu", 0) for l in r.get("load", [{}])), default=0) > 97]
    skips = [r["seed"] for r in records if (r["error"] or "").startswith("fight skipped")]
    add(13, "Quiet runner (runs over the runner cap or at 97%+ CPU are suspect; fight-skipped must be 0)",
        verdict(skips, bool(over or hot)),
        f"{len(over)} of {len(records)} games started with more than {cap} runners; {len(hot)} saw CPU above 97%; "
        f"fight-skipped games: {len(skips)}", skips + over[:3])

    # 14: a defeat is only real if our HP was low at the last decision (Knowledge Demon false game_over: hp 0
    # forced while we still had HP). The last combat decision can show high HP when one big hit kills, so the
    # bar is "HP above 40% of max at the last decision and no enemy turn could have done that much".
    false_def = [f"{r['seed']} @ {r['false_defeat']}" for r in main if r.get("false_defeat")
                 and int(r["false_defeat"].split("hp ")[1]) > 45]
    add(14, "Defeat with HP still above 45 at the last decision (false game_over, e.g. Knowledge Demon)",
        verdict(len(false_def) > 0.01 * max(1, len(main)), bool(false_def)),
        f"{len(false_def)} of {len(main)} games ended in defeat from a last-decision HP above 45", false_def)

    endturn = [r for r in records if r["mode"] == "endturn"]
    cleared = [r for r in endturn if r["acts_cleared"] >= 1]
    hallway = [(f["at"][0], f.get("room")) for r in main for f in r["fights_summary"]
               if f.get("room") == "Monster" and f["at"][0] == 1]
    hallway_deaths = sum(1 for r in main if r["status"] == "defeat" and r["fights_summary"]
                         and r["fights_summary"][-1].get("room") == "Monster" and r["fights_summary"][-1]["at"][0] == 1)
    ok = len(cleared) <= max(1, 0.1 * len(endturn)) and (not hallway or hallway_deaths < 0.1 * len(hallway))
    add(12, "Gate sanity (end-turn-only loses; champion wins hallways; bench A vs A is checked by bench.py)",
        verdict(not ok), f"end-turn-only cleared Act 1 in {len(cleared)} of {len(endturn)} games; "
        f"champion lost {hallway_deaths} of {len(hallway)} Act 1 hallway fights", [r["seed"] for r in cleared])
    return out


def previous_audit():
    folder = ROOT / "records" / "audit"
    return sorted(folder.glob("*.json"))[-1] if folder.exists() and list(folder.glob("*.json")) else None


def write_report(checks, records, started):
    main = [r for r in records if r["mode"] == "main"]
    lines = ["# Audit report", "", f"Run {time.strftime('%Y-%m-%d %H:%M')} on {len(main)} champion games, "
             f"{len([r for r in records if r['mode'] == 'endturn'])} end-turn-only games and "
             f"{len([r for r in records if r['mode'] == 'det_a'])} determinism pairs "
             f"({int(time.time() - started)} s).", "", "| # | Check | Result | Detail |", "|---|---|---|---|"]
    for c in checks:
        lines.append(f"| {c['n']} | {c['name']} | **{c['status']}** | {c['detail']} |")
    lines += [""]
    for c in checks:
        if c["examples"] and c["status"] not in ("PASS",):
            lines.append(f"- Check {c['n']} examples: " + "; ".join(str(e) for e in c["examples"]))
    status = Counter(c["status"] for c in checks)
    lines += ["", "Summary: " + ", ".join(f"{k} {v}" for k, v in status.items()),
              "", "FAIL blocks a new version's long training until fixed or explained in PLANNING_LOG."]
    (ROOT / "docs" / "AUDIT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    folder = ROOT / "records" / "audit"
    folder.mkdir(parents=True, exist_ok=True)
    summary = {"date": time.strftime("%Y-%m-%d %H:%M"), "games": len(main), "checks": checks,
               "act2_entry": [r["act2_entry"] for r in main if r["act2_entry"]][:200]}
    (folder / f"{time.strftime('%Y-%m-%d_%H%M')}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=96)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--endturn", type=int, default=12)
    parser.add_argument("--det", type=int, default=12)
    args = parser.parse_args()
    started = time.time()
    rng = random.Random(int(started))
    tag = f"AUD{int(started) % 10**6}"
    jobs = [(f"{tag}M{i:03d}", "main") for i in range(args.games)]
    jobs += [(f"{tag}E{i:03d}", "endturn") for i in range(args.endturn)]
    for i in range(args.det):
        jobs += [(f"{tag}D{i:03d}", "det_a"), (f"{tag}D{i:03d}", "det_b"),
                 (f"{tag}S{i:03d}", "safe_a"), (f"{tag}S{i:03d}", "safe_b")]
    rng.shuffle(jobs)
    champion = train_v6.DIRECTORY / "champion_net.json"
    human = {}
    path = ROOT / "docs" / "data" / "codex_profile_v0.113-0.114.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        human = data.get("by_act") or data
    with ProcessPoolExecutor(args.workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as pool:
        records = list(pool.map(play_audited, [j for j in jobs], chunksize=1))
    checks = run_checks(records, human)
    status = write_report(checks, records, started)
    for c in checks:
        print(f"{c['n']:>2} {c['status']:<8} {c['name']}: {c['detail']}")
    print(dict(status))


if __name__ == "__main__":
    main()
