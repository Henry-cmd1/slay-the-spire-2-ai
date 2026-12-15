# Game book: everything the game defines, built into the model (the maintainer, Dec 14)

The maintainer: there are many effect objects in the game (relics, powers, statuses, potions ...) that a human cannot remember; build the information into the model so it is
better than a human. The monster book (specs/monster_book.md) is one part of this; the game book is the whole table set. AlphaDefect's content-table rows (an id
maps to a structured row of numbers) are the model; removing identities gave 0 wins in their ablation, and engine-computed consequences were worth 8 points.

## Tables (all extracted from the game assemblies, the same job and tool as the monster book)
| Table | One row per | Structured fields (numbers and flags, not text) |
|---|---|---|
| **cards** | card id x upgraded | cost (and X, free, cost changes), type, rarity, target, damage, hits, block, draw, energy gain, exhaust, ethereal, retain, innate, scaling effects, status/curse added, powers applied with amounts, conditions (if X then Y), "plays other cards" flags, text-derived tags (AoE, Strength scaling, block scaling, exhaust synergy ...); upgrade delta |
| **relics** | relic id | trigger (start of combat, turn start, on play, on attack, on damage taken, on card draw, on pickup ...), counter and threshold, effect (energy, block, damage, draw, heal, gold, Strength ...) with amounts, once per combat/turn flags, conditions, what it changes in card value (e.g. +1 energy, keep block, extra draw), shop price class |
| **potions** | potion id | effect, amount, target, timing note (combat only), strength with relics (e.g. potency doubles) |
| **powers and statuses** (buffs, debuffs, curse/status cards) | power id | stacking rule, decay (per turn, per hit, permanent), trigger and effect, who it applies to, caps, interactions (Vulnerable x1.5, Weak x0.75, Frail, Artifact blocks debuffs, Intangible, Thorns ...) as numeric modifiers |
| **monsters** | monster id | the monster book (moves, transitions, phases, HP by ascension) |
| **events** | event id x option | choices, costs (HP, gold, curse), rewards (relic, card, upgrade, removal), conditions, randomness, and the deck state it depends on |
| **rooms and rewards** | room type | reward rules (elite relic, gold ranges, card rarity odds, shop prices and removal price scaling, rest heal fraction) |
| **ascension rules** | ascension level | what changes (HP, damage, elites, heal, starting curses), so the model can generalise to A1-A10 later |

## From table to model
1. **Row vector per object** (about 20-60 numbers by type, normalised) + a **learned embedding by id** (so the model can learn what no field captures). Both are inputs;
   the row vector lets the model handle an object it has rarely seen, since its effect is in the numbers.
2. **Engine-computed consequences stay live** (idea 6): current damage after Strength/Vulnerable/Weak, block after Dexterity/Frail, what a relic will trigger this turn, counters
   until the next trigger. The table gives what it is, the engine gives what it does now.
3. **Counters and timers as inputs**: relic counters (turns until it fires), power durations, cooldowns, potions' availability, exhausted/ethereal status.
4. **Deck and relic interaction**: in v10 as aggregate features (the deck-need features: damage per turn, sustained block, scaling, AoE, draw count, relic modifiers applied to them);
   in v11 as attention between relic tokens, power tokens and card tokens, which learns "this relic makes that card better".
5. **Tags for search**: the table lets the planner and the pick head ask "does this card/relic fix my deck's gap" (deck-need features) without learning it from scratch.

## Schedule
- **v10 (inputs now, cheap):** card rows (with upgrade delta), power/status rows, potion rows, relic rows as numeric vectors plus id embeddings into net v2/v3 and the value heads;
  relic counters/timers; the deck-need and relic-modifier aggregates. These are inputs of the same BC-then-paired-labels recipe; each family is an ablation on held-out fights (combat) or the 512-seed
  gate (deck/pick heads).
- **v11:** relic/power/card attention (transformer), learned relic-card synergies, event rows into the macro heads.
- **Later:** ascension rows, other characters (same tables).

## Order and gates (Windows host; the Mac thread does the wiki cross-check)
1. Extract all tables from the assemblies into `docs/data/game_book/*.json` (cards, relics, potions, powers, events, rooms) with a schema file; first the combat-relevant ones (cards, powers, potions, relics).
2. **Verify** each table against the live engine: for every card id (upgraded and not), play it in a controlled fight state and compare the real effect with the row (damage, block, draw, energy, powers
   applied); for relics and powers, trigger them in saved fights and compare. Report error rate per table; **0 mismatch or a written reason** for each. This is the same test that proves idea 6.
3. **Cross-check** with wiki and tutorials (Mac thread): list differences in `docs/data/game_book_diff.md`; assemblies and the engine win.
4. Feed to nets as above; ablation per family; keep whatever gains on held-out fights, drop the rest and log it.
5. The same tables later give the advisor app its screen-reader vocabulary (icons to ids to rows).

## Legality
Everything here is public game knowledge (on the card, in the wiki, or learnable by playing). Still excluded: hidden roll of a random choice not yet revealed, draw order, RNG state.
