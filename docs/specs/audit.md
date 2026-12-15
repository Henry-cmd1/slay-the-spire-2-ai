# Pre-training audit (`simulator/audit.py`)

Added 2026-12-14 from the maintainer: before a new version starts training, read the result logs and
look for bugs and wrong results, like the Kaiser Crab runner bug that skipped a boss fight and
inflated every Act 2 number. The audit is a **gate**: a version cannot start its long training
until the audit passes or every failure has a written explanation.

## When it runs
1. At the end of every version's build, before the first training run (automatic, by the Windows host).
2. After any change to the runner, the engine stubs, the game build or the state encoding.
3. Weekly on the live branch's recent games, as part of the health check.
The planning thread reads the report and a replay sample as part of planning each version.

## Input
Recent game logs (last 512 games or 24 h), the saved fight bench set, the encounter list from the
game assemblies, and the human reference (`docs/data/codex_profile_*.json`).

## Checks (each prints PASS / WARN / FAIL with counts and 3 example game ids)
| # | Check | Fails when |
|---|---|---|
| 1 | **Fights with no combat actions**: a combat room whose log has no card play, potion or end-turn | any boss/elite; > 0.2% of hallways |
| 2 | **Zero HP loss in boss rooms**: boss fights where HP lost = 0 and the fight lasted < 3 turns | > 1% of boss visits (the Kaiser Crab pattern) |
| 3 | **Untranslated or raw names**: strings that start with ".", look like `LOC_`/`.name`, or are keys with no text, in cards, relics, enemies, events | any |
| 4 | **Encounter coverage**: every encounter the assemblies define for each act appears in the logs, in the fight bench and in the matchup table; list the missing ones; each seen encounter has >= 30 fights | any act-boss or elite missing; any encounter below 30 fights across a week |
| 5 | **Impossible score or floor jumps**: score, floor or act that jumps by more than one step, HP above max, negative gold, deck size outside 5..60 | any |
| 6 | **Error and stuck-state rates**: share of games ending in "Repeated unchanged state", timeout, crash, runner restart, load_save failure | stuck > 1%, crash > 0.5% (2.5% stuck today: FAIL until fixed) |
| 7 | **Per-encounter outlier against human rates**: our death chance per visit vs Spire Codex cohort (A0 Ironclad); flag where ours is lower than the human rate by a wide margin (suspect skipped fight) or higher by > 5x (suspect a bug or a missing mechanic) | any flagged encounter needs a note |
| 8 | **Determinism**: 20 random games replayed from seed + action list must match state hashes at every step | any mismatch (non-determinism at event card rewards is a known exception, list it) |
| 9 | **Reward and shop sanity**: card reward options always 3 (or fewer with a relic), shop prices in the known range, rest heals the expected fraction, gold gain per fight in range | any out of range |
| 10 | **Distribution drift**: act reached, floors per act, deck size, gold, HP at each boss compared with the previous audit; a jump without a code reason is suspect | > 3 SD move |
| 11 | **Enemy behaviour**: each enemy's observed intent sequence is a subset of what the assemblies allow; damage dealt matches displayed intent within modifiers | any mismatch |
| 12 | **Gate sanity**: the fight bench A-vs-A difference is 0 on the saved fight set, and a trivially bad policy (end turn only) loses nearly everything while the champion wins most hallways | either fails |

## Output
`docs/AUDIT.md` (latest report, overwritten) and `records/audit/<date>.json`; a summary line goes
into STATUS.md. FAIL blocks training; WARN needs a one-line explanation in PLANNING_LOG.

## Planning-thread review (manual part)
For each version: read the report, then watch 10 sampled replays by text log (3 deaths, 3 boss
wins or near-wins, 2 long fights, 2 random) and check them against the rules of the game. Findings
are logged in PLANNING_LOG with the fix and whether the audit gained a new check (every bug found
by hand becomes an automatic check, so the audit grows).
