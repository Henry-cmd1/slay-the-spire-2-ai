"""Build the small data files the web monitor reads (dashboard/index.html).

Called by publish_live.collect() on the training computer. It writes, inside the `live` branch:

    monitor/index.json            status, every checkpoint's results, self-play history, the
                                  latest generation's runs, the three best replays, machine health
    monitor/replays/<id>.json     the three best games, compacted for the replay viewer

The three best games ever recorded are kept in records-local/monitor/ so they survive the
trainer pruning old traces. Nothing identifying (host name, user names, local paths) is written.

    python simulator/monitor_data.py --local records-local --out /tmp/live   # manual run
"""
import argparse
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

TOP = 3
MODEL_DIR = "v6"  # folder of the self-play trainer (v6/v7 value network; the v8 loop still uses it)
FULL_POLICY = "ironclad-full-v6"


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def game_score(run):
    """Same as compare.game_score: floors climbed / 17 + 1 per act boss beaten + 3 for a win."""
    return (run.get("total_floor", 0) / 17 + 1.0 * run.get("acts_cleared", 0)
            + 3.0 * (run.get("status") == "victory"))


# ----- replays -------------------------------------------------------------------------------

_TEMPLATE = re.compile(r"\{([A-Za-z_]+)(?::([^{}]*(?:\{[^{}]*\}[^{}]*)*))?\}")


def plain_text(description, values):
    """Fill the game's {Damage:diff()} style templates with numbers and drop markup."""
    if not description:
        return ""
    lower = {str(k).lower(): v for k, v in (values or {}).items()}

    def fill(match):
        key, rule = match.group(1), match.group(2) or ""
        if rule.startswith("plural:"):
            forms = rule[len("plural:"):].split("|")
            count = lower.get(key.lower())
            form = forms[0] if count == 1 or len(forms) < 2 else forms[1]
            return form.replace("{}", str(count if count is not None else ""))
        if rule.startswith("show:"):  # {IfUpgraded:show:upgraded text|normal text}
            forms = rule[len("show:"):].split("|")
            return forms[0] if lower.get("ifupgraded") else (forms[1] if len(forms) > 1 else "")
        if "energyicons" in rule.lower():
            if key == "energyPrefix":
                return "energy"
            return f"{lower.get(key.lower(), '')} energy".strip()
        if key.lower() in lower:
            return str(lower[key.lower()])
        return ""

    text = description
    for _ in range(3):  # nested templates
        text = _TEMPLATE.sub(fill, text)
    text = re.sub(r"\[/?[a-z_]+[^\]]*\]", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def compact_card(card):
    out = {k: card[k] for k in ("index", "name", "cost", "type", "rarity", "upgraded", "can_play",
                                "target_type", "keywords", "enchantment", "affliction") if card.get(k) is not None and card.get(k) is not False}
    if card.get("card_cost") is not None:  # shop cards: energy cost is card_cost, gold price is cost
        out["cost"] = card["card_cost"]
        out["price"] = card.get("cost")
        out["on_sale"] = card.get("on_sale") or None
        out["stocked"] = card.get("is_stocked", True)
    out["text"] = plain_text(card.get("description"), {**(card.get("stats") or {}), **(card.get("vars") or {}),
                                                       "IfUpgraded": bool(card.get("upgraded"))})
    return {k: v for k, v in out.items() if v is not None}


def compact_item(item, shop=False):
    name = item.get("name") or item.get("title") or item.get("option_id") or ""
    if name.isupper():  # some options only have an id-like title, e.g. "DOWSING ROD"
        name = name.title()
    out = {"index": item.get("index"), "name": name,
           "text": plain_text(item.get("description"), item.get("vars"))}
    if shop:
        out["price"] = item.get("cost")
        out["stocked"] = item.get("is_stocked", True)
    if item.get("is_locked") or item.get("is_enabled") is False:
        out["locked"] = True
    return {k: v for k, v in out.items() if v not in (None, "")}


REST_NAMES = {"HEAL": "Rest (heal)", "SMITH": "Smith (upgrade a card)", "LIFT": "Lift", "DIG": "Dig",
              "RECALL": "Recall", "TOKE": "Toke", "COOK": "Cook"}


def compact_state(state, intern):
    """Keep what the viewer draws; share repeated lists (deck, relics, potions) by index."""
    context = state.get("context") or {}
    player = state.get("player") or {}
    out = {"d": state.get("decision") or state.get("type"),
           "act": context.get("act", state.get("act")), "floor": context.get("floor", state.get("floor")),
           "room": context.get("room_type"), "boss": (context.get("boss") or {}).get("name")}
    if player:
        out.update(hp=player.get("hp"), max_hp=player.get("max_hp"), block=player.get("block"), gold=player.get("gold"))
        if "deck" in player:
            out["deck"] = intern([compact_card(c) for c in player["deck"]])
        if "relics" in player:
            out["relics"] = intern([compact_item(r) for r in player["relics"]])
        if "potions" in player:
            out["potions"] = intern([compact_item(p) for p in player["potions"]])
    decision = out["d"]
    if decision == "combat_play":
        out.update(round=state.get("round"), energy=state.get("energy"), max_energy=state.get("max_energy"),
                   draw=state.get("draw_pile_count"), discard=state.get("discard_pile_count"),
                   exhaust=state.get("exhaust_pile_count"),
                   hand=[compact_card(c) for c in state.get("hand") or []],
                   powers=[{"name": p.get("name"), "amount": p.get("amount")} for p in state.get("player_powers") or []],
                   enemies=[{"index": e.get("index"), "name": e.get("name"), "hp": e.get("hp"), "max_hp": e.get("max_hp"),
                             "block": e.get("block"),
                             "intents": [{k: v for k, v in i.items() if v is not None} for i in e.get("intents") or []],
                             "powers": [{"name": p.get("name"), "amount": p.get("amount")} for p in e.get("powers") or []]}
                            for e in state.get("enemies") or []])
    elif decision in ("card_reward", "card_select"):
        out["cards"] = [compact_card(c) for c in state.get("cards") or []]
        for key in ("can_skip", "gold_earned", "min_select", "max_select", "prompt", "purpose"):
            if state.get(key) is not None:
                out[key] = state[key]
    elif decision == "shop":
        out["cards"] = [compact_card(c) for c in state.get("cards") or []]
        out["shop_relics"] = [compact_item(r, shop=True) for r in state.get("relics") or []]
        out["shop_potions"] = [compact_item(p, shop=True) for p in state.get("potions") or []]
        out["removal_price"] = state.get("card_removal_cost")
    elif decision == "map_select":
        out["choices"] = [{"col": c.get("col"), "row": c.get("row"), "type": c.get("type")} for c in state.get("choices") or []]
    elif decision in ("event_choice", "rest_site"):
        out["event"] = state.get("event_name")
        out["event_text"] = plain_text(state.get("description"), {})
        options = [compact_item(o) for o in state.get("options") or []]
        if decision == "rest_site":
            for option, raw in zip(options, state.get("options") or []):
                option["name"] = REST_NAMES.get(raw.get("option_id"), option.get("name"))
        out["options"] = options
    elif decision == "game_over":
        out["victory"] = bool(state.get("victory"))
    else:
        for key in ("cards", "options"):
            if state.get(key):
                out[key] = [compact_card(c) if key == "cards" else compact_item(c) for c in state[key]]
    return {k: v for k, v in out.items() if v not in (None, [], "")}


def compact_action(request):
    if not request:
        return None
    if request.get("cmd") == "start_run":
        return {"action": "start_run"}
    return {"action": request.get("action") or request.get("cmd"), **(request.get("args") or {})}


def build_replay(trace_path, summary):
    """Turn a trace.jsonl (runner requests and responses) into viewer steps.
    Each step is a decision the agent faced plus the action it then took."""
    collections, indexed = [], {}

    def intern(value):
        key = json.dumps(value, separators=(",", ":"), sort_keys=True)
        if key not in indexed:
            indexed[key] = len(collections)
            collections.append(value)
        return indexed[key]

    steps, maps = [], []
    pending = None
    with open(trace_path, encoding="utf-8") as trace:
        for line in trace:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if "map" in entry and isinstance(entry["map"], dict):
                # recorded by full_run.py once per act (newer traces): rows of {col, row, type, children}
                act = (pending or (steps[-1] if steps else {})).get("act")
                nodes = [[n.get("col"), n.get("row"), n.get("type"),
                          [[c.get("col"), c.get("row")] for c in n.get("children") or []]]
                         for row in entry["map"].get("rows") or [] for n in row]
                maps.append({"act": act, "nodes": nodes})
                continue
            if "request" in entry:
                if pending is not None:
                    pending["do"] = compact_action(entry["request"])
                    steps.append(pending)
                    pending = None
                continue
            response = entry.get("response")
            if not isinstance(response, dict):
                continue
            if response.get("type") == "decision":
                if pending is not None:  # a decision with no action recorded after it
                    steps.append(pending)
                pending = compact_state(response, intern)
            elif response.get("type") == "error" and steps:
                steps[-1]["error"] = str(response.get("message", ""))[:200]
    if pending is not None:
        steps.append(pending)
    return {"id": summary.get("id"), "seed": summary.get("seed"), "score": round(game_score(summary), 3),
            "status": summary.get("status"), "acts_cleared": summary.get("acts_cleared", 0),
            "total_floor": summary.get("total_floor", 0), "checkpoint": summary.get("checkpoint"),
            "generation": (summary.get("checkpoint") or 0) // 1000 if summary.get("checkpoint") is not None else None,
            "last_fight": summary.get("last_fight"), "fights": summary.get("fights"),
            "lists": collections, "steps": steps, "maps": maps}


# ----- run summaries -------------------------------------------------------------------------

def run_row(run):
    last = run.get("last_fight") or {}
    fights = run.get("fights") or []
    return {"id": run.get("id"), "seed": run.get("seed"), "score": round(game_score(run), 3),
            "status": run.get("status"), "acts_cleared": run.get("acts_cleared", 0),
            "total_floor": run.get("total_floor", 0), "checkpoint": run.get("checkpoint"),
            "died_act": last.get("act"), "died_floor": last.get("floor"), "died_room": last.get("room"),
            "died_to": ", ".join(last.get("enemies") or []) or None,
            "deck_size": len((run.get("best") or {}).get("deck") or []),
            "hp_lost": sum(max(0, (f.get("hp_start") or 0) - (f.get("hp_end") or 0)) for f in fights),
            "fights": len(fights), "error": (run.get("error") or "")[:120] or None,
            "minutes": round((run.get("duration_sec") or 0) / 60, 1)}


def update_hall_of_fame(local, runs):
    """Keep compact replays of the best TOP games ever seen in local/monitor/top."""
    folder = local / "monitor" / "top"
    folder.mkdir(parents=True, exist_ok=True)
    index_path = folder / "index.json"
    fame = read_json(index_path, [])
    known = {row["id"] for row in fame}
    for run in runs:
        trace = local / "training" / run["id"] / "trace.jsonl"
        if run["id"] in known or run.get("status") == "error" or not trace.exists():
            continue
        score = game_score(run)
        if len(fame) >= TOP and score <= min(row["score"] for row in fame):
            continue
        try:
            replay = build_replay(trace, run)
        except (OSError, ValueError):
            continue
        (folder / f"{run['id']}.json").write_text(json.dumps(replay, separators=(",", ":")), encoding="utf-8")
        fame.append({**run_row(run), "score": round(score, 3)})
        known.add(run["id"])
        fame.sort(key=lambda row: -row["score"])
        for dropped in fame[TOP:]:
            (folder / f"{dropped['id']}.json").unlink(missing_ok=True)
        fame = fame[:TOP]
    index_path.write_text(json.dumps(fame, indent=1), encoding="utf-8")
    return fame, folder


# ----- index -------------------------------------------------------------------------------

def checkpoint_rows(model_dir):
    champion = (read_json(model_dir / "champion.json", {}) or {}).get("result") or {}
    rows = []
    for path in sorted((model_dir / "checkpoints").glob("*.json")):
        row = read_json(path)
        if not row:
            continue
        fit = row.get("fit") or {}
        vs = row.get("vs_champion") or {}
        rows.append({k: row.get(k) for k in ("generation", "training_runs", "score", "mean_floor", "worst_floor",
                                             "p10_floor", "median_floor", "best_floor", "early_deaths", "act1_clears",
                                             "act2_clears", "victories", "errors", "evaluated_runs")}
                    | {"value_net": fit.get("kind") or ("small network" if fit else None),
                       "vs_champion": vs.get("mean_diff"), "t": vs.get("t"),
                       "champion": row.get("training_runs") == champion.get("training_runs"),
                       "seed_scores": row.get("seed_scores")})
    return rows, champion


def build_index(local, live_jobs=None, health=None):
    model_dir = local / MODEL_DIR
    rows, champion = checkpoint_rows(model_dir)
    # Only the newest checkpoints keep their per-seed scores (for the score-spread chart).
    for row in rows[:-5]:
        row.pop("seed_scores", None)
    if champion:
        champion = {k: v for k, v in champion.items() if k not in ("fit",)}
    model = read_json(model_dir / "model.json", {}) or {}
    self_play = [{"generation": h.get("generation"), "games": (h.get("self_play") or {}).get("evaluated_runs"),
                  "mean_floor": (h.get("self_play") or {}).get("mean_floor"),
                  "act1_clears": (h.get("self_play") or {}).get("act1_clears"),
                  "errors": sum(v for k, v in (h.get("statuses") or {}).items() if k.startswith("error:"))}
                 for h in model.get("history") or []]
    worker = read_json(local / "jobs" / "worker.json") or live_jobs or {}
    progress = read_json(model_dir / "progress.json", {}) or {}
    runs = []
    for path in (local / "training").glob("*/summary.json"):
        run = read_json(path)
        if run and run.get("policy") == FULL_POLICY and run.get("phase") == "evaluation":
            runs.append(run)
    latest = max((r.get("checkpoint") or -1 for r in runs), default=None)
    latest_runs = sorted((run_row(r) for r in runs if r.get("checkpoint") == latest), key=lambda r: -r["score"])
    sync = worker.get("sync") or {}
    known = {"state", "updated", "sync", "model", "step", "host", "platform"}
    extra = {k: v for k, v in worker.items()
             if k not in known and isinstance(v, (int, float, str, bool)) and len(str(v)) < 120}
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": {"state": worker.get("state"), "step": worker.get("step"), "loop": worker.get("model"),
                   "heartbeat": worker.get("updated"), "phase": progress.get("phase"),
                   "generation": progress.get("generation"), "games_done": progress.get("attempts"),
                   "batch_start": progress.get("batch_start"), "batch_target": progress.get("batch_target"),
                   "progress_updated": progress.get("updated"),
                   "sync_failing_since": sync.get("failing_since"), "extra": extra},
        "checkpoints": rows, "champion": champion, "self_play": self_play,
        "latest_runs": latest_runs, "health": health,
    }, runs


def write(local, out, live_jobs=None):
    """Write monitor/ into the live folder `out`. Never raises into the caller's loop on bad data."""
    local, out = Path(local), Path(out)
    target = out / "monitor"
    shutil.rmtree(target, ignore_errors=True)
    (target / "replays").mkdir(parents=True, exist_ok=True)
    health = read_json(local / "health.json")
    index, runs = build_index(local, live_jobs, health)
    fame, folder = update_hall_of_fame(local, runs)
    for row in fame:
        source = folder / f"{row['id']}.json"
        if source.exists():
            shutil.copy2(source, target / "replays" / source.name)
    index["best_replays"] = fame
    (target / "index.json").write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--local", type=Path, default=Path(__file__).resolve().parent.parent / "records-local")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.local, args.out))
