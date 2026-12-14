# Audit report

Run 2026-12-15 03:46 on 96 champion games, 12 end-turn-only games and 12 determinism pairs (70 s).

| # | Check | Result | Detail |
|---|---|---|---|
| 1 | Fights with no combat actions (runner skipped a fight) | **PASS** | 0 of 96 games ended with 'fight skipped' (0 boss/elite) |
| 2 | Zero HP loss in boss rooms | **PASS** | 0 of 99 boss visits with no HP lost and fewer than 5 card decisions |
| 3 | Untranslated or raw names | **PASS** | 0 distinct raw-looking names |
| 4 | Encounter coverage (sample vs bench; assembly list NOT available, so only partly checked) | **FAIL** | 64 encounters seen in the sample, 39 in the bench; 33 seen but absent from the bench; 6 boss/elite bench encounters under 30 saves |
| 5 | Impossible score/floor jumps, hp above max, negative gold, deck size | **PASS** | 0 anomalies |
| 6 | Error and stuck-state rates | **PASS** | stuck 0.0%, other errors 0.0% over 96 games: {} |
| 7 | Per-encounter outlier vs human rates (by act and room) | **PASS** | 0 flagged: each needs a written note (ours is much higher: we lose fights humans win) |
| 8 | Determinism (same seed and policy twice, state hash per step) | **FAIL** | 2 of 12 seeds differ outside events (FAIL); 2 differ right after an event option (known exception: the card prompt of some events is raised late; WARN) |
| 9 | Reward and shop sanity (card rewards only; shop prices and rest heals NOT RUN) | **PASS** | card reward sizes: 3:972 |
| 10 | Distribution drift vs previous audit | **SEE JSON** | compared in the JSON against the previous audit file when one exists |
| 11 | Enemy behaviour vs assemblies (intent sequences, damage) | **NOT RUN** | needs the assemblies' move tables; planned |
| 12 | Gate sanity (end-turn-only loses; champion wins hallways; bench A vs A is checked by bench.py) | **PASS** | end-turn-only cleared Act 1 in 0 of 12 games; champion lost 9 of 647 Act 1 hallway fights |

- Check 4 examples: 1.Monster:Fuzzy Wurm Crawler; 1.Monster:Nibbit; 1.Monster:Leaf Slime (M)+Leaf Slime (S)+Twig Slime (S)
- Check 8 examples: AUD277503D005: first differs at step 210 (after card_select); AUD277503D011: first differs at step 219 (after card_select); AUD277503D001: first differs at step 23 (after event_choice)

Summary: PASS 8, FAIL 2, SEE JSON 1, NOT RUN 1

FAIL blocks a new version's long training until fixed or explained in PLANNING_LOG.

## Check 4 against the game assemblies (docs/data/encounters.json, simulator/encounters.py)
True encounter counts (hallway / elite / boss): Act 1 Overgrowth 15 / 3 / 3 (+1 event fight), Act 1 Underdocks 14 / 3 / 3,
Act 2 Hive 14 / 3 / 3, Act 3 Glory 12 / 3 / 3. The bench (1,186 saves) holds distinct enemy groups:
Act 1 hallways 0 of 29, Act 1 elites 3 and bosses 3 (of 6 each over both variants), Act 2 hallways 16 (14 expected, names include variants),
Act 2 elites 3 and bosses 2 of 3, Act 3 hallways 11 of 12, Act 3 elites 0 of 3, Act 3 bosses 1 of 3.
Largest gaps: all Act 1 hallways, Act 3 elites, two Act 3 bosses, one Act 2 boss. The game state does not expose
an encounter id, so matching bench saves to ids needs the quota collector to record the id (planned in bench_coverage.md step 2).
