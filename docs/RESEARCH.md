# Research and next changes

Written 2026-12-14 by the research thread, against the champion in `docs/STATUS.md`
(v7 gen20, score ~2.11, Act 1 boss ~72%, Act 2 boss ~4%). Updated after each version lands.

## 1. What others built, and what it says about us

| Project | Approach | Result | Lesson for us |
|---|---|---|---|
| **AlphaDefect** (StS2, arXiv 2611.31076) | Game's own assembly headless in .NET 9 (same as us). One 6-layer entity transformer (width 256) with separate combat / non-combat heads, PPO. **Half the engines play full runs, half play combat practice from saved states** (Act 3 boss ~52% of practice at the end). Search only at boss/elite fights. | A10 Ironclad 68% greedy, 73% with search. 1.3-6.7 B decisions per character, 5-10k decisions/s, one RTX GPU | (a) Fight practice from saves is the core of their training: it is our "fight gym". (b) Ablation: removing **engine-computed consequences** (per-card damage after modifiers, etc.) cost 8.3 points of win rate; removing card/enemy identities = 0 wins. (c) Non-combat credit = reward until the next non-combat decision with GAE (lambda 0.95), reward = +0.02 per floor + boss bonuses + 4 for a win. No HP shaping. |
| **Zero-search RL for StS2** (HalfVulpes, arXiv 2611.12088, code + mod public, GPL-2) | Same headless host, 6.6M entity transformer, PPO, no search. **Failure-driven restarts**: episodes restart from saved prefixes of runs where they were lost, weighted by uncertainty. A "second-boss practice" preset with entry-HP strata. | **A0: 80.2% win rate**; A10 Ironclad 15.6%. Restarts beat uniform restarts by +3.6 points | A learned policy with no search clears A0 most of the time. Restarting where runs die (our Act 1 boss and Act 2 floors 4-7) is the curriculum. Their released Ironclad policy (game v0.107.1) is a possible reference ceiling and teacher. |
| **StS2 bot blog, part 3** (tomokinotes) | Rule bot; built a boss-only simulator replaying mined enemy scripts, paired same deck/seed, sign test | 8 live A/B tests told nothing (p 0.47, 0.63). Simulator: 8,000 paired fights in 25 min settled a rule: boss kills 7.5% -> 8.8%, p=0.0001 | Our situation exactly: whole-run score is too coarse to see combat changes. Measure combat changes per fight, paired, by the thousand. |
| **Doron Singer's StS series** (parts 3, 11) | Learned card pickers; a combat search with a learned evaluation | Pickers that predict human picks better play *worse*; "mechanical features only" beat ID embeddings. Combat: label bugs made the evaluation worse than random (26% best-plan vs 35% random, 46% after cleaning); a fixed opening strategy beat the default in 1/4 of elite fights; averaging plans over several futures failed | Check label quality and calibration before trusting a learned evaluator. Per-encounter styles help in some fights only, so select them per encounter. |
| **sts_lightspeed / AutoClad** (StS1) | C++ re-implementation: 1M random playouts in 5 s on 16 threads; tree search; BC of a baseline agent per encounter | Speed enables search and data | Our forward model is the real game at ~0.9-2 s per reload. Search is limited by that, not by the GPU. |
| **Amber Eye** (StS1, HN discussion) | Learned from run outcomes | Strong macro, weaker micro | Run-outcome learning gives deck sense; combat needs its own signal. |
| **LOCM drafting** (arXiv 2001.01326) | Evolution of draft policy under noisy fitness, mutating only genes relevant to the current choice | Beat baselines | If deck rules stay hand-written, evolve only the weights used at that decision type. |

Main gap against the two systems that win: **they learn combat from many repeated
fights started from saved states, with a model that sees engine-computed numbers.**
Our combat is a one-turn planner with its own damage math and weights at a local optimum.

## 2. Where the ceiling is now

1. **Measurement.** Score = floor/17 + acts cleared + 3 x win. From the thinner-deck test
   (+0.058, t 1.21, 192 seeds) the paired SD is about 0.66 per seed. To get t = 2:
   +0.06 needs ~480 seeds, +0.03 needs ~1,900. Most of today's tests (192 seeds) could
   not have seen a +0.05 change, so "within noise" does not mean "no effect". The
   runner's non-determinism (event card rewards shown or skipped) adds more noise.
2. **Combat HP drain.** Act 2 HP falls 79% -> 38% over floors 2-6 and many deaths start
   below 15 HP. Ovicopter alone: 10 deaths in 20 fights. This is a playing problem
   before it is a deck problem (deck stats at Act 2 entry barely differ between
   survivors and deaths).
3. **Planner fidelity.** `turn_planner.py` estimates damage, block and fight length with
   its own formulas and a fixed power table. Its predictions have never been compared
   with what the engine does. AlphaDefect's 8-point ablation suggests exact numbers matter.
4. **Learned combat failed for a known reason.** v8 round 0 used one trajectory per
   label, so it learned correlation (Defend with no attack incoming). Same-state
   comparisons fix that.
5. **Deck model label noise.** Whole-run outcome labels: held-out error 0.59 vs variance
   0.82 at every network size. Labels are the limit.

## 3. Ranked next changes

Cost is for the Windows host (i7-13650HX 14C/20T, 32 GB, RTX 4060 8 GB) at the current ~4.3 games/s.
"One at a time": each item is gated alone against the champion before the next goes on.

| # | Change | Expected impact | Cost | Test in isolation |
|---|---|---|---|---|
| 1 | **Fight bench + bigger gates (instrument first).** Save ~600 pre-fight checkpoints from champion games, stratified: Act 1 boss, Act 2 hallway killers (Ovicopter, Bowlbug packs, Obscura, Hunter Killer), Act 2 elites and boss, some Act 3. Metric: death rate and HP lost, each fight played by A and B with the same 4 draw shuffles. Gate combat changes here first, then confirm with a 512-seed run (not 192). Also log the planner's predicted vs actual HP loss per turn. | None by itself; turns "noise" into decisions and makes every later item 5-10x cheaper to judge | ~1 day of code. ~600 x 2 x 4 x ~2 s / 20 workers = ~8 min per comparison | Run A vs A: the bench must show no difference and a tight interval (e.g. +-1 HP per fight) |
| 2 | **Fight gym with paired labels for combat (v8 round 1).** On the bench states, play each candidate first action (or each style) with the same shuffles, then the champion to the end; label = HP difference. Train Q on these same-state differences; start from BC of the planner so it ties first. | High. This is the AlphaDefect/HalfVulpes signal (repeated fights from saves). Act 2 hallway HP is where the score is | ~2 days. Labels: ~2 s per rollout, ~20 rollouts per decision -> ~3,000 labelled decisions per hour on 20 workers | Bench (item 1): HP lost per fight on the killer encounters, then 512-seed gate |
| 3 | **Engine-exact consequences for the planner.** Feed the planner the engine's numbers where the engine already computes them (card damage after Strength/Vulnerable/Weak, block after Dexterity/Frail, multi-hit, intent damage), or step the engine within a turn if an in-process clone is possible. | Medium-high: AlphaDefect -8.3 points without these features. Fixes systematic misreads behind the Act 2 drain | 0.5-2 days, mostly C#/runner. Free at play time if read from state | Calibration first (predicted vs actual damage within +-3, target >90% like tomokinotes), then bench |
| 4 | **Per-encounter style selector.** Using the bench, play every encounter with the 5 styles already in `fight_search.VARIANTS`; keep the best style per encounter (and per entry-HP band) where it wins by a clear margin. Lost with every style = deck problem, tag for the matchup model. | Medium, cheap. Doron: a fixed strategy beat the default in 1/4 of elite fights. The maintainer's "strategy depends on the monster" | ~0.5 day, ~1 hour of CPU | Bench per encounter, then 512 seeds |
| 5 | **Deck model with segment credit.** Replace the whole-run label with the AlphaDefect-style return: reward until the next non-combat decision (+0.02 per floor, boss bonuses), GAE lambda 0.95, value bootstrap. Add the matchup score as input. Use `seed_search.py` same-seed picks as extra paired labels. | Medium. Attacks the label-noise ceiling directly | ~1 day, existing data and GPU fit | Value-net held-out error vs today's 0.59; then card-reward-only A/B at 512 seeds |
| 6 | **Matchup evaluator checks (in flight).** Use engine-computed card numbers (damage/block per energy, scaling) next to IDs; check calibration on held-out fights by encounter before it drives picks; condition on entry HP. | Enables 5, 7 and the map model | Small | Brier score / HP-loss error on held-out fights; known bad matchups (Ovicopter) rank at the bottom |
| 7 | **HP economy on the map.** Path choice by projected HP at the boss using the matchup HP cost per fight (the maintainer's map projection), resting treated as investment. | Medium for Act 2: deaths start below 15 HP | ~1 day once 6 works | 512 seeds; report HP at Act 2 floor 6 as the primary metric |
| 8 | **Thinner-deck policy confirmation.** Rerun the combined setting at 512 seeds. | +0.03 to +0.06 | ~1 hour | Already defined |
| 9 | **v9: learned whole-run policy (BC -> PPO) with failure-driven restarts.** Entity-set encoder, small transformer (2-4 layers, width 128-256), BC warm start from the champion, then PPO; half the workers on fight practice from bench saves, half on full runs restarted where the champion dies. Needs batched GPU inference (one server process feeding the 48 game workers) instead of numpy per process. | Highest long-term: both published A0 systems (80%) are this design. Plausibly the path to the Act 3 boss | 1-2 weeks of build. At ~1-2k decisions/s the Windows host does ~100-170 M decisions/day; published systems used 1-7 B, so expect weeks of training, which fits "never idle" | First milestone: BC policy ties the champion on 512 seeds; then PPO must beat it on the bench |
| 10 | **Reference ceiling from HalfVulpes' released Ironclad policy.** If it can run against our game build (they target v0.107.1), measure it on our 128 gate seeds. | Tells us how far the champion is from a working learned agent; could be a BC teacher (GPL-2) | ~0.5 day to try | Gate seeds only |

### What to stop doing

- Single-knob tuning of the planner at 192 seeds: the effects we can still find there are
  below what 192 seeds can show.
- Monte Carlo labels from one trajectory for combat (v8 round 0) or argmax over a noisy
  whole-run value network.
- Averaging plans over several futures (Doron: it moves losses around).
- Imitating human picks (Doron: better prediction, worse play).

## 4. Recommended order

Build 1 now (it makes everything else cheap to judge), then 3's calibration check, then 2.
Run 4 and 8 on idle CPU while 2 is being built. Keep 5 and 6 going in the loop. Start the
batched-inference piece of 9 in parallel, since 2's network can become 9's combat head.

## Sources

- AlphaDefect: https://arxiv.org/html/2611.31076v1
- Zero-Search RL for StS2: https://arxiv.org/abs/2611.12088 , https://github.com/HalfVulpes/sts2ai , https://github.com/HalfVulpes/sts2ai-mod
- StS2 boss simulator blog: https://tomokinotes.pages.dev/en/blog/sts2-bot-03-boss-simulator/
- Doron Singer: https://dev.to/doronsinger/part-3-good-models-finish-last-2n6a , https://dev.to/doronsinger/part-11-pick-your-battles-d3p
- sts_lightspeed: https://gh.r-mj.com/JonJac/sts_lightspeed ; AutoClad: https://github.com/benmuth/AutoClad
- Amber Eye discussion: https://news.ycombinator.com/item?id=50733552
- LOCM drafting: https://arxiv.org/abs/2001.01326v2
- Other StS2 RL projects: https://github.com/vvsuby/sts2-rl-agent , https://github.com/zhiyue/sts2-rl-agent
