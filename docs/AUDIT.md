# Audit report

Run 2026-12-15 05:17 on 48 champion games, 4 end-turn-only games and 8 determinism pairs (273 s).

| # | Check | Result | Detail |
|---|---|---|---|
| 1 | Fights with no combat actions (runner skipped a fight) | **PASS** | 0 of 48 games ended with 'fight skipped' (0 boss/elite) |
| 2 | Zero HP loss in boss rooms | **PASS** | 0 of 51 boss visits with no HP lost and fewer than 5 card decisions |
| 3 | Untranslated or raw names | **PASS** | 0 distinct raw-looking names |
| 4 | Encounter coverage (sample vs bench; assembly list NOT available, so only partly checked) | **WARN** | 54 encounters seen in the sample, 118 in the bench; 0 seen but absent from the bench; 3 boss/elite bench encounters under 30 saves |
| 5 | Impossible score/floor jumps, hp above max, negative gold, deck size | **PASS** | 0 anomalies |
| 6 | Error and stuck-state rates | **FAIL** | stuck 2.1%, other errors 0.0% over 48 games: {'stuck': 1} |
| 7 | Per-encounter outlier vs human rates (by act and room) | **PASS** | 0 flagged: each needs a written note (ours is much higher: we lose fights humans win) |
| 8 | Determinism (same seed twice, state hash per step) | **FAIL** | replay-safe mode (avoid list on): 4 of 8 pairs differ (must be 0); normal play: 0 of 8 differ outside events (FAIL), 3 right after an event option (known engine exception, WARN) |
| 9 | Reward and shop sanity (card rewards only; shop prices and rest heals NOT RUN) | **PASS** | card reward sizes: 3:477 |
| 10 | Distribution drift vs previous audit | **SEE JSON** | compared in the JSON against the previous audit file when one exists |
| 11 | Enemy behaviour vs assemblies (intent sequences, damage) | **NOT RUN** | needs the assemblies' move tables; planned |
| 13 | Quiet runner (runs over the runner cap or at 97%+ CPU are suspect; fight-skipped must be 0) | **WARN** | 55 of 84 games started with more than 20 runners; 32 saw CPU above 97%; fight-skipped games: 0 |
| 12 | Gate sanity (end-turn-only loses; champion wins hallways; bench A vs A is checked by bench.py) | **PASS** | end-turn-only cleared Act 1 in 0 of 4 games; champion lost 4 of 323 Act 1 hallway fights |

- Check 4 examples: 3.Boss:Queen+Torch Head Amalgam; 3.Elite:Mecha Knight; 3.Elite:Flail Knight+Magi Knight+Spectral Knight
- Check 6 examples: AUD282758M035
- Check 8 examples: AUD282758S005: first differs at step 146; AUD282758S007: first differs at step 54; AUD282758S000: first differs at step 48
- Check 13 examples: AUD282758S005; AUD282758S003; AUD282758M027

Summary: PASS 7, WARN 2, FAIL 2, SEE JSON 1, NOT RUN 1

FAIL blocks a new version's long training until fixed or explained in PLANNING_LOG.
