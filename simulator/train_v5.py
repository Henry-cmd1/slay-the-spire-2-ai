"""Train the full-game Ironclad agent (policy v5) toward beating the Act 3 boss.

Each generation does three things:
1. Weight search: sample candidate weight sets around the current mean and play each
   on the same fresh seeds (cross-entropy method). Training runs make a random card
   pick 15% of the time so card values can be measured.
2. Card learning: for every exploratory pick, compare the run's final score with the
   average of runs that explored at the same point of the game. Averaged per card and
   shrunk toward zero when samples are few, this gives a learned correction to each
   card's value.
3. Evaluation: the new mean weights and card values play 128 fixed evaluation seeds.
   They become the champion only if they beat the current champion on those same seeds.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
import os
import random
from statistics import mean, pstdev, stdev

import agent_v5
from compare import game_score
from full_run import RECORDS, TRAINER_LOCK, practice
from paths import RECORDS as RECORDS_ROOT, try_lock
from setup_headless import DOTNET, OUTPUT, ROOT
from train_boss import save

POLICY = "ironclad-full-v5"
DIRECTORY = RECORDS_ROOT / "v5"
CHECKPOINTS = DIRECTORY / "checkpoints"
EVAL_SEEDS = [f"FULLEVAL{i:04d}" for i in range(128)]
TRACED_EVAL_SEEDS = 16       # evaluation runs that keep a turn-by-turn replay
EXPLORE = 0.15               # chance of a random card pick in training runs
SHRINK = 40                  # samples needed before a learned card value counts half
SCORE_TO_VALUE = 10.0        # 0.1 game score (about 2 floors) = 1 card-value point
MAX_SAMPLES = 60000

# name: (initial spread, lowest, highest, whole number)
SPACE = {
    "damage_weight": (0.25, 0.0, 3.0, False), "kill_bonus": (2.5, 0.0, 25.0, False),
    "risk": (0.3, 0.1, 5.0, False), "risk_low_hp": (0.4, 0.1, 6.0, False), "low_hp_line": (8, 5, 70, True),
    "vulnerable_bonus": (0.6, 0.0, 6.0, False), "draw_value": (0.6, 0.0, 6.0, False),
    "power_scale": (0.3, 0.0, 3.0, False), "progress_weight": (0.12, 0.0, 1.5, False),
    "map_rest": (1.5, -10.0, 15.0, False), "map_treasure": (1.5, -10.0, 15.0, False),
    "map_shop": (1.5, -10.0, 15.0, False), "map_monster": (1.5, -10.0, 15.0, False),
    "map_unknown": (1.5, -10.0, 15.0, False), "map_elite": (1.5, -12.0, 15.0, False),
    "shop_gold": (25, 30, 400, True),
    "pick_bar": (0.8, 0.0, 10.0, False), "pick_bar_growth": (0.06, 0.0, 1.0, False),
    "pick_bar_act": (0.3, -2.0, 3.0, False), "duplicate_penalty": (0.4, 0.0, 4.0, False),
    "learned_scale": (0.3, 0.0, 3.0, False), "remove_bar": (0.8, -3.0, 6.0, False),
    "shop_card_bar": (0.8, 0.0, 10.0, False), "relic_reserve": (25, 0, 300, True),
    "buy_potions": (0.3, 0.0, 1.0, False), "heal_fraction": (0.08, 0.1, 1.0, False),
    "boss_heal_fraction": (0.08, 0.1, 1.0, False), "elite_hp_fraction": (0.08, 0.2, 1.0, False),
    "elite_bonus": (1.5, -5.0, 10.0, False), "potion_danger": (0.08, 0.05, 1.0, False),
    "potion_elite": (0.3, 0.0, 1.0, False),
    "power_default": (1.5, 0.0, 15.0, False), "power_length": (0.3, 0.0, 2.5, False),
    "future_weight": (0.3, 0.0, 5.0, False), "future_block": (0.1, 0.0, 0.9, False),
    "intent_weight": (0.15, 0.0, 1.0, False), "dpt_scale": (0.2, 0.3, 3.0, False),
    "hit_base": (2.0, 0.0, 30.0, False), "hit_per_act": (1.5, 0.0, 20.0, False),
}
MIN_SPREAD = 0.15
SMOOTHING = 0.6


def write_progress(**values):
    save(DIRECTORY / "progress.json", {"policy": POLICY, **values,
                                        "updated": datetime.now(timezone.utc).isoformat()})


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return default


def play(seed, params, learned, explore, phase, checkpoint, persist, keep_trace=True):
    agent = agent_v5.Agent(params, learned, explore)
    run = practice(seed, 6000, policy=POLICY, decide=agent.decide, persist=persist, keep_trace=keep_trace,
                   fetch_map=True,
                   metadata={"phase": phase, "checkpoint": checkpoint})
    return run, agent.picks


def learn_cards(samples):
    """Learned value corrections from exploratory picks: [name, act, floor, score]."""
    by_point = defaultdict(list)
    for name, act, floor, score in samples:
        by_point[(act, (floor or 0) // 4)].append(score)
    baseline = {point: mean(scores) for point, scores in by_point.items()}
    advantages = defaultdict(list)
    for name, act, floor, score in samples:
        advantages[name].append(score - baseline[(act, (floor or 0) // 4)])
    skip = mean(advantages["SKIP"]) if advantages.get("SKIP") else 0.0
    learned, table = {}, {}
    for name, values in advantages.items():
        if name == "SKIP":
            continue
        n = len(values)
        effect = (mean(values) - skip) * n / (n + SHRINK)
        learned[name] = round(SCORE_TO_VALUE * effect, 3)
        table[name] = {"n": n, "advantage": round(mean(values) - skip, 4)}
    table["SKIP"] = {"n": len(advantages.get("SKIP", [])), "advantage": 0.0}
    return learned, table


def sample_pair(model, rng):
    """Two mirrored candidates (mean + noise, mean - noise). Mirroring cancels much of
    the sampling noise in the mean update."""
    plus, minus = {}, {}
    for name, (_, low, high, whole) in SPACE.items():
        center, step = model["mean"][name], rng.gauss(0, model["spread"][name])
        for target, value in ((plus, center + step), (minus, center - step)):
            value = min(high, max(low, value))
            target[name] = round(value) if whole else round(value, 3)
    return plus, minus


def summarize(runs):
    acts = Counter(r.get("acts_cleared", 0) for r in runs)
    return {"evaluated_runs": len(runs),
            "mean_floor": round(mean(r.get("total_floor", 0) for r in runs), 2),
            "act1_clears": sum(v for k, v in acts.items() if k >= 1),
            "act2_clears": sum(v for k, v in acts.items() if k >= 2),
            "victories": sum(r["status"] == "victory" for r in runs),
            "interruptions": sum(r["status"] not in ("defeat", "victory") for r in runs),
            "errors": dict(Counter(r["error"][:80] for r in runs if r.get("error")).most_common(5))}


def prune_traces(keep_checkpoints):
    """Delete replays of older v5 evaluations, keeping recent and champion checkpoints."""
    for path in RECORDS.glob("*/summary.json"):
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if run.get("policy") != POLICY or run.get("checkpoint") in keep_checkpoints or run.get("trace") is False:
            continue
        if run.get("status") == "error":
            continue
        for name in ("trace.jsonl", "engine.log"):
            (path.parent / name).unlink(missing_ok=True)
        run["trace"] = False
        path.write_text(json.dumps(run), encoding="utf-8")


def evaluate(executor, model, learned, label):
    params = model["mean"]
    write_progress(phase="evaluating", generation=model["generation"], attempts=model["attempts"],
                   batch_start=model["attempts"], batch_target=model["attempts"])
    jobs = [executor.submit(play, seed, params, learned, 0.0, "evaluation", model["attempts"], True,
                            i < TRACED_EVAL_SEEDS) for i, seed in enumerate(EVAL_SEEDS)]
    runs = [job.result()[0] for job in jobs]
    scores = [round(game_score(run), 4) for run in runs]
    result = {"policy": POLICY, "training_runs": model["attempts"], "generation": model["generation"],
              **summarize(runs), "score": round(mean(scores), 4), "label": label, "seed_scores": scores}

    champion_path = DIRECTORY / "champion.json"
    champion = read_json(champion_path, None)
    if champion is None:
        promote = True
        result["vs_champion"] = None
    else:
        diffs = [a - b for a, b in zip(scores, champion["result"]["seed_scores"])]
        se = stdev(diffs) / math.sqrt(len(diffs))
        result["vs_champion"] = {"mean_diff": round(mean(diffs), 4), "std_error": round(se, 4),
                                 "t": round(mean(diffs) / se, 2) if se else 0.0}
        promote = mean(diffs) > 0
    save(CHECKPOINTS / f"{model['attempts']:08d}.json", result)
    print("Evaluation", json.dumps({k: v for k, v in result.items() if k != "seed_scores"}), flush=True)
    if promote:
        save(champion_path, {"result": result, "params": params, "learned": learned})
        print(f"New champion at {model['attempts']} training runs (score {result['score']})", flush=True)
    champion = read_json(champion_path, {"result": {"training_runs": -1}})
    recent = sorted(int(p.stem) for p in CHECKPOINTS.glob("*.json"))[-3:]
    prune_traces(set(recent) | {champion["result"]["training_runs"]})
    return result


def generation(executor, model, samples, population, seeds_per_generation, batch):
    rng = random.Random(f"v5-{model['generation']}-{model['attempts']}")
    learned = model.get("learned", {})
    candidates = [dict(model["mean"])]
    while len(candidates) < population:
        candidates.extend(sample_pair(model, rng))
    candidates = candidates[:population]
    seeds = [f"FULLTRAIN{model['generation']:05d}S{i:03d}" for i in range(seeds_per_generation)]
    jobs = [(c, s) for c in range(len(candidates)) for s in seeds]
    scores = [[] for _ in candidates]
    statuses = Counter()
    deepest = Counter()
    write_progress(phase="training", generation=model["generation"], attempts=model["attempts"], **batch)
    futures = [(c, executor.submit(play, seed, candidates[c], learned, EXPLORE, "training",
                                   model["generation"], False)) for c, seed in jobs]
    for done, (c, future) in enumerate(futures, 1):
        run, picks = future.result()
        score = game_score(run)
        scores[c].append(score)
        statuses[run["status"]] += 1
        deepest[run.get("acts_cleared", 0)] += 1
        samples.extend([name, act, floor, round(score, 4)] for name, act, floor, _, explored in picks if explored)
        if done % 16 == 0 or done == len(futures):
            write_progress(phase="training", generation=model["generation"],
                           attempts=model["attempts"] + done, **batch)
    del samples[:-MAX_SAMPLES]
    fitness = [mean(values) for values in scores]
    order = sorted(range(len(candidates)), key=fitness.__getitem__, reverse=True)
    elites = [candidates[i] for i in order[:max(2, population // 3)]]
    for name, (spread, low, high, whole) in SPACE.items():
        values = [elite[name] for elite in elites]
        value = min(high, max(low, (1 - SMOOTHING) * model["mean"][name] + SMOOTHING * mean(values)))
        model["mean"][name] = round(value) if whole else round(value, 3)
        model["spread"][name] = round(max(MIN_SPREAD * spread, (1 - SMOOTHING) * model["spread"][name]
                                          + SMOOTHING * pstdev(values)), 4)
    model["learned"], table = learn_cards(samples)
    save(DIRECTORY / "card_values.json", table)
    save(DIRECTORY / "samples.json", samples)
    model["attempts"] += len(jobs)
    model["generation"] += 1
    model["outcomes"] = dict(Counter(model.get("outcomes", {})) + statuses)
    per_run = [s for values in scores for s in values]
    model["history"].append({"generation": model["generation"], "training_runs": model["attempts"],
                             "mean_fitness": round(fitness[0], 4), "best_fitness": round(fitness[order[0]], 4),
                             "run_score_sd": round(pstdev(per_run), 4),
                             "act1_clear_rate": round(sum(v for k, v in deepest.items() if k >= 1) / len(jobs), 4),
                             "card_samples": len(samples)})
    save(DIRECTORY / "model.json", model)
    print(f"Generation {model['generation']}: current weights {fitness[0]:.3f}, best candidate "
          f"{fitness[order[0]]:.3f}, Act 1 cleared in {model['history'][-1]['act1_clear_rate']:.0%} of "
          f"{len(jobs)} runs, {len(samples)} card samples", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--generations", type=int, default=1)
    # Measured noise: one full-game run's score has a standard deviation of about 0.8, so
    # 24 shared seeds per candidate keep the comparison error near 0.1 after pairing.
    parser.add_argument("--population", type=int, default=9, help="Current weights plus mirrored pairs.")
    parser.add_argument("--seeds", type=int, default=24, help="Training seeds per generation.")
    parser.add_argument("--workers", type=int, default=max(2, min(6, (os.cpu_count() or 4) - 2)))
    args = parser.parse_args()
    if min(args.generations, args.seeds, args.workers) < 1 or args.population < 4:
        parser.error("Counts must be positive and the population at least 4.")
    if not (DOTNET).is_file():
        parser.error("First run python3 simulator/setup_headless.py.")
    TRAINER_LOCK.parent.mkdir(parents=True, exist_ok=True)
    model_path = DIRECTORY / "model.json"
    with TRAINER_LOCK.open("a") as lock, ThreadPoolExecutor(max_workers=args.workers) as executor:
        if not try_lock(lock):
            parser.error("A trainer is already running.")
        defaults = {name: agent_v5.DEFAULTS[name] for name in SPACE}
        model = read_json(model_path, None) or {
            "version": 1, "policy": POLICY, "generation": 0, "attempts": 0, "mean": defaults,
            "spread": {name: spec[0] for name, spec in SPACE.items()}, "learned": {}, "outcomes": {},
            "history": []}
        for name, spec in SPACE.items():
            model["mean"].setdefault(name, defaults[name])
            model["spread"].setdefault(name, spec[0])
        samples = read_json(DIRECTORY / "samples.json", [])
        if not (CHECKPOINTS / f"{model['attempts']:08d}.json").exists():
            evaluate(executor, model, model.get("learned", {}), "starting weights")
        per_generation = args.population * args.seeds
        batch = {"batch_start": model["attempts"],
                 "batch_target": model["attempts"] + args.generations * per_generation}
        for _ in range(args.generations):
            generation(executor, model, samples, args.population, args.seeds, batch)
            evaluate(executor, model, model["learned"], f"generation {model['generation']}")
        write_progress(phase="idle", generation=model["generation"], attempts=model["attempts"],
                       batch_start=model["attempts"], batch_target=model["attempts"])


if __name__ == "__main__":
    main()
