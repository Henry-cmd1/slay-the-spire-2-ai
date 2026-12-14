# Project status

Updated: 2026-12-14 04:20 UTC by the ROG thread. Read this first when picking the work back up.

## Goal

An agent that beats the Act 3 boss as Ironclad (Ascension 0) in the headless
game runner, and later an app that reads the screen and recommends moves.

## Where training runs

- **ROG (Windows, i7-13650HX 14C/20T, 32 GB, RTX 4060 8 GB): development and training.**
  Code is edited, committed and pushed on the ROG (`gh` is signed in as Henry-cmd1).
  `simulator/worker.py` runs under `~/spireai_supervisor.pyw` (task "SpireAI Worker",
  `conhost --headless`, `--no-pull`), picks up job files from the shared Drive folder,
  and starts `train_v6.py --generations 1` per generation, so code changes on the ROG
  take effect at the next generation. Training writes to `records-local/` and a mirror
  step copies results to Drive every 30 s.
- **Speed:** games run in a process pool (`workers` in config.json, 48). Windows 11
  throttles windowless processes (EcoQoS); `paths.unthrottle()` opts runners and pool
  workers out. About 4.3 games/s in quiet mode (was ~1).
- **Noise and power (Henry's rule): fans below 3000 RPM.** GHelper stays running in
  Silent mode with a capped fan curve and a 45 W limit. Task "SpireAI Power Guard"
  keeps lid-close = do nothing and no sleep on AC, and keeps the "SpireAI Max" plan.
  Never switch GHelper to Turbo.
- **GPU:** CUDA PyTorch fits the v7 value model on the 4060 in each generation's fit
  phase. Game-time inference stays numpy in the game processes.
- **Mac:** only shows results (monitor at http://127.0.0.1:8765, reading the Drive mirror).
- Henry wants training continuous. Never stop it unprompted.

## Models

| Version | State | Best result (128 fixed seeds) |
|---|---|---|
| v5 | champion for combat, map and events | score 1.71, average floor 20/51, Act 1 boss beaten in 68/128 runs, Act 2 boss in 1 |
| v7 | champion, gen 3 (2026-12-14) | score 2.10, average floor 22.9, Act 1 boss 92/128, Act 2 boss 5/128 |
| v6 | retired | best score 1.86, Act 1 boss 77/128 |
| v6 (old row) | | deck building by a value network; must beat v5 head to head before it is used |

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

## v7 (in progress, 2026-12-14)

- `simulator/deep_net.py`: ensemble of 5 networks (two 256-unit layers plus a linear
  part), bootstrap over runs, trained on the GPU, scored as mean - 0.5 x spread so the
  argmax cannot exploit one member's error. Held-out error 0.51 vs ~0.71 for the v6
  single network on the same 1,500 self-play runs (variance 0.78).
- `train_v6.py` uses it when config `v6_net` is "deep" (default); the champion gate on
  the 128 fixed seeds still decides whether it plays.
- Done: network used for card rewards and shops only (`net_rest`, `net_card_select` = 0).

## Next steps

0. (04:25 UTC handoff) Deaths cluster at the Act 1 boss (~26%) and Act 2 floors 4-7 (~33%);
   many runs carry 2-3 unused potions. `agent_v5.py` has new params `potion_full` and
   `potion_low_hp` (off by default). Test them with
   `python simulator/ab_test.py --seeds 192 --b '{"potion_full": 1, "potion_low_hp": 0.4}'`
   (the first run printed no result; rerun without piping). Fans: GHelper Silent, curve top 51%
   (~3500 RPM, Henry's cap), 55 W CPU limit.

1. Watch whether the v7 ensemble beats the champion at the gate; tune `risk` and `trust_margin`.
2. Lower the label noise: predict near-term outcomes (HP lost in the next fights,
   whether the next boss is beaten) as extra targets, or use TD(λ) targets.
3. v7: a learned combat evaluation, map choice by the value network, and card
   features from card text so rare cards generalise.
