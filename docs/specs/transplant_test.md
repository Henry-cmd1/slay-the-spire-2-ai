# Human-deck transplant test: grading rule (Dec 15; specs: docs/data/human_deck_fightspecs.jsonl, 50 top-player Act 2 boss entries, build 0.111.0)
Question: when our planner plays the boss fight with a top human's deck, relics, potions and HP, does it win? That splits "our decks are weak" (macro) from "our boss play is weak" (search / boss gym).
## Arms (same engine, runner, boss encounters, 20 shuffles per spec)
- **HUM:** the 50 human specs (Knowledge Demon 21, The Insatiable 17, Kaiser Crab 12); the planner plays. Humans survived 49/50 of these bosses at A10 (reference H = 98%).
- **OUR:** our champion's deck, relics, potions and HP at Act 2 boss entry, from the Mac 512-seed games and Windows host runs (about 60 boss visits expected; build the specs the same way, same schema, same boss encounters; if fewer than 50, take all and say so).
- **STARTER (harness sanity):** starter deck at full HP against each boss: expected near 0%; if not, the harness is wrong.
## Metric
Boss win rate W per arm (spec-level mean over shuffles), mean HP lost in won fights, bootstrap 95% CI over specs (resample specs, not shuffles). Per-boss breakdown reported.
## Biases (state them in the result)
Engine runs A0 (the spec's `ascension` 10 set to 0): boss easier, flatters the planner. Upgrades not applied until the probe passes (`deck_upgraded` ignored), enchantments never applied (31 of 50 specs): both understate the human deck. Report HUM twice if upgrades can be applied: "no upgrades" (lower bound) and "with upgrades".
## Decision rule
- **Deck-limited (macro first):** W_HUM(lower bound) >= 60% and W_HUM - W_OUR >= 30 points. Priority: macro student, skip/deck discipline, elite value branching (ideas 3-5).
- **Play-limited (boss play first):** W_HUM <= 30% even with upgrades (and A0 bias in the planner's favour). Priority: rollout search at bosses, Act 2 boss fight gym, decks from humans as practice states.
- **Mixed (30% < W_HUM < 60%):** both tracks; use the HUM specs as the first bench for rollout search (HP lost per fight and W), macro track continues.
- **Harness suspect:** W_OUR >= W_HUM - 10 points, or STARTER W above 5%: check boss scaling (needs an Act 2 template so the boss gets Act 2 scaling), HP and relic mapping, then rerun before deciding.
Also report: win rate against HP at entry, and which cards in HUM decks the planner plays worst (cards played per fight vs available).
## Timing
Probe, then the full 50 x 20 + OUR 60 x 20 + STARTER within 6 h on the fast batch runner; result pushed to docs/data/transplant_result.json and a short note. The result sets the roadmap branch D-A in PLAN.md.
