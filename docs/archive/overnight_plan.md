# Overnight plan, Dec 15 (Henry going to sleep: "if training ends before I wake up, can't you move on without OSC?")
**Answer: yes, nothing overnight needs OSC.** OSC is GPU-only and optional (v11_prep.md). v11 starts on the ROG's RTX 4060 (distillation of a 4.7M net takes 15-40 GPU-hours there; actors were always ROG/Mac anyway).

## Queue (ROG and Mac stay busy; each item has a grade, a time box and a fallback; do not wait for a human)
1. **Reranker round 2** (PLANNING_LOG entry 24): label test-retest on 300 pairs (correlation of differences > 0.5 or add rollouts), mean of K rollouts with shared shuffles, pairs only if spread > 2 SE, regret term added to the loss (Apotheosis finding), cap 1.0, L2, margin before overriding. Grade: held-out HP lost down >= 0.3 on 700+ pairs. Time box 4 h. Fail -> stop the reranker, planner stays the combat player, go to 2.
2. **Elite readiness gate 4a, then route scorer 4b** (route_scorer.md; 512 seeds each; quiet runner). Each is a keep/revert at +0.06 score, 512 seeds. Time box 6 h each.
3. **0.115.0 migration** at the next clean boundary (no job mid-run): Steps 1-2 of build_migration.md (runner rebuild, fast-runner equivalence, determinism, books re-extracted, bench rebuilt, 512-seed re-baseline, audit). The 0.115.0 copy is already at C:\SpireNet\game_beta. Never mix builds in one result file.
4. **Game book and monster book** extraction and engine verification (low CPU; may run beside quiet jobs only if the load stamp stays under the worker cap).
5. **Mac:** wiki cross-checks (elites, hallway, cards, relics), Codex scenario extraction for human fights; its data stays in a separate pool until the bench diff passes.
Idle rule: if anything finishes early, take the next item; if all blocked, run 512-seed evaluations of the current champion on the new build as the reference.

## If v10 wraps up overnight: start v11 on the ROG, no OSC
v10 counts as wrapped when items 1-3 are graded. Then, in order, each with a gate:
1. **Student net** (AD 6x256, 4.7M; forward/backward test; params and speed table).
2. **BC data:** (a) planner combat decisions from the archive, with regret-weighted soft targets, pile features; (b) Spire Codex top-player macro decisions (70%+ players, cohort files in docs/data); build once, shard files.
3. **BC training** with a regret term plus KL, held-out fights and held-out runs. Gate D2: combat parity (planner vs net HP lost within +1.0 HP on the held-out bench, same bar as v10) and macro agreement reported separately (not a gate: top-1 agreement misled us before).
4. **PPO with failure-driven restarts** from saves of deaths, practice fights at the Act 2 killers (fight gym), GAE with separate lambdas for combat and non-combat, HL-Gauss value; planner kept as a rollout opponent/baseline in every eval. Stop rule: <1 point score gain over 9 h, or the turning-point rule.
5. Every result is stamped with build and dll SHA; efficiency report per version (build time, training time, gain per hour).
If the BC student fails D2 twice, stay on the planner for combat and train only the macro heads (deck, route, rest, elite readiness) from Codex plus failure-driven labels.

## Guard rails
Quiet-runner rule; audit gate before any training; log check for bugs before each training start (Henry's rule); no outside posting; no author contact; no game files to OSC.

## Update (Henry, Dec 15 04:44Z): OSC frozen until he is back
**Nothing runs on OSC until Henry returns: no job, no upload, no login.** v11 starts on the ROG and Mac only. The compute splits into separable steps, each runnable on its own machine: (1) data generation (ROG, Mac: planner combat labels, Codex macro shards); (2) student BC training (ROG 4060, 15-40 GPU-hours); (3) PPO actors (ROG, Mac) and learner (ROG); (4) later, optional GPU-only training cycles on OSC (osc/README.md), only after PI approval and Henry's login. Overnight v11 order, if v10 wraps: steps 1 and 2, then 3. Mac contributes data generation only (separate pool until the bench diff passes).
