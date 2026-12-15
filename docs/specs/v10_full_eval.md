# v10 full evaluation (run when v10 is graded; ROG with Mac pool as extra seeds; quiet runner; stamped build, runner, dll SHA)
Purpose: one complete picture of the v10 champion, used to shape v11 (Henry, Dec 15: "full evaluation on v10 once it is done, use it to guide v11").
1. **Whole-game gate, 512 fresh seeds** (not used for tuning), fast runner and, for the first run, 128 paired seeds on the standard runner: win rate by act boundary (Act 1 boss, Act 2 boss, Act 3 boss, Summit states), score, mean floor reached, with paired SD and 95% intervals.
2. **Death chance per visit by act x room type** (standing metric): hallway, elite, boss, event, per act; compare with human cohort (Act 2 hallway: ours 16.2%, average human 2.6%, saenn 0.14%).
3. **HP economy:** HP lost per fight by encounter on the bench (all quota encounters, 118+ saved), planner vs the v10 champion; the worst-5 encounters; HP at rest sites; rest decisions (heal vs smith) vs the Codex answers (smith above 40% HP in Acts 1-2).
4. **Deck quality:** deck size at Act boundaries, removals, skips (human top: 14.7/36.4/48.7% skip), upgrades per act (human ~3), elites per act (human 2.6/2.5/2.0).
5. **Decision-level diagnostics:** 4a readiness gate hit rate, route scorer vs greedy on paired seeds, reranker (or planner) regret on held-out pairs, fights where the planner's top choice lost more than 10 HP vs best alternative.
6. **Failure catalogue:** all deaths of the 512 games with the Rewind Doctor cause label (earliest preventable decision); histogram by cause: combat misplay, HP budget, deck, path, elite, event.
7. **Efficiency table** (docs/STATUS.md): build time, training time, score gain per training hour for each v10 component.
8. **Audit run** (12 checks) and log scan for bugs before v11 training starts.
Outputs: `docs/reports/v10_full_eval.md` plus raw JSON in `docs/data/`. Decision use: the largest cause bucket in 6 and the biggest gap in 2 set the first v11 targets; if combat misplay is under 30% of deaths, v11 starts with macro heads, else with combat distillation.
