"""v9 step 2a (docs/PLAN.md): how strong human players play Ironclad, from Spire Codex run exports.

Data (not in the repo): Spire Codex bulk exports, e.g. ~/spire-codex/runs-v0.114.0.jsonl.gz
(https://spire-codex.com/api/exports/runs/manifest). Players are identified by their platform id
in single-player runs. Strong players: A10 win rate >= 70% over >= 50 A10 runs. Their Ironclad
runs (any ascension) are profiled per act, next to all Ironclad runs at A0 for reference:
deck size, cards removed, upgrades, card-reward skip rate, elites, rest vs smith by HP,
shop spending, death chance per visit by room type.

    python simulator/codex_profile.py ~/spire-codex/runs-v0.114.0.jsonl.gz ~/spire-codex/runs-v0.113.1.jsonl.gz
"""
import gzip
import json
import sys
from collections import defaultdict


def runs(paths):
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if len(r.get("players") or []) != 1 or r.get("game_mode") != "standard" or r.get("is_custom_game"):
                    continue
                yield r


def player_id(r):
    return r.get("player_token") or r["players"][0].get("id")


def profile(run, acc):
    """Add one run's per-act statistics to `acc` (dict of lists / counters)."""
    deck = 10  # Ironclad starts with 5 Strike, 4 Defend, Bash
    history = run.get("map_point_history") or []
    for act_index, act in enumerate(history, 1):
        a = acc[act_index]
        a["runs"] += 1
        elites = 0
        for point in act:
            kind = point.get("map_point_type")
            stats = (point.get("player_stats") or [{}])[0]
            room_types = [room.get("room_type") for room in point.get("rooms") or []]
            for room in ("monster", "elite", "boss"):
                if room in room_types:
                    a[f"visits_{room}"] += 1
            if kind == "elite":
                elites += 1
            gained = len(stats.get("cards_gained") or [])
            removed = len(stats.get("cards_removed") or [])
            deck += gained - removed
            a["removed"] += removed
            a["upgrades"] += len(stats.get("upgraded_cards") or [])
            choices = stats.get("card_choices") or []
            if choices and kind in ("monster", "elite", "boss", "unknown"):
                a["card_rewards"] += 1
                a["skipped"] += not any(c.get("was_picked") for c in choices)
            if kind == "rest_site":
                hp_frac = (stats.get("current_hp", 0) - stats.get("hp_healed", 0)) / max(1, stats.get("max_hp", 80))
                band = "below 50%" if hp_frac < 0.5 else "50-80%" if hp_frac < 0.8 else "above 80%"
                picks = stats.get("rest_site_choices") or []
                a[f"rest {band}"] += 1
                a[f"heal {band}"] += "HEAL" in picks
            if kind == "shop":
                a["shops"] += 1
                a["shop_gold"] += stats.get("gold_spent", 0)
                a["shop_removals"] += removed
        a["elites"] += elites
        a["deck_end"] += deck
    killed = run.get("killed_by_encounter") or ""
    if not run.get("win") and killed and killed != "NONE.NONE" and history:
        act = len(history)
        last = [p for p in history[-1] if p.get("rooms")]
        room = (last[-1]["rooms"][0].get("room_type") if last else None) or "?"
        acc[act][f"deaths_{room}"] += 1


def summarize(acc):
    out = {}
    for act, a in sorted(acc.items()):
        n = max(1, a["runs"])
        row = {"runs": a["runs"], "deck_end": round(a["deck_end"] / n, 1), "removed": round(a["removed"] / n, 2),
               "upgrades": round(a["upgrades"] / n, 2), "elites": round(a["elites"] / n, 2),
               "skip_pct": round(100 * a["skipped"] / max(1, a["card_rewards"]), 1),
               "shops": round(a["shops"] / n, 2), "gold_per_shop": round(a["shop_gold"] / max(1, a["shops"])),
               "removal_per_shop": round(a["shop_removals"] / max(1, a["shops"]), 2)}
        for band in ("below 50%", "50-80%", "above 80%"):
            if a[f"rest {band}"]:
                row[f"heal_pct_hp_{band}"] = round(100 * a[f"heal {band}"] / a[f"rest {band}"], 1)
        for room in ("monster", "elite", "boss"):
            if a[f"visits_{room}"]:
                row[f"death_pct_{room}"] = round(100 * a[f"deaths_{room}"] / a[f"visits_{room}"], 2)
        out[f"act {act}"] = row
    return out


def main(paths):
    # Pass 1: A10 records per player.
    record = defaultdict(lambda: [0, 0])
    for r in runs(paths):
        if r.get("ascension") == 10 and not r.get("was_abandoned"):
            rec = record[player_id(r)]
            rec[0] += 1
            rec[1] += bool(r.get("win"))
    strong = {p for p, (n, w) in record.items() if n >= 50 and w / n >= 0.7}
    # Pass 2: profiles.
    groups = {"strong players, Ironclad, any ascension": lambda r: player_id(r) in strong,
              "all players, Ironclad, A0": lambda r: r.get("ascension") == 0}
    accs = {g: defaultdict(lambda: defaultdict(float)) for g in groups}
    wins = {g: [0, 0] for g in groups}
    for r in runs(paths):
        if r["players"][0].get("character") != "CHARACTER.IRONCLAD" or r.get("was_abandoned"):
            continue
        for g, test in groups.items():
            if test(r):
                profile(r, accs[g])
                wins[g][0] += 1
                wins[g][1] += bool(r.get("win"))
    report = {"sources": [str(p) for p in paths], "a10_players_50_runs": sum(n >= 50 for n, _ in record.values()),
              "strong_players": len(strong)}
    for g in groups:
        report[g] = {"runs": wins[g][0], "win_pct": round(100 * wins[g][1] / max(1, wins[g][0]), 1),
                     "by_act": summarize(accs[g])}
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
