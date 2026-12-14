"""Learn an Ironclad reward-choice baseline and replay held-out offers."""
import argparse
import json
import random
import math
import html
from pathlib import Path
from collections import Counter

ROOT = Path.home() / "Library/Application Support/SlayTheSpire2"
BUILD = "v0.111.1"
OUTPUT = Path(__file__).resolve().parent


def examples(run):
    for act in run["map_point_history"]:
        for floor in act:
            choices = floor["player_stats"][0].get("card_choices", [])
            if len(choices) != 3:
                continue
            cards = [item["card"]["id"] for item in choices]
            picked = [card for card, item in zip(cards, choices) if item["was_picked"]]
            if len(set(cards)) == 3 and len(picked) <= 1:
                yield cards + ["SKIP"], next(iter(picked), "SKIP")


def train(rows):
    weights = Counter()
    rng = random.Random(42)
    for _ in range(50):
        rng.shuffle(rows)
        for actions, label in rows:
            scores = [math.exp(weights[a]) for a in actions]
            total = sum(scores)
            for action, score in zip(actions, scores):
                weights[action] += 0.05 * ((label == action) - score / total)
    return weights


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history-dir", type=Path, default=ROOT)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    runs = {}
    for path in sorted(args.history_dir.rglob("*.run")):
        run = json.loads(path.read_text())
        players = run["players"]
        if run["build_id"] == BUILD and len(players) == 1 and players[0]["character"] == "CHARACTER.IRONCLAD":
            runs.setdefault(run["seed"], []).extend(examples(run))
    seeds = sorted(seed for seed in runs if runs[seed])
    if len(seeds) < 2:
        raise SystemExit("Need at least two matching seeds with three-card offers.")
    random.Random(42).shuffle(seeds)
    cut = max(1, len(seeds) // 4)
    training = [row for seed in seeds[cut:] for row in runs[seed]]
    weights = train(training)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "reward_model.json").write_text(json.dumps(dict(weights), indent=2))
    rows = []
    hits = 0
    for seed in seeds[:cut]:
        for actions, label in runs[seed]:
            guess = max(actions, key=lambda a: weights[a])
            hits += guess == label
            rows.append("<tr>" + "".join("<td>" + html.escape(value) + "</td>" for value in [seed, ", ".join(actions[:-1]), guess, label]) + "</tr>")
    summary = f"{BUILD} | {len(seeds)} seeds | {len(training)} training decisions | held-out matches {hits}/{len(rows)}"
    (args.output_dir / "reward_review.html").write_text("<meta charset=utf-8><title>Ironclad reward review</title><style>body{font:16px system-ui;margin:3em}td,th{padding:.6em;text-align:left;border-bottom:1px solid #ccc}</style><h1>Ironclad reward review</h1><p>" + summary + "</p><table><tr><th>Held-out seed<th>Recorded offer<th>Model choice<th>Recorded choice</tr>" + "".join(rows) + "</table>")
    print(summary)


if __name__ == "__main__":
    main()
