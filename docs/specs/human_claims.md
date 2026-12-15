# Human strategy claims vs measurements (backlog item 5)

Claims come from the guides read for PRINCIPLES.md (Steam consistency guide, spireforge, Untapped micro-combat
and deckbuilding, glyphshuffle pathing). Measurements: all-player A0 Ironclad cohort (1,307 runs, 23.8% wins),
top A10 cohort (658 runs, 83.6% wins, `docs/data/codex_top_ironclad_a10.json`), our agent (fixed runner).
Verdicts: **supported** (data agrees), **partly**, **contradicted**, **untested** (needs replay data or a bench test).

| # | Claim | Data | Verdict | What we do |
|---|---|---|---|---|
| 1 | Remove cards: small decks are more consistent | Top deck sizes 19.7 / 26.0 / 31.6 equal average humans (19.0 / 25.8 / 32.1); removals 0.5 / 1.5 / 1.1 both; Strike-first removal lost in our test (2.07 to 2.00) | **Contradicted as a rule**: deck size does not separate top from average | Removal is a learned shop/pick value (macro heads), not a rule |
| 2 | Skip cards that do not help; experts skip more | Skip 14.7 / 36.4 / 48.7% (top) vs 15.7 / 28.3 / 39.5% (average); our seed search: 39 of 129 changed picks were skips | **Supported** | Skip head (idea 3), target rates as a PRINCIPLES D5 check |
| 3 | Frontload in Act 1, scale for Act 2/3 bosses | Top hallway death 0.06% in Act 1; our Act 1 boss 73%, Act 2 hallway death 18% | **Partly**: our Act 2 problem is hallways, not bosses, so frontload quality in Act 2 hallways is the issue | Matchup head by act; bench Act 2 hallways |
| 4 | Take elites only when the deck has answers | Top players take 2.6 / 2.5 / 2.0 elites per act and die in 0.4-1.0% of them; ours die 50.6% in Act 2 and the avoid rule gained +0.22 | **Supported, with a twist**: top players take more elites because they are strong, the readiness is the thing, not the rule | Keep avoid rule while fights are weak; elite_readiness replaces it (idea 12, PLANNING_LOG 17) |
| 5 | Rest before the first elite and boss; heal when low | Average humans heal 76 / 83 / 85% below half HP; top players only 48 / 57 / 79% and upgrade instead | **Contradicted for strong players**: healing below half is common among average players, top players upgrade at low HP because they have margin | Rest head learns it from outcomes; check against both tables, not one |
| 6 | Upgrade whenever HP allows (smith about 3 per act) | Top: 3.2 / 3.1 / 3.2 upgrades per act | **Supported** | Rest head and upgrade-value feature |
| 7 | Block density about one third of the deck | Not measured in cohorts | **Untested** | Compute from top-player final decks (macro summaries) |
| 8 | Cycle time = (deck size - draw)/5 matters | Not directly measurable; deck size equal | **Untested** | Add `cycle_turns` as a feature and test on the matchup data |
| 9 | Spend gold; shops are worth detours | Top: 0.73 / 1.0 / 1.28 shops, 170 / 270 / 281 gold spent per shop; we carry ~255 gold at Act 2 entry | **Supported** | Gold-spending shop head (idea 2) |
| 10 | HP is a resource: accept chip damage before bosses | Top boss death 3.9 / 2.7 / 2.2% vs average 16.7 / 25.2 / 33.8% | **Plausible, untested**: the gap shows entry margin, not the mechanism | HP budget (v9 step 3) with HP at boss entry as a check |
| 11 | Plan the path from the boss backward; rest after an elite | No path data in cohorts yet | **Untested** | Question 7 in top_player_questions.md |
| 12 | "?" rooms are uncertain, not heals | Our logs can measure the exact outcomes | **Untested here** | Measure from our own logs (PRINCIPLES P6) |
| 13 | Track the draw pile; do not commit before draws | Needs replay-level data | **Untested** | Draw features (C1) and ablation on the combat net |
| 14 | Use potions proactively | Needs replay-level data; ours carry 2-3 unused potions at death | **Probably supported** by our own deaths | Potion rule (idea 8), potion check C8 |
| 15 | Pivot by mid Act 1; keep options before | Cannot measure from summaries | **Untested** | Skip |

## What this changes
1. Three popular rules would have hurt us as rules (removal first, heal below half, avoid elites forever). All three are conditional on being strong.
   Keep PRINCIPLES.md's design: features and checks, rules only if a 512-seed gate agrees.
2. The top-vs-average differences that are real: more skipping, more elites, more upgrades, shops used fully, near-zero deaths. The common
   cause is fight and deck quality, so effort stays on combat (v10) and deck value (heads) before imitating macro behaviour.
3. Untested rows (7, 8, 11, 12, 13, 15) are measurable cheaply: items 7, 8, 11 from the top-player macro summaries (the Windows host's `codex_top.py` can
   extend to final decks and paths), 12 from our own logs, 13 by the combat-net ablation.
