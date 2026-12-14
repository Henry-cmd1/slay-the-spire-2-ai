"""Send commands to a built STS2 headless runner and record the exchange."""
import argparse
import json
import queue
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from paths import RECORDS
from setup_headless import DOTNET, GAME_SHA256, OUTPUT, ROOT, STEAM_BUILD

SMOKE_SEED = "IRONCLADTEST"


def read_output(stream, output):
    for line in stream:
        output.put(line)
    output.put(None)


def run_smoke(exchange, state, fights):
    if state.get("decision") != "event_choice" or state.get("event_name") != "Neow":
        raise RuntimeError("Expected the opening Neow event.")
    option = next((item for item in state["options"] if item["title"] == "Neow's Talisman"), None)
    if option is None:
        raise RuntimeError("Neow's Talisman is missing from the seeded run.")
    state = exchange({"cmd": "action", "action": "choose_option",
                      "args": {"option_index": option["index"]}})
    if state.get("decision") != "map_select":
        raise RuntimeError("Expected the opening map after choosing Neow's Talisman.")
    if fights == 2 and not exchange({"cmd": "get_map"}).get("rows"):
        raise RuntimeError("Expected a populated Act 1 map.")
    state = exchange({"cmd": "action", "action": "select_map_node",
                      "args": {"col": 0, "row": 1}})
    if [enemy["name"] for enemy in state.get("enemies", [])] != ["Shrinker Beetle"]:
        raise RuntimeError("Expected the seeded Shrinker Beetle encounter.")
    state = play_combat(exchange, state)
    print(f"First card reward reached with {state['player']['hp']} HP.")
    if fights == 1:
        return
    state = exchange({"cmd": "action", "action": "skip_card_reward"})
    if state.get("decision") != "map_select":
        raise RuntimeError("Expected the map after skipping the first reward.")
    node = next((choice for choice in state["choices"] if choice["type"] == "Monster"), None)
    if node is None:
        raise RuntimeError("Expected a reachable second monster node.")
    state = exchange({"cmd": "action", "action": "select_map_node",
                      "args": {"col": node["col"], "row": node["row"]}})
    print("Second encounter: " + ", ".join(enemy["name"] for enemy in state.get("enemies", [])))
    state = play_combat(exchange, state)
    print(f"Second card reward reached with {state['player']['hp']} HP.")


def play_combat(exchange, state):
    for _ in range(40):
        if state.get("decision") == "card_reward":
            return state
        if state.get("decision") != "combat_play":
            break
        attacks = [card for card in state["hand"] if card["can_play"] and
                   card["type"] == "Attack"]
        if attacks:
            card = max(attacks, key=lambda item: (item.get("stats") or {}).get("damage", 0))
            state = exchange({"cmd": "action", "action": "play_card",
                              "args": {"card_index": card["index"], "target_index": 0}})
        else:
            state = exchange({"cmd": "action", "action": "end_turn"})
    raise RuntimeError(f"Expected a card reward after combat, got {state.get('decision')}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, help="Output path. Defaults to records/simulator/.")
    parser.add_argument("--seed", default=SMOKE_SEED)
    parser.add_argument("--smoke", action="store_true", help="Play the fixed Ironclad test fight.")
    parser.add_argument("--fights", type=int, choices=(1, 2), default=1,
                        help="Number of fights to play in smoke mode.")
    parser.add_argument("runner", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.runner
    if command[:1] == ["--"]:
        command = command[1:]
    local_runner = not command
    if local_runner:
        command = [DOTNET, OUTPUT / "Sts2Headless.dll"]
        if not command[0].is_file():
            parser.error("Run python3 simulator/setup_headless.py first or supply a runner after --.")
    if args.smoke and args.seed != SMOKE_SEED:
        parser.error(f"--smoke requires seed {SMOKE_SEED}.")
    if args.fights != 1 and not args.smoke:
        parser.error("--fights requires --smoke.")
    if args.log is None:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        args.log = RECORDS / "simulator" / f"{timestamp}-{uuid4().hex[:12]}.jsonl"
    args.log.parent.mkdir(parents=True, exist_ok=True)

    with args.log.open("x", encoding="utf-8") as log:
        metadata = {"schema_version": 1, "seed": args.seed, "character": "Ironclad",
                    "ascension": 0}
        if local_runner:
            metadata.update(steam_build=STEAM_BUILD, assembly_sha256=GAME_SHA256)
        log.write(json.dumps({"metadata": metadata}) + "\n")
        log.flush()
        print(f"Recording to {args.log}", file=sys.stderr)
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 text=True, encoding="utf-8", bufsize=1)
        output = queue.Queue()
        threading.Thread(target=read_output, args=(child.stdout, output), daemon=True).start()

        def exchange(request):
            log.write(json.dumps({"request": request}) + "\n")
            log.flush()
            child.stdin.write(json.dumps(request) + "\n")
            child.stdin.flush()
            while True:
                try:
                    line = output.get(timeout=45)
                except queue.Empty:
                    raise RuntimeError("Runner did not respond within 45 seconds.") from None
                if line is None:
                    raise RuntimeError("Runner exited before returning a decision.")
                try:
                    response = json.loads(line)
                except json.JSONDecodeError:
                    print(line.rstrip(), file=sys.stderr)
                    continue
                if isinstance(response, dict):
                    if response.get("type") == "ready":
                        log.write(json.dumps({"startup": response}) + "\n")
                        log.flush()
                        continue
                    log.write(json.dumps({"response": response}) + "\n")
                    log.flush()
                    if response.get("type") == "error":
                        raise RuntimeError(response["message"])
                    if not args.smoke:
                        print(json.dumps(response, indent=2), flush=True)
                    return response

        try:
            state = exchange({"cmd": "start_run", "character": "Ironclad",
                              "seed": args.seed, "ascension": 0})
            if args.smoke:
                run_smoke(exchange, state, args.fights)
            else:
                for line in sys.stdin:
                    request = json.loads(line)
                    if request.get("cmd") == "quit":
                        break
                    exchange(request)
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError) as error:
        raise SystemExit(str(error))
