"""Learn which Ironclad strategies beat the first boss on simulated runs."""
import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from functools import partial
from itertools import combinations, product
import json
from math import log, sqrt
from statistics import mean
import time

from full_run import TRAINER_LOCK, action, choose, damage, practice
from paths import RECORDS as RECORDS_ROOT, try_lock
from setup_headless import DOTNET, OUTPUT, ROOT

DIRECTORY = RECORDS_ROOT / "boss-training"
POLICY = "ironclad-boss-bandit-v1"
CHECKPOINT_INTERVAL = 200
EVAL_SEEDS = [f"BOSSEVAL{i:04d}" for i in range(32)]
ARMS = list(product(("damage", "balanced"), ("shops", "fights"), ("early", "reserve")))
CHECKPOINTS = DIRECTORY / "checkpoints"


def attack_action(card, enemy):
    args = {"card_index": card["index"]}
    if card.get("target_type") == "AnyEnemy":
        args["target_index"] = enemy["index"]
    return action("play_card", **args)


def incoming_damage(enemy):
    return sum(intent.get("total_damage", intent.get("damage", 0))
               for intent in enemy.get("intents") or [])


def potion_action(state, potion_style, attacking):
    enemies = state["enemies"]
    player = state["player"]
    boss = state["context"].get("room_type") == "Boss"
    incoming = max(0, sum(map(incoming_damage, enemies)) - player["block"])
    urgent = incoming >= player["hp"] or player["hp"] <= 24
    spend = boss or urgent or potion_style == "early"
    for potion in player.get("potions", []):
        values = potion.get("vars") or {}
        name = potion["name"]
        request = action("use_potion", potion_index=potion["index"])
        if name in ("Fire Potion", "Explosive Ampoule") and spend:
            lethal = [e for e in enemies if e["hp"] + e["block"] <= values.get("Damage", 0)]
            if lethal:
                if potion["target_type"] == "AnyEnemy":
                    target = max(lethal, key=incoming_damage)
                    request["args"]["target_index"] = target["index"]
                return request
            if boss and state["round"] <= 2 and name == "Fire Potion" and enemies:
                request["args"]["target_index"] = enemies[0]["index"]
                return request
        if name == "Blood Potion" and (boss or player["hp"] <= 40) and player["max_hp"] - player["hp"] >= 16:
            return request
        if name == "Block Potion" and spend and incoming >= 10:
            return request
        if name == "Energy Potion" and spend and state["energy"] <= 1 and any(c["cost"] <= state["energy"] + values.get("Energy", 0) for c in attacking):
            return request
        if name in ("Strength Potion", "Dexterity Potion") and state["round"] <= 2 and (boss or urgent):
            return request
    return None


def combat(state, posture, potion_style):
    enemies = state["enemies"]
    hand = state["hand"]
    playable = [c for c in hand if c["can_play"]]
    attacks = [c for c in playable if c["type"] == "Attack" and c.get("target_type") in {"AnyEnemy", "AllEnemies", "RandomEnemy"}]
    potion = potion_action(state, potion_style, [c for c in hand if c["type"] == "Attack"])
    if potion:
        return potion
    # Use deterministic hits for lethal estimates. Random hits count only
    # against a lone enemy. Replan after each action as costs and powers change.
    lethal = []
    for enemy in enemies:
        direct = [c for c in attacks if len(enemies) == 1 or c["target_type"] != "RandomEnemy"]
        needed = enemy["hp"] + enemy["block"]
        for size in range(1, min(4, len(direct)) + 1):
            for cards in combinations(direct, size):
                cost = sum(c["cost"] for c in cards)
                if cost <= state["energy"] and sum(damage(c, enemy) for c in cards) >= needed:
                    lethal.append((-incoming_damage(enemy), cost, size, cards[0]["index"], enemy["index"], cards[0], enemy))
            if any(candidate[-1] is enemy for candidate in lethal):
                break
    if lethal:
        _, _, _, _, _, card, enemy = min(lethal, key=lambda entry: entry[:5])
        return attack_action(card, enemy)

    incoming = max(0, sum(map(incoming_damage, enemies)) - state["player"]["block"])
    boss = state["context"].get("room_type") == "Boss"
    if boss or state["round"] <= 2:
        power = next((c for c in playable if c["name"].rstrip("+") in {"Inflame", "Demon Form", "Cruelty"}
                      and incoming < state["player"]["hp"]), None)
        if power:
            return action("play_card", card_index=power["index"])
    candidates = []
    for card in playable:
        stats = card.get("stats") or {}
        block = min(incoming, stats.get("block", 0))
        for enemy in enemies:
            hit = sum(damage(card, target) for target in enemies) if card.get("target_type") == "AllEnemies" else damage(card, enemy)
            vulnerability = stats.get("vulnerable", stats.get("vulnerablepower", 0))
            defense = 1.4 if posture == "balanced" else 0.8
            if incoming >= state["player"]["hp"]:
                defense = 3
            score = (hit + defense * block + 2 * min(vulnerability, 3)) / max(0.65, card["cost"])
            if score > 0:
                candidates.append((score, -enemy["hp"], card, enemy))
    if candidates:
        _, _, card, enemy = max(candidates, key=lambda row: row[:2])
        return attack_action(card, enemy)
    return action("end_turn")


def reward_value(card):
    name = card.get("name", "").rstrip("+")
    if name in {"Inflame", "Demon Form", "Hemokinesis", "Shrug It Off", "Flame Barrier", "Pommel Strike", "Uppercut", "Thunderclap", "Disarm", "Whirlwind", "Iron Wave", "Feed"}:
        return 20
    stats = card.get("stats") or {}
    cost = card.get("card_cost", card.get("cost", 0)) or 0
    if cost <= 2 and card["type"] == "Attack":
        return stats.get("damage", 0) / max(1, cost) + 0.5 * stats.get("block", 0)
    return 0


def strategy(arm, state, rng):
    posture, route, potions = ARMS[arm]
    decision = state["decision"]
    player = state.get("player") or {}
    if decision == "combat_play":
        return combat(state, posture, potions)
    if decision == "map_select" and state.get("choices"):
        wounded = player["hp"] < 45
        priority = {"RestSite": 7 if wounded else 4, "Treasure": 6, "Elite": -3,
                    "Unknown": -1, "Shop": 5 if route == "shops" and player["gold"] >= 100 else 2,
                    "Monster": 4.5 if route == "fights" and not wounded else 3}
        node = max(state["choices"], key=lambda row: (priority.get(row["type"], 0), rng.random()))
        return action("select_map_node", col=node["col"], row=node["row"])
    if decision == "rest_site":
        desired = "HEAL" if player["hp"] <= player["max_hp"] - 14 else "SMITH"
        for option in state["options"]:
            if option.get("is_enabled", True) and option.get("option_id", "").upper() == desired:
                return action("choose_option", option_index=option["index"])
    if decision == "card_reward" and state.get("cards"):
        card = max(state["cards"], key=reward_value)
        if reward_value(card) >= (8 if player.get("deck_size", 0) <= 13 else 16) or not state.get("can_skip", True):
            return action("select_card_reward", card_index=card["index"])
        return action("skip_card_reward")
    if decision == "shop":
        gold = player["gold"]
        cards = [c for c in state.get("cards", []) if c.get("is_stocked") and c["cost"] <= gold
                 and player.get("deck_size", 0) < 16 and reward_value(c) >= 16]
        if cards:
            card = max(cards, key=reward_value)
            return action("buy_card", card_index=card["index"])
        # Relic purchases crash the current headless build, so they are skipped.
    if decision == "card_select" and state.get("context", {}).get("room_type") == "RestSite":
        cards = [c for c in state["cards"] if not c.get("upgraded")]
        if cards and state["min_select"] <= 1 <= state["max_select"]:
            card = max(cards, key=lambda c: (c["name"] == "Bash", reward_value(c)))
            return action("select_cards", indices=str(card["index"]))
    return choose(state, rng)


def play(seed, arm, phase, checkpoint):
    return practice(seed, 1000, policy=POLICY, decide=partial(strategy, arm), boss_only=True,
                    metadata={"phase": phase, "checkpoint": checkpoint, "strategy": arm})


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    for attempt in range(20):
        try:
            temporary.replace(path)
            return
        except PermissionError:  # a sync client (for example Google Drive) may hold the file briefly
            time.sleep(0.25)
    temporary.replace(path)


def score(run):
    if run["status"] == "boss_clear":
        return 5.0
    return min(17, run.get("best", {}).get("floor", 0)) / 17 - 0.35


def greedy(model):
    return max(range(len(ARMS)), key=lambda i: model["arms"][i]["mean"] if model["arms"][i]["count"] else -1)


def exploratory(model, pending):
    total = sum(stat["count"] for stat in model["arms"]) + sum(pending.values()) + 1
    def estimate(i):
        stat = model["arms"][i]
        effective = stat["count"] + pending[i]
        return stat["mean"] + 1.25 * sqrt(log(total) / effective) if effective else float("inf")
    return max(range(len(ARMS)), key=estimate)


def evaluate(executor, model, step):
    arm = greedy(model)
    futures = [executor.submit(play, seed, arm, "evaluation", step) for seed in EVAL_SEEDS]
    runs = [future.result() for future in futures]
    outcomes = Counter(r["status"] for r in runs)
    floors = [r.get("best", {}).get("floor", 0) for r in runs]
    result = {"training_runs": step, "strategy": arm, "evaluated_runs": len(runs),
              "mean_floor": round(mean(floors), 2), "boss_clears": outcomes["boss_clear"],
              "boss_reaches": sum(r.get("boss_reached", False) for r in runs),
              "interruptions": len(runs) - outcomes["defeat"] - outcomes["boss_clear"],
              "confirmed_boss_clear_rate": round(outcomes["boss_clear"] / len(runs), 4)}
    save(CHECKPOINTS / f"{step:08d}.json", result)
    print("Evaluation", json.dumps(result), flush=True)


def train(executor, model, target, workers):
    pending = Counter()
    futures = {}
    launched = model["attempts"]
    stop_at = min(target, (launched // CHECKPOINT_INTERVAL + 1) * CHECKPOINT_INTERVAL)
    while model["attempts"] < stop_at:
        while len(futures) < workers and launched < stop_at:
            arm = exploratory(model, pending)
            launched += 1
            pending[arm] += 1
            seed = f"BOSSTRAIN{launched:08d}"
            future = executor.submit(play, seed, arm, "training", stop_at)
            futures[future] = arm
        done, _ = wait(futures, return_when=FIRST_COMPLETED)
        for future in done:
            arm = futures.pop(future)
            pending[arm] -= 1
            run = future.result()
            model["attempts"] += 1
            model["outcomes"][run["status"]] = model["outcomes"].get(run["status"], 0) + 1
            if run["status"] in {"boss_clear", "defeat"}:
                stat = model["arms"][arm]
                stat["count"] += 1
                stat["mean"] += (score(run) - stat["mean"]) / stat["count"]
            save(DIRECTORY / "model.json", model)
            if model["attempts"] % 25 == 0 or run["status"] == "boss_clear":
                print(f"Training {model['attempts']}/{target}: {run['status']}; arm {arm}; total clears "
                      f"{model['outcomes'].get('boss_clear', 0)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=200, help="Additional attempted training runs.")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.runs < 1 or args.workers < 1:
        parser.error("Run and worker counts must be positive.")
    if not (DOTNET).is_file():
        parser.error("First run python3 simulator/setup_headless.py.")
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    model_path = DIRECTORY / "model.json"
    with TRAINER_LOCK.open("a") as lock, ThreadPoolExecutor(max_workers=args.workers) as executor:
        if not try_lock(lock):
            parser.error("A boss trainer is already running.")
        model = json.loads(model_path.read_text()) if model_path.exists() else {
            "version": 1, "attempts": 0, "arms": [{"count": 0, "mean": 0.0} for _ in ARMS], "outcomes": {}}
        count = model["attempts"]
        target = count + args.runs
        if count % CHECKPOINT_INTERVAL == 0 and not (CHECKPOINTS / f"{count:08d}.json").exists():
            evaluate(executor, model, count)
        while model["attempts"] < target:
            train(executor, model, target, args.workers)
            count = model["attempts"]
            if count % CHECKPOINT_INTERVAL == 0:
                evaluate(executor, model, count)


if __name__ == "__main__":
    main()
