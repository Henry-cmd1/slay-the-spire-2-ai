# Plan: fix fight-bench coverage (audit check 4) and the determinism and discard fallout

Written by planning 2026-12-14 after the first audit (docs/AUDIT.md). 64 encounters appear in the game
sample, only 39 have saves; 33 are missing; 6 boss/elite encounters have under 30 saves.

## Why it happens (read from `gym.py`)
`SaveCatcher.wants` saves only Elite, Boss, and **Monster rooms from Act 2 on**. Every Act 1 hallway
(Nibbit, Fuzzy Wurm Crawler, the slime groups ...) is therefore never saved, and encounters that
appear rarely (one variant of a group, event-triggered fights, Act 3 groups the agent seldom reaches)
get fewer than 30 saves from 400 games. The sample list in the audit also comes from games, not from
the assemblies, so the true encounter list may be larger than 64.

## Step 1: the true list (0.5 day, no training cost)
1. Extract every encounter id per act and room type (hallway, elite, boss, event fight) from the game
   assemblies into `docs/data/encounters.json` (id, name, act, room type, enemy ids, weight if known).
   Audit check 4 compares against this file, not against the sample.
2. Rerun check 4 and print the 33 missing as a table: act, room type, encounter, how often seen.
   Expectation: most are Act 1 hallways (low risk: 9 losses in 647 fights) plus rare variants.

## Step 2: collect saves by quota, not by chance (1 day, low CPU)
1. Change `SaveCatcher.wants` to save any combat room, and keep a per-encounter counter shared
   across workers (a file per encounter, or a small manager); a game saves a fight only while that
   encounter is under quota. Quota: 60 saves for every boss and elite, 40 for Act 2 and 3
   hallways, 30 for Act 1 hallways. Save at the pre-fight checkpoint with the HP and deck the agent had.
2. Rare encounters: do not wait for them. Use the engine to **force** them: start a fight from a saved
   state of the same act with the encounter id replaced (if the runner can set the encounter at room
   entry; if not, steer the map to the room type with the path planner, or use seeds known to roll it from the seed-search archive).
   Decks for forced fights come from real saved decks of the same floor.
3. Stratify by deck strength too: for each encounter keep saves from weak, median and strong decks
   (by matchup score tertiles), so the bench measures changes where the agent actually dies.
4. Keep old saves; add a column `source` (natural / forced) and report bench results for both, so
   forced fights cannot hide a regression in natural ones (Cadence rule 10: keep what was learned).

## Step 3: use the new bench
- The bench set becomes versioned (`bench_set_v2`), with a manifest listing counts per encounter.
- Audit check 4 passes when every encounter in `encounters.json` has its quota, or is listed with a reason.
- Re-run the A-vs-A sanity (0 difference) on the new set. Re-baseline the champion once on the full
  set and log it (per-encounter death rate and HP lost) in STATUS. This is the baseline that style
  selector and exact-number gates (specs/) compare against.
- Weighted overall results: report per-encounter results and a frequency-weighted total (weights = how often
  a live game meets the encounter), so rare encounters do not swing the headline number.

## Determinism (check 8) and what the engine race cost
The race after event options is patched (stuck games 2.1% -> 0%). Remaining: 2 of 12 seeds differ
outside events, after a `card_select`. Treat that as the next bug, not a known exception:
- Replay the two seeds twice with state dumps at every step around the first difference; diff the
  RNG state, the draw pile order and the hand; likely sources are an unseeded shuffle in the card-select
  path or iteration order of a hash set. Then add a regression test (these 2 seeds replay 5 times, identical).
- Event option fights stay a listed exception only while the late prompt cannot change a fight.
- Until check 8 passes, long training may start only on work that does not depend on exact replay
  (self-play data, the BC combat net); Rewind Doctor, seed search, summit archive and bench wait for it.

## Discarded work (Rewind r2 labels, first summit archive)
Not lost, regenerated: they ran on the buggy runner. Order of re-run once the determinism fix and
quota saves land: (1) bench re-baseline, (2) Rewind r3 (uses the same pre-room checkpoints, so build its
saves in the quota collection), (3) summit archive restart. Add to the audit a **runner version stamp**
in every log (git commit of the runner and engine patches), so logs from a buggy runner are marked at
the source and excluded automatically instead of discovered after the fact.

## Review of the audit report itself (planning)
- PASS items that are weak: check 7 "0 flagged" means nothing helpful because it says ours is much higher than humans in places; the
  report must list the worst 5 encounters by ratio even when nothing is flagged. Check 9 did not run shop prices and rest heals; check 11 not run
  (needs the assemblies' move tables, same extraction as Step 1). Add both to the next ROG round.
- Sample is 96 games, small for boss/elite rates (boss visits 99). Raise to 512 games for the weekly run.
