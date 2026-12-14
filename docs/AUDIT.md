# Audit report

Run 2026-12-15 04:42 on 48 champion games, 4 end-turn-only games and 12 determinism pairs (59 s).

| # | Check | Result | Detail |
|---|---|---|---|
| 1 | Fights with no combat actions (runner skipped a fight) | **PASS** | 0 of 48 games ended with 'fight skipped' (0 boss/elite) |
| 2 | Zero HP loss in boss rooms | **PASS** | 0 of 52 boss visits with no HP lost and fewer than 5 card decisions |
| 3 | Untranslated or raw names | **PASS** | 0 distinct raw-looking names |
| 4 | Encounter coverage (sample vs bench; assembly list NOT available, so only partly checked) | **WARN** | 52 encounters seen in the sample, 97 in the bench; 0 seen but absent from the bench; 5 boss/elite bench encounters under 30 saves |
| 5 | Impossible score/floor jumps, hp above max, negative gold, deck size | **PASS** | 0 anomalies |
| 6 | Error and stuck-state rates | **PASS** | stuck 0.0%, other errors 0.0% over 48 games: {} |
| 7 | Per-encounter outlier vs human rates (by act and room) | **PASS** | 0 flagged: each needs a written note (ours is much higher: we lose fights humans win) |
| 8 | Determinism (same seed twice, state hash per step) | **FAIL** | replay-safe mode (avoid list on): 5 of 12 pairs differ (must be 0); normal play: 0 of 12 differ outside events (FAIL), 5 right after an event option (known engine exception, WARN) |
| 9 | Reward and shop sanity (card rewards only; shop prices and rest heals NOT RUN) | **PASS** | card reward sizes: 3:488 |
| 10 | Distribution drift vs previous audit | **SEE JSON** | compared in the JSON against the previous audit file when one exists |
| 11 | Enemy behaviour vs assemblies (intent sequences, damage) | **NOT RUN** | needs the assemblies' move tables; planned |
| 12 | Gate sanity (end-turn-only loses; champion wins hallways; bench A vs A is checked by bench.py) | **PASS** | end-turn-only cleared Act 1 in 0 of 4 games; champion lost 4 of 311 Act 1 hallway fights |

- Check 4 examples: 3.Boss:Queen+Torch Head Amalgam; 2.Elite:Entomancer; 2.Boss:Crusher+Rocket
- Check 8 examples: AUD280904S008: first differs at step 52; AUD280904S001: first differs at step 42; AUD280904S002: first differs at step 21

Summary: PASS 8, WARN 1, FAIL 1, SEE JSON 1, NOT RUN 1

FAIL blocks a new version's long training until fixed or explained in PLANNING_LOG.
