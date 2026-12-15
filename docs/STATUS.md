# Project status

Updated: 2026-12-16. **TRAINING IS PAUSED (Henry, 2026-12-16): read [RESUME.md](RESUME.md) first** (champion + stamp, what is closed, what was in progress, restart commands). Experiment log below is dated.

## Goal

An agent that beats the Act 3 boss as Ironclad (Ascension 0) in the headless
game runner, and later an app that reads the screen and recommends moves.

## Where training runs (updated 2026-12-15)

- **ROG (Windows, i7-13650HX 14C/20T, 32 GB, RTX 4060 8 GB): development and training.**
  Repo clone at `C:\Users\jiang\slay-the-spire-2-ai`; code is edited, committed and pushed there
  (`gh` signed in as Henry-cmd1). Task "SpireAI Worker" runs `simulator/v8_loop.py` (continuous loop)
  under `~/spireai_supervisor.pyw`; a power-guard task keeps lid-close = do nothing. After a reboot the
  ROG needs a login. Henry sometimes pauses it for gaming: then disable the task, do not flag a stall.
- **MacBook Air M3 (8 GB): second worker** (6 runners, ~5,500 games/h, needs lid open and AC power; see
  [MAC_WORKER.md](MAC_WORKER.md)). Results go to the `mac-results` branch. It also runs the monitor
  (`python3 dashboard/serve.py`, http://127.0.0.1:8765).
- **OSC (Ohio Supercomputer Center, Pitzer V100s): GPU training only**, from data shards; no game files
  there. Prepared, not submitted: [`osc/README.md`](../osc/README.md), [specs/osc_account.md](specs/osc_account.md).
- **Fast runner:** `sts2-fastsim` (separate private repo) serves many games per runner process
  (`FASTSIM=1`); adoption is gated on step-equality and a bench A-vs-A. Moving whole games onto it:
  [specs/build_migration.md](specs/build_migration.md).
- **GPU:** CUDA PyTorch fits on the 4060; game-time inference stays numpy in the game processes.
- **Setup of a new training PC:** install Steam and the game (run it once), Git, Python 3.12, then
  `scripts/setup_rog.ps1` (builds the runner, smoke test, registers the worker task) or
  `scripts/setup_mac_worker.sh` on a Mac. `setup_headless.py --allow-unverified` accepts a game
  assembly that differs from the verified one.
- **Results flow:** the training PC force-pushes a ~1-2 MB snapshot to the `live` branch every few
  minutes (`simulator/publish_live.py`); the monitor reads it from GitHub. Google Drive is no longer used.
- **Current model work:** v10, a learned combat net (behaviour cloning on planner choices, then paired-label
  improvement and a residual reranker). Plan: [PLAN.md](PLAN.md), [specs/reranker.md](specs/reranker.md).
  The v7/v8 self-play loop is stopped (flat at 2.128 since gen 60).
- Henry paused all training on 2026-12-16 (task 'SpireAI Worker' disabled, `records-local/v8_loop.stop` written, all ROG jobs stopped). Resume from docs/RESUME.md; never stop it unprompted otherwise.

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
- Champion: gen20, 2.113 on the gate (Act 1 92/128, Act 2 5/128). gens 21-23 did not beat it.

### Experiments on the ROG (2026-12-14, paired seeds, `simulator/ab_test.py`)

| Change | Seeds | Score A -> B | t | Result |
|---|---|---|---|---|
| Use potions when belt full / HP low (`potion_full`, `potion_low_hp`) | 192 | 2.065 -> 2.076 | +0.22 | no effect, off |
| Minion-aware targeting (`minion_aware`: focus the leader, minions leave with it) | 192 | 2.015 -> 1.946 | -1.86 | worse, off |
| CEM over 20 combat/healing/routing weights (8 x 12 x 48 games), final check | 256 | 1.940 -> 1.976 | +0.80 | not adopted |
| Learned end-of-turn combat evaluation (`combat_model`, 60k on-policy states) | 192 | 1.993 -> 1.707 | -4.87 | worse, off |
| Same, plus win-state fix | 128 | 2.088 -> 1.915 | -2.25 | worse, off |
| Same, blended 40% with the hand-tuned score | 128 | 2.057 -> 1.974 | -1.09 | worse, off |
| Same, retrained on 70k states with 25% random turns | 192 | 1.993 -> 1.618 | -5.17 | worse, off |
| More shop visits (`shop_gold` 90, `map_shop` 7) | 192 | 2.066 -> 2.035 | -0.70 | no effect |
| Trust the value net more (`trust_margin` 0) | 192 | 1.993 -> 2.033 | +0.77 | not significant |
| More pessimistic value net (`net_risk` 1.0) | 192 | 1.902 -> 1.919 | +0.38 | no effect |

Reading: the hand-tuned agent sits at a local optimum; single-knob changes are within
noise (the baseline itself moves 1.90-2.09 between 192-seed sets). The learned combat
evaluation sees only HP, block, intents and enemy HP (not hand, draw pile or powers), so it
cannot judge trade-offs the hand-tuned planner scores through its card bonuses.

Value-net fit: every setting tried (hidden 64-256, lr 2e-5 to 2e-4, weight decay 0.05-0.2)
reaches the same held-out error (~0.59 vs variance 0.82) and peaks at epoch 1-3. The limit is
label noise (whole-run outcome as the label), not the model.

### Fight replays (new capability, 2026-12-14)

The runner's `load_save` was disabled because the game renamed `SetUpSavedSinglePlayer`.
`setup_headless.py` now calls `SetUpSavedSingleplayer` by reflection. Checked with
`simulator/engine.py`: `write_continue_save` during a fight writes a pre-room checkpoint; a
fresh runner loads it in ~0.9 s, and replaying the same actions from it gives identical
states in every process (replay vs replay: 9/9 steps identical). The live game does not match
the replay (the reload draws a different encounter), so a search must play the real game
from loaded saves. `set_draw_order` can shuffle the draw pile per rollout so a search does
not peek at the real draws. This allows rollout search over whole fights (for example boss
fights only, a few policy variants x a few shuffles) and better training targets.

- `simulator/fight_report.py --seeds 128`: HP lost and deaths per fight, by act, room and
  enemy group. Biggest killers: Act 2 Ovicopter (lays eggs; 10 deaths in 20 fights, -25 HP),
  Bowlbug packs, The Obscura, Hunter Killer, Act 2 elites (-33 HP). Many Act 2 deaths start
  the fight below 15 HP: HP drains from 79% (Act 2 floor 2) to 38% (floor 6) with no rest.
  Deck stats at Act 2 entry barely differ between runs that survive to floor 8 and runs that
  die, and ~8 Strikes/Defends remain with ~255 gold unspent.
- `simulator/tune_v7.py`: CEM over 20 combat/healing/routing weights on the v7 champion,
  adopted only if a 256-seed paired check gives t > 2 (writes `records/v6/params_override.json`,
  which `train_v6.base_policy()` merges). The first run had a bug that forced `map_elite` to 0
  (log of a negative weight); fixed and restarted.


## v8 design (2026-12-14): learn combat, not more knobs

Why: every v5-v7 lever is now flat. The agent's combat is a hand-tuned one-turn planner
(`turn_planner.py`) and all the weights around it have been searched (CEM, 20 weights, t 0.8).
The value network only steers card rewards and shops and is limited by label noise (whole-run
outcome). Act 2 hallway fights drain HP every floor (79% -> 38% over Act 2 floors 2-6), so
combat play is where the ceiling is. A ceiling-raising change has to let combat decisions be
learned from data, with a model that sees what a player sees.

What v8 is (`simulator/combat_v8.py`):
1. A learned action value Q(state, action) = HP change until the fight ends (death = -30 HP
   below zero). State: HP, block, energy, piles, powers, the hand (each card hashed), the deck,
   and up to 5 enemies (identity, HP, block, intent type and damage, powers). Action: which card,
   its cost, type, damage to the chosen target, block, and the target's state; or end turn.
   Network: 2 x 512 state layers, then 512/256 action layers, trained on the RTX 4060.
2. Data: games played by the champion with 12% random plays (so alternatives get labelled),
   half the combat decisions kept, labelled with the fight's outcome. ~90 decisions per game.
3. Play: the planner's score plus `q_weight` x Q (both in HP units). `q_weight` large = Q
   decides; small = Q breaks the planner's near-ties. Gate: paired A/B on fresh seeds.
4. Iterate (policy iteration): collect again with the Q policy on, refit on all rounds, re-gate.
   Each round is ~3,000 games (~20 min at half the CPU) and a ~5 minute GPU fit.
5. Later: use save replays (`fight_search.py`) as an improvement operator on close
   decisions (expert iteration): replace Monte Carlo labels with rollout values where the
   network is unsure. Rollouts cost ~2 s each, so they are for targeted labels, not for play.

Not chosen: full AlphaZero/MCTS at play time (a rollout costs ~2 s through a fresh runner, so
a searched game takes ~6 minutes; fine for labels, too slow for play or self-play volume), and
a bigger run-outcome value network (its error is the same at 64 or 256 units; the labels are
the limit, not capacity).

| Version | Combat | Ceiling seen (128-192 paired seeds) |
|---|---|---|
| v5/v6 | hand-tuned planner, tuned weights | 1.86 |
| v7 | + deep ensemble for cards and shops | 2.11-2.12 (Act 1 72%, Act 2 4%) |
| v8 round 0 | + learned Q from 3,000 exploratory games (230k decisions, fits 77% of variance) | worse: -0.14 / -0.18 / -0.06 at q_weight 1 / 3 / 0.4 |

v8 round 0 lesson: Monte Carlo labels from single trajectories teach which cards and states go
with good outcomes, not what a play causes (it agrees with the planner 49% of the time and
prefers Defend with no attack incoming). Same-state comparisons are needed: save replays
(same fight, each candidate, same shuffles) or same-seed branches.

### v8 plan after Henry's direction (2026-12-14 14:20 UTC)

Henry stopped the v6 run (57 generations without improvement). Rule from now: when a version
stops improving for a few generations, change the design; record each version's ceiling.

Two separate models, linked by a matchup evaluator:
1. **Matchup evaluator** (`simulator/matchup.py`): for a deck (cards, upgrades, HP, relics,
   potions) against an encounter (enemy identities, act, room), predict P(death) and HP lost.
   Trained on every fight of champion games (~15 per game). `deck_score(snap)` averages it over
   the encounters still possible in the act (weighted by how often each appears) plus the act
   boss. It is the shared language of the other two models.
2. **Deck model**: card picks, removals and shop buys scored by how much they improve the
   matchup against what is ahead (low-noise per-fight labels) instead of only the whole-run
   value network (noisy). Fed with **per-seed search** (`simulator/seed_search.py`, Henry's
   idea): replay one seed with every option at each card reward (the game is deterministic per
   seed and action sequence, checked), keep the best, so each seed gives same-seed comparisons
   and a measured ceiling for "better picks alone".
3. **Play model**: per-encounter play styles. Fights are replayed from saves with several
   styles (aggressive, defensive, scaling, burst, potions early); a fight lost with every style
   is a deck problem, a fight one style wins is a playing problem. The best style per
   encounter becomes the default for that monster.
4. **Map reading** (Henry, 14:22): path choice by projection: fights, elites, card rewards,
   shops, rests and events on each path, the HP each fight costs (from the matchup model) and
   how much the deck can improve before the boss; pick the path with the best projected boss
   matchup.

### Continuous loop (from 2026-12-14 14:25 UTC)

The "SpireAI Worker" task now runs `simulator/v8_loop.py` (via `~/spireai_supervisor.pyw`)
instead of the job-driven v6 worker, so training never idles. Each cycle: one self-play
generation with a GPU value fit and the champion gate, per-seed deck search on 24 fresh seeds,
600 games of matchup data, a GPU matchup fit. Everything is mirrored to Drive. Stop it with
`records-local/v8_loop.stop`.

### Rule and idea queue (Henry, 14:24 UTC)

A version that does not improve at its gate within a few cycles is replaced by a fundamental
change, not trained longer. Ideas in flight or queued, highest expected ceiling first:
1. Matchup evaluator plus a deck model driven by it (in flight).
2. Fight gym: saved states of the hardest fights (Ovicopter, Bowlbug packs, Obscura, bosses).
   The combat model learns from paired rollouts there (same save, same shuffles, different
   play), which gives causal action values. This fixes v8 round 0's failure mode.
3. Per-encounter play styles from fight replays (deck problem vs play problem).
4. Map projection: paths scored by projected HP at the boss and the projected deck matchup
   (fights, rewards, shops, rests ahead; rest vs upgrade treated as an investment).
5. A population of combat styles with a matchup-based selector.
6. Relic and potion synergy features in the matchup evaluator.

Thinner decks (Henry's suggestion), 192 paired seeds each:

| Change | Score A -> B | t |
|---|---|---|
| Skip more card rewards (`skip_margin` 0.03) | 1.983 -> 1.963 | -0.53 |
| Remove more at shops (`remove_bonus` 0.05) | 2.002 -> 1.971 | -0.92 |
| Both, plus the pick bar rising faster with deck size (`pick_bar_growth` 0.3) | 1.967 -> 2.025 | +1.21 |
| Pick bar growth alone (256 seeds) | 2.129 -> 2.119 | -0.33 |

No part helps alone; only the combination looks positive, and at t 1.21 it may be noise
(192 seeds cannot see changes under ~0.1, docs/RESEARCH.md). It gets a 512-seed check before
adoption. From now on each unproven change is gated alone.

## Runner bug: free Act 2 boss kills (fixed 2026-12-14)

Henry spotted that the best games beat the Act 2 boss without playing a card. The boss was
always Kaiser Crab. Its Crusher part calls two Godot members the headless stubs lacked
(`CanvasItem.SetVisible`, `Vector2I.One`), so the fight failed to start and the runner went
straight to the boss reward. Every Kaiser Crab run got a free Act 2 boss kill (one of the
three Act 2 bosses). Every Act 2 boss count, every Act 3 score and the best replays before
commit c53901e are inflated; relative A/B results are less affected because both arms got the
same free kills. Fixes: the stubs are added in `setup_headless.py`; `full_run.py` now raises
"fight skipped" for a fight room that reaches its reward without a fight; `ab_test.py` drops
pairs where either arm errored and reports error counts. Also a stopgap for a runner timing
race under full load (found by the optimization thread): bounded waits for background game steps
are 5x longer. The champion and gates are re-measured on the fixed runner from here on.

## Runner reliability findings (2026-12-15, from the first audit, docs/AUDIT.md)

1. **Event options (determinism).** Playing the same seed twice with the same actions diverges at
   some event options (21 of 107 tested; list in `docs/data/replay_unsafe_events.json`, e.g. Self-Help
   Book, Sapphire Seed, Wood Carvings, Field of Man-Sized Holes). Sometimes the card prompt is skipped
   altogether. `replay_safe` avoids these options in Rewind, Summit and seed search. Even with the list
   on, about 4 of 8 long replay pairs still diverge somewhere, so whole-game replay is not exact: Summit and
   Rewind work from saved pre-room checkpoints and verify every hop (3 replays, 5 for boss hops).
   Fights replayed from saves stay exact (bench A vs A = 0).
2. **CPU overload (timing race).** With more runner processes than CPU threads the runner returns
   half-finished states: stuck games rise to about 3%, and boss or elite fights can be cut short with no
   HP lost. Guards: `full_run.py` raises "fight skipped" for a fight that ends within 2 decisions; every
   game records `runner_stamp` (build) and a `load_start/load_end` stamp (CPU, runner count); background
   workers are capped at 10 + 8. Gates and boss numbers run at the cap. The earlier 2 Act 2 boss clears
   in 496 games and Summit's first Act 3 states are suspect.
3. **Event wait patch.** `setup_headless.py` waits until an event option's action queue is quiet before
   returning (stuck games 2.1% -> 0.0% on a quiet machine).
4. **Bench coverage.** True encounters from the assemblies (`docs/data/encounters.json`): hallway/elite/boss
   Act 1 Overgrowth 15/3/3, Underdocks 14/3/3, Act 2 Hive 14/3/3, Act 3 Glory 12/3/3. Quota collection
   (`gym.py saves2`: 60 elite/boss, 40 Act 2-3 hallway, 30 Act 1 hallway) went from 39 to 122
   encounters; 30 are still below quota.
5. **Combat net.** The imitation net of the planner reached 87.4% top-1 on held-out decisions (target 85%).

## v9 progress (Survive Act 2, docs/PLAN.md)

| Step | Change | Result | Decision |
|---|---|---|---|
| 1 | Strike-first removal at every affordable shop (`strike_first_removal`) | 512 seeds: 2.072 -> 2.000, t -2.26; Act 1 clears 354 -> 339, Act 2 22 -> 19 | Rejected: forced removal costs gold the deck model spends better |
| 0 | Thinner-deck combo (skip 0.03, remove bonus 0.05, pick bar growth 0.3) | 512 seeds: 1.950 -> 1.961, t 0.38 | Rejected: the 192-seed +0.058 was noise |
| 2 | Rewind Doctor (`rewind.py`) on 1,000 seeds | running (~10 h with 12 workers beside the loop) | cause report next |

Per-seed deck search (240 seeds, 144 Act 2 deaths searched, 8 rewards each, greedy): 2.485 -> 2.827 (+0.34); 28 seeds gain half an act or more. 129 picks changed: 39 to SKIP, 90 to a different card; only 6 turned a skip into a pick. Upper bound for better card picks alone (it sees the future), and it says the champion skips too little.

Fight bench A vs A: 862 valid fight pairs of 1,200 (2 shuffles x 600 fights), difference exactly 0 HP and 0 deaths (230 each), so bench results are fully deterministic and any difference is the change. Mean HP lost 28.1 per hard fight; 27% of bench fights end in death.

Side results: matchup evaluator fitted on 44,859 fights (death Brier 0.033 vs 0.080 baseline;
HP-loss error 65 vs variance 189). Fast runner (sts2-fastsim) is 3.5x faster per game but its
warm process diverges from step 0 of the second game, so it is not used yet. Self-play now logs
25% of planner combat decisions to `.data/bc/` and `combat_bc.py` fits an imitation net on the
GPU each loop cycle (v10 groundwork; target 85% top-1).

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

## Efficiency (per version; rule in PLAN.md Cadence 7-9)

| Version | Build time | Training hours (wall) | CPU/GPU hours | Score start -> end | Gain per training hour | Gain per hour, last 25% | Stopped because |
|---|---|---|---|---|---|---|---|
| v7 (champion) | n/a | n/a | n/a | n/a | n/a | n/a | fill in from the log |
| v8 | | | | | | | |
| v9 | | | | | | | |
| v10 combat imitation net v1/v2 (+ pile features, DAgger round 1) | about 6 h | about 3 h (collect 1 h, fits 10 min GPU, benches) | ROG 18 workers, 4060 for fits | planner 18.9 HP lost/fight -> net 24.9 (v1), 21.1 -> 23.2 (v2 held-out) | negative (does not reach planner parity: +2.0 HP, 175 vs 153 deaths) | n/a | parity gate failed twice; planner stays the combat player |
| v10 residual reranker (rounds 1-2) | about 4 h code | about 5.5 h (labels 60 + 130 min, test-retest 44 min, fits 15 min, benches 4 x 25 min) | ROG 18 workers + 4060 | held-out HP lost vs planner: +2.2 (round 1, regularised refit +2.2), -0.22 (round 2, t -1.1) | about 0 | n/a | missed -0.3 HP grade twice; labels were noisy (retest corr 0.77 with 3 draws, single-draw round 1 was worse) |
| v10 gate 4a elite readiness (8 arms, 512 seeds) | about 1 h | about 2.5 h (8 x 28 min) | ROG 18 workers | 2.24 -> best arm 2.226 (-0.016) | negative | n/a | monotone: fighting more elites lowers score; avoid_elites kept |
| v10 gate 4b route scorer (3 of 7 arms, 512 seeds) | about 1 h | about 1.5 h | ROG 18 workers | 2.247 -> 2.273 (+0.026, t 0.64) | within noise | n/a | not adopted (needs t>2 or a gain in boss-entry HP and Act 2 deaths); sweep stopped to free the machine |
| v10 runner stall fix | 2.5 h | n/a | 1 worker | runner errors 3.9% (Mac) -> 0.8% of games | n/a | n/a | 3 causes found; Seeker Strike second prompt still open |
