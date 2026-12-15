"""Practice seeded runs with a heuristic policy and publish dashboard records."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import queue
import random
import shutil
import subprocess
import threading
import time
from uuid import uuid4

from first_fight import read_output
from paths import NO_WINDOW, RECORDS as RECORDS_ROOT, move_folder, replace_retry, unthrottle
from setup_headless import DOTNET, GAME_SHA256, OUTPUT, ROOT, STEAM_BUILD

def load_stamp():
    """CPU use and number of game runners right now, recorded with each game (quiet-runner rule)."""
    try:
        import psutil
        runners = sum(1 for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower().startswith("dotnet"))
        return {"cpu": psutil.cpu_percent(interval=0.2), "runners": runners}
    except Exception:  # never let monitoring stop a game
        return {}


# Marks every log with the runner patches it was played on, so logs from a buggy runner are
# excluded at the source (docs/specs/bench_coverage.md). Changes whenever setup_headless.py does.
_stamp_file = ROOT / ".headless" / "setup.sha256"
RUNNER_STAMP = _stamp_file.read_text(encoding="utf-8").strip()[:12] if _stamp_file.exists() else "unknown"


def _dll_sha8():
    """First 8 hex of the sts2.dll the runner was built against (the build the data was played on)."""
    import hashlib
    try:
        return hashlib.sha256((ROOT / ".headless" / "lib" / "sts2.dll").read_bytes()).hexdigest()[:8]
    except OSError:
        return "nodll"


RUNNER_STAMP = f"{RUNNER_STAMP}-{_dll_sha8()}"

POLICY = "ironclad-heuristic-v1"
RECORDS = RECORDS_ROOT / "training"
# One trainer at a time: every trainer and the dashboard share this lock.
TRAINER_LOCK = RECORDS_ROOT / "trainer.lock"


def action(name, **args):
    return {"cmd": "action", "action": name, "args": args}


def damage(card, target):
    preview = next((item for item in card.get("damage_by_target", [])
                    if item["target_index"] == target["index"]), {})
    return preview.get("total_damage", preview.get("damage", (card.get("stats") or {}).get("damage", 0)))


def combat_action(state):
    enemies = state["enemies"]
    cards = [card for card in state["hand"] if card["can_play"]]
    attacks = [card for card in cards if card["type"] == "Attack"]
    targets = [(card, enemy) for card in attacks for enemy in enemies]
    lethal = [(card, enemy) for card, enemy in targets
              if damage(card, enemy) >= enemy["hp"] + enemy["block"]]
    if lethal:
        card, enemy = min(lethal, key=lambda pair: (pair[0]["cost"], -pair[1].get("intends_attack", False)))
        return action("play_card", card_index=card["index"], target_index=enemy["index"])

    incoming = sum(intent.get("total_damage", intent.get("damage", 0))
                   for enemy in enemies for intent in enemy.get("intents") or [])
    needed = max(0, incoming - state["player"]["block"])
    blocks = [card for card in cards if (card.get("stats") or {}).get("block", 0) > 0]
    if needed and blocks:
        card = max(blocks, key=lambda item: (min(needed, item["stats"]["block"]) / max(1, item["cost"]),
                                            -item["cost"]))
        args = {"card_index": card["index"]}
        if card.get("target_type") == "AnyEnemy":
            args["target_index"] = max(enemies, key=lambda e: sum(i.get("total_damage", i.get("damage", 0))
                                                                  for i in e.get("intents") or []))["index"]
        return action("play_card", **args)
    if targets:
        card, enemy = max(targets, key=lambda pair: (
            damage(*pair) / max(1, pair[0]["cost"]), -pair[1]["hp"]))
        return action("play_card", card_index=card["index"], target_index=enemy["index"])
    return action("end_turn")


def choose(state, rng):
    decision = state["decision"]
    player = state.get("player") or {}
    if decision == "combat_play":
        return combat_action(state)
    if decision == "map_select" and state.get("choices"):
        priority = {"RestSite": 4, "Treasure": 3, "Unknown": 2, "Shop": 1, "Elite": -1}
        node = max(state["choices"], key=lambda row: (priority.get(row["type"], 0), rng.random()))
        return action("select_map_node", col=node["col"], row=node["row"])
    if decision in {"event_choice", "rest_site"}:
        options = [option for option in state["options"]
                   if not option.get("is_locked") and option.get("is_enabled", True)]
        preferred = "HEAL" if player["hp"] < 0.75 * player["max_hp"] else "SMITH"
        if options:
            choice = next((option for option in options if option.get("option_id", "").upper() == preferred
                           or option.get("title") == "Neow's Talisman"), options[0])
            return action("choose_option", option_index=choice["index"])
        return action("leave_room")
    if decision == "card_reward":
        early_pick = player.get("deck_size", 0) < 15
        upgrades = [card for card in state["cards"] if
                    card["type"] == "Attack" and (card.get("stats") or {}).get("damage", 0) >= 8
                    and (card.get("cost") or 0) <= 2]
        if early_pick and upgrades:
            card = max(upgrades, key=lambda item: item["stats"]["damage"] / max(1, item["cost"]))
            return action("select_card_reward", card_index=card["index"])
        if state.get("can_skip", True):
            return action("skip_card_reward")
        return action("select_card_reward", card_index=state["cards"][0]["index"])
    if decision == "bundle_select":
        return action("select_bundle", bundle_index=0)
    if decision == "card_select":
        cards = sorted(state["cards"], key=lambda card: (card.get("upgraded", False),
                                                        card.get("rarity") == "Basic"))
        count = state["min_select"]
        if count == 0:
            return action("skip_select")
        return action("select_cards", indices=",".join(str(card["index"]) for card in cards[:count]))
    if decision == "shop":
        return action("leave_room")
    if decision == "unknown":
        return action("proceed")
    raise RuntimeError(f"Unsupported decision: {decision}")


def fallback_actions(state):
    """Alternatives, in order, for escaping a state that an action did not change."""
    decision = state.get("decision")
    options = []
    if decision in {"event_choice", "rest_site"}:
        options += [action("choose_option", option_index=o["index"]) for o in state.get("options", [])
                    if not o.get("is_locked") and o.get("is_enabled", True)]
    elif decision == "combat_play":
        options.append(action("end_turn"))
    elif decision == "card_reward":
        options.append(action("skip_card_reward"))
        options += [action("select_card_reward", card_index=c["index"]) for c in state.get("cards", [])]
    elif decision == "card_select":
        options.append(action("skip_select"))
        cards = state.get("cards", [])
        count = max(1, state.get("min_select", 1))
        if len(cards) >= count:
            options.append(action("select_cards", indices=",".join(str(c["index"]) for c in cards[:count])))
    elif decision == "map_select":
        options += [action("select_map_node", col=c["col"], row=c["row"]) for c in state.get("choices", [])]
    options += [action("leave_room"), action("proceed")]
    return options


def record(handle, **entry):
    handle.write(json.dumps(entry) + "\n")
    handle.flush()


def read_response(messages, log):
    # Generous: under full CPU load a slow decision is not a dead runner.
    deadline = time.monotonic() + 120
    while True:
        try:
            line = messages.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty:
            raise RuntimeError("Runner timed out waiting for a decision") from None
        if line is None:
            raise RuntimeError("Runner closed its output")
        try:
            response = json.loads(line)
        except ValueError:
            record(log, diagnostic=line.rstrip())
            continue
        return response


def practice(seed, max_steps, *, policy=POLICY, decide=choose, boss_only=False, metadata=None, observe=None,
             persist=True, keep_trace=True, fetch_map=False, fight_search=None):
    """Play one seeded run. With persist=False the run folder is deleted afterwards;
    with keep_trace=False only its summary is kept."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_id = f"{stamp}-{uuid4().hex[:8]}"
    # Runs play in a local scratch folder; kept runs move to the (possibly synced) records
    # folder only when finished, so a sync client never sees half-written files.
    folder = ROOT / ".scratch/runs" / run_id
    folder.mkdir(parents=True)
    summary = {"schema_version": 1, "id": run_id, "seed": seed, "policy": policy,
               "character": "Ironclad", "ascension": 0, "status": "running", "steps": 0,
               "steam_build": STEAM_BUILD, "assembly_sha256": GAME_SHA256, "runner_stamp": RUNNER_STAMP,
               "load_start": load_stamp()}
    summary.update(metadata or {})
    start_time = time.monotonic()
    rng = random.Random(seed)

    def publish():
        summary["duration_sec"] = round(time.monotonic() - start_time, 2)
        tmp = folder / "summary.tmp"
        tmp.write_text(json.dumps(summary), encoding="utf-8")
        replace_retry(tmp, folder / "summary.json")

    if persist:
        publish()
    child = None
    fought_boss = False
    try:
        with (folder / "trace.jsonl").open("x", encoding="utf-8") as log, \
                (folder / "engine.log").open("x", encoding="utf-8") as diagnostics:
            record(log, metadata=summary)
            def launch():
                process = subprocess.Popen([DOTNET, OUTPUT / "Sts2Headless.dll"],
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=diagnostics, text=True, encoding="utf-8", bufsize=1, **NO_WINDOW)
                unthrottle(process.pid)
                queue_ = queue.Queue()
                threading.Thread(target=read_output, args=(process.stdout, queue_), daemon=True).start()
                return process, queue_

            def ask(request_):
                child.stdin.write(json.dumps(request_) + "\n")
                child.stdin.flush()
                return read_response(messages, log)

            searched = set()
            child, messages = launch()
            ready = read_response(messages, log)
            record(log, startup=ready)
            if ready.get("type") != "ready":
                raise RuntimeError("Runner did not announce readiness")
            request = {"cmd": "start_run", "character": "Ironclad", "ascension": 0, "seed": seed}
            repeated = Counter()
            tried = {}
            act_floors = {}  # deepest floor seen in each act, for whole-game progress
            recorded_map_act = None
            for step in range(max_steps + 1):
                if isinstance(request, dict) and "_pre" in request:
                    # decide() may ask for side requests (e.g. set_draw_order) to be sent first; their responses are not states
                    request = dict(request)
                    for side in request.pop("_pre"):
                        child.stdin.write(json.dumps(side) + "\n")
                        child.stdin.flush()
                        read_response(messages, log)
                record(log, request=request)
                child.stdin.write(json.dumps(request) + "\n")
                child.stdin.flush()
                state = read_response(messages, log)
                record(log, response=state)
                summary["steps"] = step
                if (state.get("type") == "error" and request.get("cmd") == "action"
                        and summary.get("action_errors", 0) < 10 and step > 0):
                    # The engine refused or failed this action. Re-read the state (runners
                    # built with get_state support) and avoid repeating the same action.
                    failure = state.get("message", "")
                    tried.setdefault(signature, set()).add(json.dumps(request, sort_keys=True))
                    record(log, request={"cmd": "get_state"})
                    child.stdin.write(json.dumps({"cmd": "get_state"}) + "\n")
                    child.stdin.flush()
                    state = read_response(messages, log)
                    record(log, response=state)
                    if state.get("type") == "error":
                        raise RuntimeError(failure or "Unknown simulator error")
                    summary["action_errors"] = summary.get("action_errors", 0) + 1
                if state.get("type") == "error":
                    raise RuntimeError(state.get("message", "Unknown simulator error"))
                if (fight_search is not None and state.get("decision") == "combat_play"
                        and fight_search.wants(state)):
                    ctx_ = state.get("context") or {}
                    where_ = (ctx_.get("act"), ctx_.get("floor"))
                    if where_ not in searched:
                        searched.add(where_)
                        save_path = folder / "fight_save.json"
                        saved = ask({"cmd": "write_continue_save", "path": str(save_path)})
                        if saved.get("success"):
                            variant = fight_search.search(save_path)
                            summary.setdefault("searches", []).append({"at": list(where_), "variant": variant})
                            # Play the real fight from the same checkpoint in a fresh runner.
                            child.stdin.close()
                            child.kill()
                            child.wait()
                            child, messages = launch()
                            read_response(messages, log)
                            state = ask({"cmd": "load_save", "path": str(save_path)})
                            if state.get("decision") == "map_select" and state.get("choices"):
                                node = state["choices"][0]
                                state = ask(action("select_map_node", col=node["col"], row=node["row"]))
                            for _ in range(20):
                                if state.get("decision") == "combat_play" or state.get("type") == "error":
                                    break
                                state = ask(decide(state, rng))
                            if state.get("type") == "error":
                                raise RuntimeError(state.get("message", "fight replay failed"))
                if observe is not None:
                    observe(state)
                context = state.get("context") or {}
                player = state.get("player") or {}
                in_first_boss = context.get("act") == 1 and context.get("room_type") == "Boss"
                if in_first_boss and state.get("decision") == "combat_play":
                    fought_boss = True
                    summary["boss_reached"] = True
                if boss_only and fought_boss and context.get("act", 1) > 1:
                    summary["status"] = "boss_clear"
                    break
                if context.get("act") is not None and context.get("floor") is not None:
                    act_floors[context["act"]] = max(act_floors.get(context["act"], 0), context["floor"])
                    summary["acts_cleared"] = max(summary.get("acts_cleared", 0), context["act"] - 1)
                    summary["total_floor"] = sum(act_floors.values())
                if context.get("act") == 2 and "act2_entry" not in summary and "deck" in player:
                    names = [c.get("name") for c in player["deck"]]
                    summary["act2_entry"] = {"hp": player.get("hp"), "max_hp": player.get("max_hp"),
                                             "gold": player.get("gold"), "deck": len(names),
                                             "basics": sum(n in ("Strike", "Defend") for n in names)}
                if context.get("act") is not None and context.get("floor") is not None and "deck" in player:
                    point = {"act": context["act"], "floor": context["floor"], "hp": player.get("hp"),
                             "max_hp": player.get("max_hp"), "deck": player["deck"]}
                    previous = summary.get("best", {"act": 0, "floor": 0})
                    if (point["act"], point["floor"]) >= (previous["act"], previous["floor"]):
                        summary["best"] = point
                if boss_only and fought_boss and in_first_boss and state.get("decision") == "card_reward" and not state.get("from_event"):
                    summary["status"] = "boss_clear"
                    break
                fights = summary.setdefault("fights", [])
                where = [context.get("act"), context.get("floor")]
                # Guard: a fight room must show a fight. A runner that jumps from the map straight to
                # the reward (seen with the Kaiser Crab boss) is an error, not a win.
                if (state.get("decision") == "card_reward" and not state.get("from_event")
                        and context.get("room_type") in ("Monster", "Elite", "Boss")
                        and not any(f["at"] == where for f in fights)):
                    raise RuntimeError(f"fight skipped: {context.get('room_type')} at act {where[0]} floor {where[1]}"
                                       f" ({(context.get('boss') or {}).get('id', '')})")
                if state.get("decision") == "combat_play" and (not fights or fights[-1]["at"] != where):
                    fights.append({"at": where, "room": context.get("room_type"), "hp_start": player.get("hp"),
                                   "max_hp": player.get("max_hp"), "plays": 0})
                elif fights and "hp_end" not in fights[-1] and state.get("decision") != "combat_play":
                    fights[-1]["hp_end"] = player.get("hp", 0)
                    # A boss or elite that ends within 2 decisions of ours was not really fought (runner
                    # skipped part of the fight under CPU load): an error, not a win.
                    if (fights[-1].get("room") in ("Boss", "Elite") and fights[-1].get("plays", 9) < 3
                            and state.get("decision") in ("card_reward", "map_select", "rewards", "boss_reward", "treasure")):
                        raise RuntimeError(f"fight skipped: {fights[-1].get('room')} at act {where[0]} "
                                           f"floor {fights[-1]['at'][1]} ended after {fights[-1]['plays']} decisions")
                if state.get("decision") == "combat_play" and fights and fights[-1]["at"] == where:
                    fights[-1]["plays"] = fights[-1].get("plays", 0) + 1
                if state.get("decision") == "combat_play" and state.get("enemies"):
                    summary["last_fight"] = {"act": context.get("act"), "floor": context.get("floor"),
                                             "room": context.get("room_type"),
                                             "enemies": sorted({e["name"] for e in state["enemies"]})}
                if state.get("decision") == "game_over":
                    summary["status"] = "victory" if state.get("victory") else "defeat"
                    if state.get("victory"):
                        summary["acts_cleared"] = max(summary.get("acts_cleared", 0), context.get("act", 3))
                    break
                if step == max_steps:
                    summary["status"] = "capped"
                    break
                if persist:
                    publish()
                signature = json.dumps(state, sort_keys=True)
                repeated[signature] += 1
                if repeated[signature] >= 8:
                    raise RuntimeError(f"Repeated unchanged state: {state.get('decision')}")
                if fetch_map and state.get("decision") == "map_select":
                    # Give the policy the whole act map, not only the next nodes.
                    child.stdin.write(json.dumps({"cmd": "get_map"}) + "\n")
                    child.stdin.flush()
                    full_map = read_response(messages, log)
                    if full_map.get("type") == "map":
                        state = {**state, "map": full_map}
                        if keep_trace and state.get("context", {}).get("act") != recorded_map_act:
                            # once per act, for the monitor's replay viewer (monitor_data.py)
                            recorded_map_act = state.get("context", {}).get("act")
                            record(log, map=full_map)
                request = decide(state, rng)
                # Some engine actions are silently ignored (for example a few event
                # options). When a state repeats, try an action not yet tried here.
                attempted = tried.setdefault(signature, set())
                if repeated[signature] > 1 and (json.dumps(request, sort_keys=True) in attempted
                                                or repeated[signature] >= 3):
                    request = next((option for option in fallback_actions(state)
                                    if json.dumps(option, sort_keys=True) not in attempted), request)
                    summary["recoveries"] = summary.get("recoveries", 0) + 1
                attempted.add(json.dumps(request, sort_keys=True))
    except (OSError, RuntimeError, TypeError, KeyError, ValueError, IndexError) as error:
        summary.update(status="error", error=str(error))
    except KeyboardInterrupt:
        summary["status"] = "stopped"
        raise
    finally:
        summary["load_end"] = load_stamp()
        if child is not None:
            child.stdin.close()
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        if persist:
            if not keep_trace and summary["status"] != "error":
                summary["trace"] = False
                for name in ("trace.jsonl", "engine.log"):
                    (folder / name).unlink(missing_ok=True)
            publish()
            move_folder(folder, RECORDS / run_id)
        else:
            shutil.rmtree(folder, ignore_errors=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--seed", action="append", help="Exact seed, repeat for multiple runs.")
    parser.add_argument("--max-steps", type=int, default=1000)
    args = parser.parse_args()
    if args.runs < 1 or args.max_steps < 1:
        parser.error("Run count and step limit must be positive.")
    if not (DOTNET).is_file():
        parser.error("First run python3 simulator/setup_headless.py.")
    seeds = args.seed or [f"BASE{uuid4().hex[:10].upper()}" for _ in range(args.runs)]
    for seed in seeds:
        result = practice(seed, args.max_steps)
        point = result.get("best", {})
        print(f"{seed}: {result['status']} · act {point.get('act', '—')} "
              f"floor {point.get('floor', '—')} · {result['steps']} decisions "
              f"· {result['duration_sec']} s", flush=True)
        if result.get("error"):
            print(f"  {result['error']}", flush=True)


if __name__ == "__main__":
    main()
