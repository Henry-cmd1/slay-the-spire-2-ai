# v11 evaluation design (ready before training starts)
**Instruments (reuse, do not rebuild):** bench_set_v2 (saved fights, exact A-vs-A), 512-seed whole-game gate, death-per-visit table, audit, fast runner with runner stamp.
**New for v11:**
1. **Parity gate for the student (D2):** held-out saved fights, paired with the planner; combat HP lost within +1.0 HP and deaths within +2 points; also run every 5k PPO updates.
2. **Macro agreement report (not a gate):** student vs Codex top-player choices by decision type (card pick, skip, rest, path, shop, event), with the cohort's own spread as the ceiling.
3. **Teacher-student table** if a teacher ever exists: win rate, deaths per visit by act, 100+100 games.
4. **Learning curve rules:** eval every 2 h on 128 fixed seeds (paired SD 0.66 means this only detects +0.5); the decision eval is the 512-seed gate every 12 h. Turning-point rule: <1 point score over 9 h or flat death-per-visit in the target bucket.
5. **Failure-driven restart set:** the death catalogue from the v10 full evaluation seeds the restart pool; track the pool's clear rate separately.
6. **Cross-runner and cross-build stamps** on every result; no pooling across builds; Mac pool separate until the bench diff passes.
7. **Bug scan before each training start** (the maintainer's rule): audit, log scan, check for no-boss style gaps (every act reaching its boss, fights skipped = 0).
8. **Efficiency report per version:** build time, training time, gain per training hour, and the stop point chosen.
Baselines to beat: v10 champion row from the full evaluation (fast runner) and the planner-only row.
