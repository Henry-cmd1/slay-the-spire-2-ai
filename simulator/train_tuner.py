"""Tune the Ironclad turn planner's weights on simulated Act 1 runs (policy v4).

Each generation samples candidate weight sets around the current mean, plays every
candidate on the same fresh seeds, and moves the mean toward the best candidates
(cross-entropy method). After each generation the new mean is evaluated on fixed
evaluation seeds, and the best evaluated weights are kept as the champion.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import fcntl
import json
import os
import random
from statistics import mean, pstdev

from full_run import TRAINER_LOCK, action, practice
from setup_headless import OUTPUT, ROOT
from train_boss import potion_action, save
import turn_planner

POLICY = "ironclad-turn-planner-v4"
DIRECTORY = ROOT / "records/planner-v4"
CHECKPOINTS = DIRECTORY / "checkpoints"
EVAL_SEEDS = [f"BOSSEVAL{i:04d}" for i in range(64)]

# name: (initial spread, lowest, highest, whole number)
SPACE = {
    "damage_weight": (0.3, 0.0, 3.0, False),
    "kill_bonus": (3.0, 0.0, 25.0, False),
    "risk": (0.4, 0.1, 5.0, False),
    "risk_low_hp": (0.5, 0.1, 6.0, False),
    "low_hp_line": (8, 5, 70, True),
    "vulnerable_bonus": (0.8, 0.0, 6.0, False),
    "draw_value": (0.8, 0.0, 6.0, False),
    "power_scale": (0.4, 0.0, 3.0, False),
    "progress_weight": (0.15, 0.0, 1.5, False),
    "map_rest": (2.0, -10.0, 15.0, False),
    "map_treasure": (2.0, -10.0, 15.0, False),
    "map_shop": (2.0, -10.0, 15.0, False),
    "map_monster": (2.0, -10.0, 15.0, False),
    "map_unknown": (2.0, -10.0, 15.0, False),
    "map_elite": (2.0, -12.0, 15.0, False),
    "shop_gold": (30, 50, 400, True),
    "reward_early": (3.0, 0.0, 30.0, False),
    "reward_late": (4.0, 0.0, 40.0, False),
    "reward_deck_cut": (2, 8, 25, True),
    "rest_heal_missing": (5, 0, 60, True),
}
MIN_SPREAD = 0.15  # fraction of the initial spread kept so the search never collapses
SMOOTHING = 0.6    # weight of the elite statistics in each update


def legal_actions(state):
    enemies = state["enemies"]
    options = []
    for card in state["hand"]:
        if not card["can_play"]:
            continue
        if card.get("target_type") == "AnyEnemy":
            options += [action("play_card", card_index=card["index"], target_index=enemy["index"])
                        for enemy in enemies]
        else:
            options.append(action("play_card", card_index=card["index"]))
    potion = potion_action(state, "reserve", [card for card in state["hand"] if card["type"] == "Attack"])
    if potion:
        options.append(potion)
    options.append(action("end_turn"))
    return options


class Agent:
    """Deterministic planner that plays with one weight set."""

    def __init__(self, params):
        self.params = {**turn_planner.DEFAULTS, **params}

    def decide(self, state, rng):
        if state["decision"] != "combat_play":
            return turn_planner.outside_combat(state, rng, self.params)
        options = legal_actions(state)
        scores = turn_planner.rank_turn(state, options, self.params)
        return options[max(range(len(options)), key=scores.__getitem__)]


def play(seed, params, phase, checkpoint, persist):
    return practice(seed, 1000, policy=POLICY, decide=Agent(params).decide, boss_only=True,
                    metadata={"phase": phase, "checkpoint": checkpoint}, persist=persist)


def run_score(run):
    floor = min(17, (run.get("best") or {}).get("floor", 0))
    return 3.0 * (run["status"] == "boss_clear") + 0.75 * bool(run.get("boss_reached")) + floor / 17


def sample(model, rng):
    params = {}
    for name, (_, low, high, whole) in SPACE.items():
        value = min(high, max(low, rng.gauss(model["mean"][name], model["spread"][name])))
        params[name] = round(value) if whole else round(value, 3)
    return params


def write_progress(**values):
    save(DIRECTORY / "progress.json", {"policy": POLICY, **values,
                                        "updated": datetime.now(timezone.utc).isoformat()})


def summarize(runs):
    outcomes = Counter(run["status"] for run in runs)
    return {"evaluated_runs": len(runs),
            "mean_floor": round(mean((r.get("best") or {}).get("floor", 0) for r in runs), 2),
            "boss_clears": outcomes["boss_clear"],
            "boss_reaches": sum(bool(r.get("boss_reached")) for r in runs),
            "interruptions": len(runs) - outcomes["defeat"] - outcomes["boss_clear"],
            "errors": dict(Counter(r["error"][:80] for r in runs if r.get("error")).most_common(5))}


def evaluate(executor, model, label):
    params = model["mean"]
    write_progress(phase="evaluating", generation=model["generation"], attempts=model["attempts"],
                   batch_start=model["attempts"], batch_target=model["attempts"])
    runs = list(executor.map(lambda seed: play(seed, params, "evaluation", model["attempts"], True), EVAL_SEEDS))
    result = {"policy": POLICY, "training_runs": model["attempts"], "generation": model["generation"],
              **summarize(runs), "score": round(mean(map(run_score, runs)), 4), "label": label}
    save(CHECKPOINTS / f"{model['attempts']:08d}.json", result)
    print("Evaluation", json.dumps(result), flush=True)

    champion_path = DIRECTORY / "champion.json"
    incumbent = json.loads(champion_path.read_text()) if champion_path.exists() else None

    def rank(row):
        return (row["boss_clears"], row["mean_floor"], row["boss_reaches"], -row["interruptions"])

    if incumbent is None or rank(result) > rank(incumbent["result"]):
        save(champion_path, {"result": result, "params": params})
        print(f"New champion at {model['attempts']} training runs", flush=True)
    return result


def generation(executor, model, population, seeds_per_generation, batch):
    rng = random.Random(f"{model['generation']}-{model['attempts']}")
    candidates = [dict(model["mean"])] + [sample(model, rng) for _ in range(population - 1)]
    seeds = [f"TUNE{model['generation']:05d}S{i:03d}" for i in range(seeds_per_generation)]
    jobs = [(c, s) for c in range(len(candidates)) for s in seeds]
    scores = [[] for _ in candidates]
    statuses = Counter()
    write_progress(phase="training", generation=model["generation"], attempts=model["attempts"], **batch)
    futures = [(c, executor.submit(play, seed, candidates[c], "training", model["generation"], False))
               for c, seed in jobs]
    for done, (c, future) in enumerate(futures, 1):
        run = future.result()
        scores[c].append(run_score(run))
        statuses[run["status"]] += 1
        if done % 16 == 0 or done == len(futures):
            write_progress(phase="training", generation=model["generation"],
                           attempts=model["attempts"] + done, **batch)
    fitness = [mean(values) for values in scores]
    order = sorted(range(len(candidates)), key=fitness.__getitem__, reverse=True)
    elites = [candidates[i] for i in order[:max(2, population // 4)]]
    for name, (spread, low, high, whole) in SPACE.items():
        values = [elite[name] for elite in elites]
        target_mean, target_spread = mean(values), pstdev(values)
        value = (1 - SMOOTHING) * model["mean"][name] + SMOOTHING * target_mean
        value = min(high, max(low, value))
        model["mean"][name] = round(value) if whole else round(value, 3)
        model["spread"][name] = round(max(MIN_SPREAD * spread, (1 - SMOOTHING) * model["spread"][name]
                                          + SMOOTHING * target_spread), 4)
    model["attempts"] += len(jobs)
    model["generation"] += 1
    model["outcomes"] = dict(Counter(model.get("outcomes", {})) + statuses)
    model["history"].append({"generation": model["generation"], "training_runs": model["attempts"],
                             "mean_fitness": round(fitness[0], 4), "best_fitness": round(fitness[order[0]], 4)})
    save(DIRECTORY / "model.json", model)
    print(f"Generation {model['generation']}: current weights {fitness[0]:.3f}, best candidate "
          f"{fitness[order[0]]:.3f}, {statuses.get('boss_clear', 0)}/{len(jobs)} boss clears", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--generations", type=int, default=1)
    parser.add_argument("--population", type=int, default=12)
    parser.add_argument("--seeds", type=int, default=16, help="Training seeds per generation.")
    parser.add_argument("--workers", type=int, default=max(2, min(6, (os.cpu_count() or 4) - 2)))
    args = parser.parse_args()
    if min(args.generations, args.seeds, args.workers) < 1 or args.population < 4:
        parser.error("Counts must be positive and the population at least 4.")
    if not (OUTPUT / "dotnet").is_file():
        parser.error("First run python3 simulator/setup_headless.py.")
    TRAINER_LOCK.parent.mkdir(parents=True, exist_ok=True)
    model_path = DIRECTORY / "model.json"
    with TRAINER_LOCK.open("a") as lock, ThreadPoolExecutor(max_workers=args.workers) as executor:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("A trainer is already running.")
        defaults = {name: turn_planner.DEFAULTS[name] for name in SPACE}
        model = json.loads(model_path.read_text()) if model_path.exists() else {
            "version": 1, "policy": POLICY, "generation": 0, "attempts": 0, "mean": defaults,
            "spread": {name: spec[0] for name, spec in SPACE.items()}, "outcomes": {}, "history": []}
        for name, spec in SPACE.items():  # weights added after this model was created
            model["mean"].setdefault(name, defaults[name])
            model["spread"].setdefault(name, spec[0])
        if not (CHECKPOINTS / f"{model['attempts']:08d}.json").exists():
            evaluate(executor, model, "starting weights")
        runs_per_generation = args.population * args.seeds
        batch = {"batch_start": model["attempts"],
                 "batch_target": model["attempts"] + args.generations * runs_per_generation}
        for _ in range(args.generations):
            generation(executor, model, args.population, args.seeds, batch)
            evaluate(executor, model, f"generation {model['generation']}")
        write_progress(phase="idle", generation=model["generation"], attempts=model["attempts"],
                       batch_start=model["attempts"], batch_target=model["attempts"])


if __name__ == "__main__":
    main()
