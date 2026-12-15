# v10 full evaluation (run when v10 is graded; Windows host with Mac pool as extra seeds; quiet runner; stamped build, runner, dll SHA)
Purpose: one complete picture of the v10 champion, used to shape v11 (the maintainer, Dec 15: "full evaluation on v10 once it is done, use it to guide v11").
1. **Whole-game gate, 512 fresh seeds** (not used for tuning), fast runner and, for the first run, 128 paired seeds on the standard runner: win rate by act boundary (Act 1 boss, Act 2 boss, Act 3 boss, Summit states), score, mean floor reached, with paired SD and 95% intervals.
2. **Death chance per visit by act x room type** (standing metric): hallway, elite, boss, event, per act; compare with human cohort (Act 2 hallway: ours 16.2%, average human 2.6%, saenn 0.14%).
3. **HP economy:** HP lost per fight by encounter on the bench (all quota encounters, 118+ saved), planner vs the v10 champion; the worst-5 encounters; HP at rest sites; rest decisions (heal vs smith) vs the Codex answers (smith above 40% HP in Acts 1-2).
4. **Deck quality:** deck size at Act boundaries, removals, skips (human top: 14.7/36.4/48.7% skip), upgrades per act (human ~3), elites per act (human 2.6/2.5/2.0).
5. **Decision-level diagnostics:** 4a readiness gate hit rate, route scorer vs greedy on paired seeds, reranker (or planner) regret on held-out pairs, fights where the planner's top choice lost more than 10 HP vs best alternative.
6. **Failure catalogue:** all deaths of the 512 games with the Rewind Doctor cause label (earliest preventable decision); histogram by cause: combat misplay, HP budget, deck, path, elite, event.
7. **Efficiency table** (docs/STATUS.md): build time, training time, score gain per training hour for each v10 component.
8. **Audit run** (12 checks) and log scan for bugs before v11 training starts.
Outputs: `docs/reports/v10_full_eval.md` plus raw JSON in `docs/data/`. Decision use: the largest cause bucket in 6 and the biggest gap in 2 set the first v11 targets; if combat misplay is under 30% of deaths, v11 starts with macro heads, else with combat distillation.

## Part 0: reconcile the Mac and Windows host champion numbers (Dec 15 08:10Z)
Mac: 512 fresh seeds MEV0000-0511, standard runner, 492 valid (20 runner errors), score 1.970 (95% CI 1.896-2.044), Act 1 boss 67.1%, no wins; Windows host reference: score 2.118 and about 73-74% Act 1 clear on its 512 seeds. The unpaired gap (-0.15) is about 1.5 standard errors (SD per game about 1.5, SE about 0.07 each), so it is **not yet evidence of a machine effect**: different seeds alone can produce it (paired SD 0.66 per seed vs unpaired much larger). Checks, in order:
1. **Same seeds, both machines:** run the Windows host champion on MEV0000-0511 (or the Mac on the Windows host's seed set); the paired difference decides (SE about 0.03 at 512 pairs).
2. **Runner errors:** the 20 failed games (3.9%): list seeds, check whether they are late-game (survivor bias, errors drop deep runs) or random; rerun them.
3. **Load/quiet-runner:** compare `load_stamp` and `runner_stamp`; 6 runners on an 8 GB M3 may cut boss fights short (the known artifact); rerun 100 games with 3 runners.
4. **Champion identity:** same net hash, same elite-avoid rule, same code commit; same dll caveat (platform hashes differ: Windows host 3fb1fa1b, Mac 0dba5816); bench_dump already matched 76/76 on saved fights, so a whole-game gap would come from event-page handling or load, not fight engines.
5. **Runner:** Mac used the standard runner, Windows host's baseline used the standard runner before the switch; the fast runner has its own baseline row.
Decision: if paired difference is within 2 SE, pool the two machines' games; if not, keep separate rows and find the cause before pooling.

### Part 0 update (08:16Z, docs/data/experiments/mac/mac_eval512_errors.md)
- Load is excluded: 3 vs 6 runners gave 96 of 100 identical games, means 2.066 vs 2.096. Whole games are not fully bit-repeatable (2 of 20 diverged), consistent with the event-page race.
- The 20 runner errors are one deterministic combat stall, 17 of 20 on **Decimillipede**, sent to the Windows host to fix. Those games are dropped from the 1.970, so the mean is conditioned on not meeting that fight: **score the errors as censored games at the floor reached (a lower bound), report the mean both ways**, and check whether the Windows host's 512-seed baseline (2.118) had the same stall rate (if it dropped or retried them, the two numbers are not comparable). After the fix, rerun the 20 seeds.
- Rule for the full evaluation: error rate above 1% invalidates the row until fixed; every table states games valid / games run.
