"""Train the v6 agent: a learned, deck-aware value model for every deck-building choice.

Each generation:
1. Self-play: the current champion plays fresh seeds. 10% of its deck choices
   (card rewards, shop buys, removals) are random, so the data also shows what
   happens after choices the model would not make. At every floor the run's state
   (deck, relics, HP, gold, position) is stored with how far the run finally got.
2. Fit: a small neural network learns to predict the final score from a state,
   using the most recent runs (value_net.py).
3. Evaluate: the new network plays the 128 fixed evaluation seeds. It becomes the
   champion only if it beats the current champion on those same seeds.

Bulky data (states of every run) stays on the computer that trains, in .data/v6.
Only small files go to the shared records folder: the champion network, checkpoints,
progress and the replays of 16 evaluation runs.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
import math
import os
import pathlib
import shutil
from statistics import mean, median, stdev

import agent_v6
from compare import game_score
from full_run import RECORDS, TRAINER_LOCK, practice
from paths import CONFIG, RECORDS as RECORDS_ROOT, ROOT, try_lock, unthrottle
from setup_headless import DOTNET
from train_boss import save
import deep_net
import value_net

POLICY = "ironclad-full-v6"
DIRECTORY = RECORDS_ROOT / "v6"
CHECKPOINTS = DIRECTORY / "checkpoints"
DATA = ROOT / ".data" / "v6"
EVAL_SEEDS = [f"FULLEVAL{i:04d}" for i in range(128)]
TRACED_EVAL_SEEDS = 16
EXPLORE = 0.10
KEEP_RUNS = 12000            # most recent self-play runs used for fitting


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return default


def write_progress(**values):
    save(DIRECTORY / "progress.json", {"policy": POLICY, **values,
                                        "updated": datetime.now(timezone.utc).isoformat()})


def base_policy():
    """Combat, map and event weights come from the v5 champion."""
    champion = read_json(RECORDS_ROOT / "v5" / "champion.json", {})
    # Weights re-tuned under the v7 deck builder (tune_v7.py, since removed; see git history) and adopted after a paired test.
    override = read_json(DIRECTORY / "params_override.json", {})
    return {**champion.get("params", {}), **override}, champion.get("learned", {})


def init_worker(policy):
    """Runs once in each worker process (games run in separate processes so the planner
    is not limited to one core by Python's global interpreter lock)."""
    global base_policy_cache
    base_policy_cache = policy
    unthrottle()


_net_cache = {}


def shared(net, name):
    """Pass models to worker processes as a file path: the v7 ensemble is ~20 MB and would
    otherwise be pickled into every game task."""
    if net is None:
        return None
    path = DIRECTORY / name
    net.save(path)
    return str(path)


def resolve(net):
    if not isinstance(net, str):
        return net
    key = (net, os.path.getmtime(net))
    if key not in _net_cache:
        _net_cache.clear()
        _net_cache[key] = deep_net.load(pathlib.Path(net))
    return _net_cache[key]


def play(seed, net, explore, phase, checkpoint, persist, keep_trace=False, record=False):
    params, learned = base_policy_cache
    net = resolve(net)
    agent = agent_v6.Agent(params, learned, explore, net=net, record=record)
    run = practice(seed, 6000, policy=POLICY, decide=agent.decide, persist=persist, keep_trace=keep_trace,
                   fetch_map=True, metadata={"phase": phase, "checkpoint": checkpoint})
    return run, agent.snapshots


def floor_stats(runs):
    floors = sorted(r.get("total_floor", 0) for r in runs)
    acts = Counter(r.get("acts_cleared", 0) for r in runs)
    return {"evaluated_runs": len(runs), "mean_floor": round(mean(floors), 2),
            "worst_floor": floors[0], "p10_floor": floors[len(floors) // 10],
            "median_floor": median(floors), "best_floor": floors[-1],
            "early_deaths": sum(f < 10 for f in floors),
            "act1_clears": sum(v for k, v in acts.items() if k >= 1),
            "act2_clears": sum(v for k, v in acts.items() if k >= 2),
            "victories": sum(r["status"] == "victory" for r in runs),
            "errors": sum(r["status"] == "error" for r in runs)}


def prune_runs(keep_checkpoints):
    """Delete stored evaluation runs of older checkpoints (the checkpoint keeps the totals)."""
    for path in RECORDS.glob("*/summary.json"):
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if run.get("policy") == POLICY and run.get("checkpoint") not in keep_checkpoints:
            shutil.rmtree(path.parent, ignore_errors=True)


def evaluate(executor, net, model, label):
    write_progress(phase="evaluating", generation=model["generation"], attempts=model["attempts"],
                   batch_start=model["attempts"], batch_target=model["attempts"])
    ref = shared(net, "candidate_net.json")
    jobs = [executor.submit(play, seed, ref, 0.0, "evaluation", model["attempts"], i < TRACED_EVAL_SEEDS,
                            i < TRACED_EVAL_SEEDS) for i, seed in enumerate(EVAL_SEEDS)]
    runs = [job.result()[0] for job in jobs]
    scores = [round(game_score(run), 4) for run in runs]
    result = {"policy": POLICY, "training_runs": model["attempts"], "generation": model["generation"],
              **floor_stats(runs), "score": round(mean(scores), 4), "label": label, "seed_scores": scores,
              "fit": model.get("last_fit")}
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
        save(champion_path, {"result": result})
        if net is not None:
            net.save(DIRECTORY / "champion_net.json")
        else:
            (DIRECTORY / "champion_net.json").unlink(missing_ok=True)
        print(f"New champion at {model['attempts']} training runs (score {result['score']})", flush=True)
    champion = read_json(champion_path, {"result": {"training_runs": -1}})
    recent = sorted(int(p.stem) for p in CHECKPOINTS.glob("*.json"))[-2:]
    prune_runs(set(recent) | {champion["result"]["training_runs"]})
    return promote


def load_data():
    runs = []
    for path in sorted(DATA.glob("*.jsonl"))[-200:]:
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    runs.append(json.loads(line))
                except ValueError:
                    pass
    return runs[-KEEP_RUNS:]


def self_play(executor, net, model, runs_per_generation, batch):
    seeds = [f"V6TRAIN{model['generation']:05d}S{i:04d}" for i in range(runs_per_generation)]
    write_progress(phase="training", generation=model["generation"], attempts=model["attempts"], **batch)
    ref = shared(net, "selfplay_net.json")
    futures = [executor.submit(play, seed, ref, EXPLORE, "training", model["generation"], False, False, True)
               for seed in seeds]
    DATA.mkdir(parents=True, exist_ok=True)
    statuses, finished = Counter(), []
    with (DATA / f"gen{model['generation']:05d}.jsonl").open("w", encoding="utf-8") as out:
        for done, future in enumerate(futures, 1):
            run, snapshots = future.result()
            statuses[run["status"]] += 1
            if run["status"] == "error":
                statuses["error: " + (run.get("error") or "")[:48]] += 1
            if run["status"] in ("defeat", "victory"):
                score = round(game_score(run), 4)
                finished.append(run)
                out.write(json.dumps({"seed": run["seed"], "score": score, "snaps": snapshots}) + "\n")
            if done % 16 == 0 or done == len(futures):
                write_progress(phase="training", generation=model["generation"],
                               attempts=model["attempts"] + done, **batch)
    # Keep the data folder bounded.
    for old in sorted(DATA.glob("*.jsonl"))[:-200]:
        old.unlink()
    model["attempts"] += len(seeds)
    return finished, statuses


def fit(model):
    runs = load_data()
    snaps, scores, groups = [], [], []
    for i, run in enumerate(runs):
        for snap in run["snaps"]:
            snaps.append(snap)
            scores.append(run["score"])
            groups.append(i)
    write_progress(phase="fitting", generation=model["generation"], attempts=model["attempts"],
                   batch_start=model["attempts"], batch_target=model["attempts"])
    if CONFIG.get("v6_net", "deep") == "deep":
        # v7 value model: GPU-trained ensemble of 2-layer networks, scored pessimistically.
        net, report = deep_net.train(snaps, scores, groups, hidden=256, members=5, epochs=8, lr=2e-4,
                                     weight_decay=5e-2, log=lambda line: print(line, flush=True))
    else:
        net, report = value_net.train(snaps, scores, groups, hidden=32, epochs=20,
                                      log=lambda line: print(line, flush=True))
    report["runs"] = len(runs)
    model["last_fit"] = report
    print("Fit", json.dumps(report), flush=True)
    return net


def main():
    global base_policy_cache
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--generations", type=int, default=1)
    # About 1000 runs give ~25,000 states per generation; the fit uses the latest 12,000 runs.
    parser.add_argument("--runs", type=int, default=1000, help="Self-play runs per generation.")
    # Each game runner waits on the planner about half the time, so more runners than cores keeps
    # the CPU busy. Override with "workers" in config.json or SPIRE_WORKERS.
    default_workers = int(os.environ.get("SPIRE_WORKERS") or CONFIG.get("workers")
                          or max(2, (os.cpu_count() or 4) - 1))
    parser.add_argument("--workers", type=int, default=default_workers)
    args = parser.parse_args()
    if not DOTNET.is_file():
        parser.error("First run python3 simulator/setup_headless.py.")
    base_policy_cache = base_policy()
    TRAINER_LOCK.parent.mkdir(parents=True, exist_ok=True)
    model_path = DIRECTORY / "model.json"
    with TRAINER_LOCK.open("a") as lock, ProcessPoolExecutor(max_workers=args.workers, initializer=init_worker,
                                                       initargs=(base_policy_cache,)) as executor:
        if not try_lock(lock):
            parser.error("A trainer is already running.")
        model = read_json(model_path, None) or {"version": 1, "policy": POLICY, "generation": 0,
                                                 "attempts": 0, "history": []}
        champion_net = DIRECTORY / "champion_net.json"
        net = deep_net.load(champion_net) if champion_net.exists() else None
        if not (CHECKPOINTS / f"{model['attempts']:08d}.json").exists():
            evaluate(executor, net, model, "v5 deck building" if net is None else "champion")
        batch = {"batch_start": model["attempts"], "batch_target": model["attempts"] + args.generations * args.runs}
        for _ in range(args.generations):
            finished, statuses = self_play(executor, net, model, args.runs, batch)
            candidate = fit(model)
            model["generation"] += 1
            model["history"].append({"generation": model["generation"], "training_runs": model["attempts"],
                                     "self_play": floor_stats(finished) if finished else {},
                                     "statuses": dict(statuses), "fit": model["last_fit"]})
            save(model_path, model)
            if evaluate(executor, candidate, model, f"generation {model['generation']}"):
                net = candidate
            save(model_path, model)
        write_progress(phase="idle", generation=model["generation"], attempts=model["attempts"],
                       batch_start=model["attempts"], batch_target=model["attempts"])


base_policy_cache = ({}, {})

if __name__ == "__main__":
    main()
