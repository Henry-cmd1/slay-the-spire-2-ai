# Spec: engine-exact numbers for the planner (idea 6)

Written by planning 2026-12-14 (backlog item 1). AlphaDefect reports about 8 points of win rate lost
when consequences are not computed exactly, and ours are approximations.

## What is approximate now
`turn_planner.advance` and `fight_outcome` estimate: damage after Strength, Vulnerable, Weak and
multi-hit; block after Dexterity and Frail; enemy hit as `incoming_damage(enemy)` from the displayed
intent times 0.75 if weak; future HP cost from remaining HP / `dpt`; powers and relics only partly.
Any gap between these numbers and the game is a wrong decision the planner cannot see.

## Step 1: measure the gap (no behaviour change)
1. Log, for every card played in fight replays, the planner's predicted effect (damage per target, block,
   energy, cards drawn, self HP loss, status applied) and the real change in state after the play.
2. Report per card id and per enemy the mean and max absolute error. Output `docs/data/planner_errors.json`.
3. Rank by (error x play frequency); the top 20 cards and top 10 effects are the work list.

## Step 2: exact consequences
Preferred: get them from the engine, not from hand formulas. The runner can evaluate a play on a saved
state (clone, play, read back) at 0.9-5 s per reload, too slow in a search over orderings, so:
- (a) compute exact numbers for cards whose effect is deterministic with a calculator built from the
  game assemblies' modifier rules (Strength, Dexterity, Vulnerable, Weak, Frail, Intangible, Artifact,
  thorns and the relics that alter damage and block), verified against logged effects (Step 1 data) to
  0 error on 10,000 plays; and
- (b) for random effects (random target, random card from a pile) use the expectation over the known
  pile composition (this is also the C1 feature in PRINCIPLES.md).
- Add "HP lost if the turn ends now" computed from displayed intent, current block and all modifiers,
  including multi-hit and enemy buffs that take effect this turn.

## Step 3: gate (one change at a time)
1. Unit test: calculator vs logged effects, 0 error on a held-out 10,000 plays.
2. Fight bench with the same shuffles: paired HP lost per fight (target -1 HP overall, bigger in Act 2
   elites) and death rate; A-vs-A must still be 0.
3. 512 paired seeds if the bench passes.

## Notes
Do not use the enemy's next-move ID (HalfVulpes sees it; we must not). Only displayed intent counts.
Training data for the later learned combat net (v10) comes from these logs, so keep the schema
(state before, action, state after) and store it in the archive.
