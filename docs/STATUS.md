# Project status

Updated: 2026-12-14 (UTC). Read this first when picking the work back up.

## Goal

An agent that beats the Act 3 boss as Ironclad (Ascension 0) in the headless
game runner, and later an app that reads the screen and recommends moves.

## Where training runs

- **ROG (Windows, compute only):** `simulator/worker.py` runs under a supervisor.
  It watches `jobs/` in the shared Drive folder, pulls the latest code from GitHub
  before each generation, installs `requirements.txt`, and rebuilds the runner when
  `setup_headless.py` changes. The trainer reads and writes only the ROG's own disk
  (`records-local/`). A separate mirror step copies results to Drive every 30 s, and
  its errors never stop training.
- **Mac (monitor and control):** `config.json` points `records` at the Drive mirror
  folder (`~/My Drive (…)/My Drive/SpireAI/records`, the nested one) with
  `"compute": "remote"`. `python3 dashboard/serve.py` serves http://127.0.0.1:8765.
  Start training drops a job file. The Drive sync line turns red when the ROG
  heartbeat is more than 2 min old or copies have failed for more than 5 min.
- Henry wants training continuous. Never stop it unprompted.

## Models

| Version | State | Best result (128 fixed seeds) |
|---|---|---|
| v5 | champion for combat, map and events | score 1.71, average floor 20/51, Act 1 boss beaten in 68/128 runs, Act 2 boss in 1 |
| v6 | training on the ROG | deck building by a value network; must beat v5 head to head before it is used |

Each version's ceiling and how the next version raises it are listed in
`simulator/model_notes.json`, which the monitor also shows.

## Findings so far (v6)

- A value network fitted on about 600 runs of final scores makes worse deck
  choices than v5's hand-tuned rules: about -0.3 to -0.6 score in paired tests. The
  final score is a noisy label, and taking the argmax over options exploits the
  network's errors.
- Fixes so far: v6 overrides v5's choice only when the network expects at least 0.03
  more score, and the feature scale is floored so rare cards do not explode the
  input. More data (about 1000 runs per generation on the ROG) is the main lever.
- Ablation by decision type (96 paired seeds, network fitted on 622 runs, trust
  margin 0.03, everything else v5):

  | Network used for | Paired score change vs v5 | t |
  |---|---|---|
  | card rewards only | +0.139 | 1.68 |
  | shop only | +0.045 | 0.62 |
  | rest sites only | -0.286 | -3.94 |
  | upgrade/remove screens only | -0.026 | -0.38 |

  Rest sites cause the losses: the network undervalues healing, smiths too often
  and dies. Recommended: use the network for card rewards and shops only, and keep
  v5's rules for resting and the upgrade/remove screens until HP is modelled better.
- The engine runner is not fully deterministic. The same seed and policy can diverge,
  for example when an event's card reward is sometimes shown and sometimes skipped,
  because of timing waits in RunSimulator.cs. Counterfactual rollouts on a fixed seed
  are therefore noisier than expected.

## Ownership

From 2026-12-14 03:49 UTC, model development happens directly on the ROG (its own
Claude thread edits code there). The Mac session keeps the monitor working and
pushes patches the ROG sends, because the ROG has no GitHub credentials.

## Next steps

1. Enable the network only for card rewards and shops (see the ablation), then tune `trust_margin`.
2. Lower the label noise: predict near-term outcomes (HP lost in the next fights,
   whether the next boss is beaten) as extra targets, or use TD(λ) targets.
3. v7: a learned combat evaluation, map choice by the value network, and card
   features from card text so rare cards generalise.
