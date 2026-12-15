# Experiments index (state at the Dec 15 pause)

One line per experiment: what was tried, the outcome, and where the numbers are. Dated reasoning is in
[PLANNING_LOG.md](PLANNING_LOG.md); current truth is in [PLAN.md](PLAN.md) and [RESUME.md](RESUME.md).
"Closed" means do not rerun without a new idea.

## Kept (in the champion)
| Change | Outcome | Numbers |
|---|---|---|
| Avoid elites (path rule) | Champion path rule, score 2.118 to 2.128 at v7 | PLANNING_LOG, STATUS |
| Boss rules: Insatiable sandpit floor, Kaiser Crab Rocket-first | Act 2 clear 1.4% to 2.6% | [insatiable_sandpit_floor.json](data/insatiable_sandpit_floor.json), specs/boss_rules.md |

Champion on the fixed runner (512 paired seeds): score 2.244 to 2.256, Act 1 clear about 77.7%, Act 2 boss clear 2.56%.

## Closed
| Experiment | Outcome | Numbers |
|---|---|---|
| Macro imitation of human picks (card/rest/ancient BC, M1-M4), lambda prior 0.25-2.0 | Every weight loses | [codex_macro_bc/](data/codex_macro_bc/), [models/macro_bc.*](data/models/) |
| DAgger card labels | Split-half corr 0.355, champion pick already beats alternatives | specs/dagger_labels_format.md |
| Elite policies E1/E2/E3/E1h | Lose to avoiding elites | [elite_bench_rules_v3.json](data/elite_bench_rules_v3.json), [experiments/mac/](data/experiments/mac/) |
| Relic arms R1-R3, gold arms G1a/G1b, smithing arms W1-W3 | No gain | [arm_configs.json](data/arm_configs.json) |
| B1 (heal before Act 1 boss below 95%) | Neutral | PLANNING_LOG |
| UP1/UP2 (route to rest sites for upgrades) | No gain in count, score -0.02 / -0.04 | PLANNING_LOG |
| Gate 4a (combat net) and 4b (route scorer, 3 of 7 arms) | Not adopted, within noise (t<0.7) | [gate_4a.json](data/gate_4a.json), [gate_4b.json](data/experiments/elite_routing/gate_4b.json) |
| v10 learned combat net / reranker | Did not beat the planner; planner stays the combat player | specs/reranker.md, PLANNING_LOG |
| Boss rollout search with graded value | Below the +8 pts / -6 HP bar (Insatiable 66.7 to 64.2, Knowledge Demon 78.3 to 76.6, Kaiser Crab 87.8 to 84.2) | [experiments/rollout_search/](data/experiments/rollout_search/) `rollout_graded_*` |
| Elite graded search (Decimillipede, Prism, Entomancer) | Small real gains (death 31 to 26%, 35 to 30%, 38 to 37%), below the bar of 8 pts | `rollout_elite_*` |
| Two-turn lookahead, horizon cut mode | Lookahead -5.2 / 0.0 pts; horizon agreement 82% fails the 85% bar | r19_* in [experiments/rollout_search/](data/experiments/rollout_search/) |
| Fast replay and dedupe throughput (r17 to r20) | Speed tooling results for the fastsim runner | r17_*, r18_*, r19_dedupe/nodedupe, r20_gap |
| Kin Priest "alone" deaths | Entry-HP effect, not a play bug | PLANNING_LOG |

## Invalid (do not cite)
- **HS1c, first 512-seed run (score 2.211, Act 2 clear 3.13%)**: run with the FASTSIM hook on the whole process, so the game runner was switched too (a different game: 7.77 relics at entry, 0.62 elite fights per game). No paired baseline. Rerun with E0 under the same environment, or hook only the rollout Engine.
- Earlier Act 2 numbers from before the Kaiser Crab runner fix (inflated); see PLANNING_LOG.

## Open when resumed
HS1 (rerun HS1c properly), ES1, Act 2 elite log rules (Decimillipede, Prism, Entomancer), Knowledge Demon heal timing, then the learned combat route ([specs/learned_combat.md](specs/learned_combat.md), needs the maintainer's go). Order and commands: [RESUME.md](RESUME.md).

## Reference data used by scripts (do not move)
`docs/data/` top level holds files that scripts read or regenerate (`monster_book.json`, `encounters.json`, `codex_*`, `human_deck_fightspecs.jsonl`, `our_fightspecs.jsonl`, `params_override.json`, `replay_unsafe_events.json`). Experiment outputs live in `docs/data/experiments/`: `rollout_search/`, `mac/` (Mac worker reports, equivalence gates, 512-seed runner checks; `bench_replay_50_fixed_runner.jsonl` is the single copy of three identical bench replays), `elite_routing/`.
