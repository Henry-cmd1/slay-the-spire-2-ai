"""Train an action-level policy for Ironclad's Act 1 combat."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import math
from statistics import mean

from full_run import TRAINER_LOCK, action, damage, practice
from setup_headless import OUTPUT, ROOT
from train_boss import (CHECKPOINT_INTERVAL, DIRECTORY as OLD_DIRECTORY, EVAL_SEEDS,
                        combat, incoming_damage, potion_action, save, strategy)

DIRECTORY = ROOT / "records/combat-training"
CHECKPOINTS = DIRECTORY / "checkpoints"
POLICY = "ironclad-action-policy-v2"
PLANNER = None
GAMMA = 0.99
LEARNING_RATE = 0.06


def features(state, card=None, enemy=None, *, end_turn=False, potion=False):
    player = state["player"]
    enemies = state["enemies"]
    danger = max(0, sum(map(incoming_damage, enemies)) - player["block"])
    boss = state["context"].get("room_type") == "Boss"
    low_hp = player["hp"] <= 26
    energy = min(1, state["energy"] / 3)
    context = {
        "bias": 1.0, "boss": float(boss), "low_hp": float(low_hp),
        "danger": min(1, danger / 25), "energy": energy,
    }
    if end_turn or potion:
        kind = "end" if end_turn else "potion"
        return {f"{kind}:{key}": value for key, value in context.items()}, context
    stats = card.get("stats") or {}
    aim = card.get("target_type")
    if aim == "AllEnemies":
        damage_done = sum(damage(card, target) for target in enemies)
    else:
        damage_done = damage(card, enemy) if enemy else stats.get("damage", 0)
    blocks = min(danger, stats.get("block", 0))
    values = {
        "damage": min(1.5, damage_done / 20), "useful_block": min(1, blocks / 15),
        "cost": max(0, card["cost"]) / 3, "draw": min(1, stats.get("cards", 0) / 3),
        "vulnerable": min(1, stats.get("vulnerablepower", 0) / 3),
        "lethal_target": float(enemy is not None and damage_done >= enemy["hp"] + enemy["block"]),
        "target_attack": min(1, incoming_damage(enemy) / 20) if enemy else 0,
        "power": float(card["type"] == "Power"),
    }
    label = card.get("id", card["name"])
    row = {f"card:{label}": 1.0, **values}
    row.update({f"boss:{key}": value for key, value in values.items()} if boss else {})
    row.update({"block_low_hp": values["useful_block"] if low_hp else 0,
                "block_lethal": values["useful_block"] if danger >= player["hp"] else 0,
                "early_power": values["power"] if state["round"] <= 2 else 0})
    return {key: value for key, value in row.items() if value}, context


def legal_actions(state):
    enemies = state["enemies"]
    cards = state["hand"]
    options = []
    for card in cards:
        if not card["can_play"]:
            continue
        if card.get("target_type") == "AnyEnemy":
            for enemy in enemies:
                options.append((action("play_card", card_index=card["index"], target_index=enemy["index"]),
                                features(state, card, enemy)[0]))
        else:
            target = enemies[0] if len(enemies) == 1 else None
            options.append((action("play_card", card_index=card["index"]), features(state, card, target)[0]))
    potion = potion_action(state, "reserve", [card for card in cards if card["type"] == "Attack"])
    if potion:
        options.append((potion, features(state, potion=True)[0]))
    end, context = features(state, end_turn=True)
    options.append((action("end_turn"), end))
    return options, context


def dot(weights, values):
    return sum(weights.get(key, 0) * value for key, value in values.items())


class Actor:
    def __init__(self, policy, explore, prior_weight):
        self.policy = policy
        self.explore = explore
        self.prior_weight = prior_weight
        self.steps = []
        self.pending = None

    def decide(self, state, rng):
        decision = state["decision"]
        if PLANNER and decision != "combat_play":
            return PLANNER.outside_combat(state, rng)
        if decision == "shop":
            # The current headless build can interrupt a run on relic purchase.
            return action("leave_room")
        if decision != "combat_play":
            return strategy(7, state, rng)
        options, context = legal_actions(state)
        if PLANNER:
            scores = PLANNER.rank_turn(state, [candidate for candidate, _ in options])
            logits = [score + max(-1.5, min(1.5, dot(self.policy, vector)))
                      for score, (_, vector) in zip(scores, options)]
        else:
            prior = combat(state, "balanced", "reserve")
            logits = [dot(self.policy, vector) + (self.prior_weight if candidate == prior else 0)
                      for candidate, vector in options]
        if not self.explore:
            return options[max(range(len(options)), key=logits.__getitem__)][0]
        peak = max(logits)
        temperature = 0.45 if PLANNER else 1.0
        weights = [math.exp((value - peak) / temperature) for value in logits]
        total = sum(weights)
        probabilities = [weight / total for weight in weights]
        index = rng.choices(range(len(options)), weights=weights)[0]
        selected, vector = options[index]
        gradient = Counter(vector)
        for (_, alternative), probability in zip(options, probabilities):
            for key, value in alternative.items():
                gradient[key] -= probability * value
        player = state["player"]
        self.pending = (gradient, context, player["hp"], sum(e["hp"] for e in state["enemies"]),
                        (state["context"]["act"], state["context"]["floor"]))
        return selected

    def observe(self, state):
        if self.pending is None:
            return
        gradient, context, hp, enemy_hp, position = self.pending
        self.pending = None
        player = state.get("player") or {}
        position_now = state.get("context") or {}
        same_room = position == (position_now.get("act"), position_now.get("floor"))
        hp_delta = max(-40, min(10, player.get("hp", hp) - hp))
        reward = (0.06 if PLANNER else 0.025) * hp_delta
        if same_room and state["decision"] == "combat_play":
            reward += 0.006 * max(0, enemy_hp - sum(enemy["hp"] for enemy in state["enemies"]))
        elif state["decision"] != "game_over" and (not PLANNER or state["decision"] in {"card_reward", "map_select"}):
            reward += 0.30
        self.steps.append((gradient, context, reward))


def play(seed, policy, phase, checkpoint, prior_weight):
    actor = Actor(policy, explore=phase == "training", prior_weight=prior_weight)
    run = practice(seed, 1000, policy=POLICY, decide=actor.decide, boss_only=True,
                   observe=actor.observe if actor.explore else None,
                   metadata={"phase": phase, "checkpoint": checkpoint, "scripted_prior": prior_weight})
    return run, actor.steps


def learn(model, run, steps):
    if run["status"] not in {"boss_clear", "defeat"} or not steps:
        return
    value = model["value"]
    policy = model["policy"]
    future = 5.0 if run["status"] == "boss_clear" else -1.5
    gradient = Counter()
    value_gradient = Counter()
    for action_gradient, context, reward in reversed(steps):
        future = reward + GAMMA * future
        advantage = max(-5, min(5, future - dot(value, context)))
        for key, amount in action_gradient.items():
            gradient[key] += advantage * amount
        for key, amount in context.items():
            value_gradient[key] += advantage * amount
    scale = (0.035 if PLANNER else LEARNING_RATE) / math.sqrt(len(steps))
    for key, amount in gradient.items():
        policy[key] = max(-8, min(8, policy.get(key, 0) + scale * amount))
    for key, amount in value_gradient.items():
        value[key] = max(-8, min(8, value.get(key, 0) + scale * 0.35 * amount))
    model["updates"] += 1


def prior_weight(attempts):
    return 1.6 if attempts < CHECKPOINT_INTERVAL else 0.35


def evaluate(executor, model, count):
    policy = dict(model["policy"])
    prior = prior_weight(count)
    futures = [executor.submit(play, seed, policy, "evaluation", count, prior) for seed in EVAL_SEEDS]
    runs = [future.result()[0] for future in futures]
    outcomes = Counter(r["status"] for r in runs)
    result = {"policy": POLICY, "training_runs": count, "evaluated_runs": len(runs), "scripted_prior": prior,
              "mean_floor": round(mean(r.get("best", {}).get("floor", 0) for r in runs), 2),
              "boss_clears": outcomes["boss_clear"], "boss_reaches": sum(r.get("boss_reached", False) for r in runs),
              "interruptions": len(runs) - outcomes["defeat"] - outcomes["boss_clear"]}
    save(CHECKPOINTS / f"{count:08d}.json", result)
    print("Evaluation", json.dumps(result), flush=True)
    return result


def retain_best(model, result):
    """Keep the strongest validated weights when an exploratory batch regresses."""
    path = DIRECTORY / "champion.json"
    candidate = {"result": result, "policy": model["policy"], "value": model["value"]}
    save(DIRECTORY / "evaluated-models" / f"{result['training_runs']:08d}.json", candidate)
    incumbent = json.loads(path.read_text()) if path.exists() else None

    def ranking(checkpoint):
        return (checkpoint["boss_clears"], checkpoint["mean_floor"],
                checkpoint["boss_reaches"], -checkpoint["interruptions"])

    if incumbent is None or ranking(result) > ranking(incumbent["result"]):
        save(path, candidate)
        retained = candidate
    else:
        retained = incumbent
    model["policy"] = retained["policy"]
    model["value"] = retained["value"]
    save(DIRECTORY / "model.json", model)
    print(f"Retained checkpoint {retained['result']['training_runs']}", flush=True)


def main():
    global DIRECTORY, CHECKPOINTS, POLICY, PLANNER
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=200)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--evaluate", action="store_true", help="Evaluate the saved policy at its current checkpoint.")
    parser.add_argument("--planner", action="store_true", help="Use the tactical turn planner with learned action scores.")
    args = parser.parse_args()
    if args.planner:
        import turn_planner
        PLANNER = turn_planner
        DIRECTORY = ROOT / "records/planner-training"
        CHECKPOINTS = DIRECTORY / "checkpoints"
        POLICY = "ironclad-turn-planner-v3"
    if min(args.runs, args.workers) < 1:
        parser.error("Run and worker counts must be positive.")
    if not (OUTPUT / "dotnet").is_file():
        parser.error("First run python3 simulator/setup_headless.py.")
    OLD_DIRECTORY.mkdir(parents=True, exist_ok=True)
    model_path = DIRECTORY / "model.json"
    with TRAINER_LOCK.open("a") as lock, ThreadPoolExecutor(max_workers=args.workers) as executor:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("A trainer is already running.")
        model = json.loads(model_path.read_text()) if model_path.exists() else {
            "version": 1, "attempts": 0, "updates": 0, "policy": {}, "value": {}, "outcomes": {}}
        count = model["attempts"]
        if args.evaluate:
            if count % CHECKPOINT_INTERVAL:
                parser.error("Evaluation requires a completed checkpoint.")
            if PLANNER and (CHECKPOINTS / f"{count:08d}.json").exists():
                parser.error("This checkpoint already has a recorded candidate evaluation.")
            evaluate(executor, model, count)
            return
        target = count + args.runs
        if count % CHECKPOINT_INTERVAL == 0 and not (CHECKPOINTS / f"{count:08d}.json").exists():
            result = evaluate(executor, model, count)
            if PLANNER:
                retain_best(model, result)
        while count < target:
            checkpoint = (count // CHECKPOINT_INTERVAL + 1) * CHECKPOINT_INTERVAL
            end = min(target, checkpoint, count + args.workers)
            policy = dict(model["policy"])
            prefix = "PLANTRAIN" if PLANNER else "COMBATTRAIN"
            futures = [executor.submit(play, f"{prefix}{i:08d}", policy, "training", checkpoint, prior_weight(count))
                       for i in range(count + 1, end + 1)]
            for future in futures:
                run, steps = future.result()
                learn(model, run, steps)
                count += 1
                model["attempts"] = count
                status = run["status"]
                model["outcomes"][status] = model["outcomes"].get(status, 0) + 1
                save(model_path, model)
                if count % 25 == 0 or status == "boss_clear":
                    print(f"Training {count}/{target}: {status}; policy updates {model['updates']}", flush=True)
            if count == checkpoint:
                result = evaluate(executor, model, count)
                if PLANNER:
                    retain_best(model, result)


if __name__ == "__main__":
    main()
