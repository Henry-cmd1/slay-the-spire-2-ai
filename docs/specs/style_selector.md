# Spec: per-encounter play style selector (idea 5)

Written by planning 2026-12-14 (backlog item 1). The Windows host can start without another planning round.

## Idea
The planner already has five parameter variants (`fight_search.VARIANTS`: default, cautious
`risk 0.7`, aggressive `risk 1.7`, `future_weight 2.6`, `kill_bonus 12`). No single variant is best
against every monster. Pick the variant per encounter (and per deck type) from bench data, with no
network and no extra play-time search. This is the cheapest form of "strategy depends on the monster".

## Step 1: measure (fight bench, paired)
For every encounter id in the saved fight set, run each variant against the default with the same
shuffles (`bench.py --b '<variant json>'`), at least 4 shuffles and 30 fights per encounter. Output a
table: encounter x variant -> death rate, HP lost, paired difference and SD. Needed volume: the paired SD of HP lost per
fight is roughly 9; to see a 2 HP gain at 2 SD needs about 80 paired fights per cell, so pool fights of the
same encounter across seeds, and pool encounters of the same *kind* (hallway/elite/boss per act) when
a cell is under-powered.

## Step 2: select
Choose the variant with the best paired HP lost per cell only if its gain is >= 2 SE and > 1 HP,
otherwise keep the default. Shrink toward the default (use half the estimated gain when ranking) to
avoid selecting noise. Store as `style_table.json`: `{encounter_or_kind: variant_index}`.
Add to the agent a lookup at fight start: `params.update(VARIANTS[table.get(enc, table.get(kind, 0))])`.

## Step 3: gate
1. Bench on **held-out fights** (not used to choose): death rate and HP lost vs default; must improve with
   paired t > 2.
2. Then 512 paired seeds on live games; adopt if score is not worse and Act 2 hallway death falls.
3. Log the table and which cells changed. Ceiling guess: Act 2 hallway death 18% -> 15%.

## Extension (only if the table works)
Condition on deck features (block density, frontload, scaling, from PRINCIPLES.md D1) with a small
tree of at most 3 splits, still trained on bench pairs. A learned selector (v10) replaces the table
and must tie it first (Cadence rule 10).

## Risks
Selection noise (shrinkage and held-out test handle it); the variant set is small, so also test two
new variants chosen from the failures (e.g. `intent_weight` 1.0 for monsters with scripted heavy hits).
