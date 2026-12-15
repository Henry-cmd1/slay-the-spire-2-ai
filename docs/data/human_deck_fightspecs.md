# Human-deck fight specs (Act 2 boss), from the Codex top cohort — notes

`human_deck_fightspecs.jsonl`: 50 specs in the schema of sts2-fastsim `archive/fightspec.py` (`seed, ascension, character, deck, relics, potions, hp, max_hp, gold, encounter, room`) plus
`deck_upgraded` (0/1 per deck entry, same order), `enchanted_cards`, `codex` (run id, player, build, run outcome, `act2_boss_floor`, `outcome_at_boss`) and `unmapped` (empty in all written rows).
Built by `simulator/codex_fightspecs.py` from the cached 658 top-player runs (A10 Ironclad, saenn / An / SphyXius / tall_strong_guy2014 in this pick: 12-13 each).

## Selection
597 runs reached an Act 2 boss; 577 usable (HP present, 12-45 cards); 404 have every card, relic and the boss encounter present in our decompiled sts2.dll (v0.111.1); 120 of those are runs on the
**same build family as our dll (v0.111.0)**, and the 50 specs are taken round-robin over players from those 120, so all 50 are build 0.111.0. Bosses: Knowledge Demon 21, The Insatiable 17, Kaiser Crab 12.
49 of 50 survived the boss in the original run, 1 died there.

## Mapping coverage
Codex ids are the game's own ModelIds (`CARD.POMMEL_STRIKE`); the spec uses the entry without the category. Each id was checked against the class names of the decompiled game
(`PommelStrike` -> `POMMEL_STRIKE`): **0 unmapped ids in the 50 written specs.** Across all 577 built specs: 173 had a card, relic or encounter id not in our build (179 card, 132 relic, 21 encounter mentions, 30 potions), almost all
from older/newer builds (v0.99-0.110, 0.112+); they were excluded, not guessed.

## How the deck at boss entry was reconstructed
Final deck from the run export, keeping cards with `floor_added_to_deck` before the boss floor (so Act 3 pickups do not leak in; cards removed later in Act 3 would be missed, which only matters for a run
that survived the boss and removed cards afterwards). Upgrades: the export's final `current_upgrade_level` can include Act 3 smiths, so upgrades come from the run log (`upgraded_cards` of each room before the boss),
assigned to copies of that card id in order: **approximate when a deck holds duplicates** (which copy was upgraded is not recorded). Upgrade levels above 1 are shown as 1. Relics: final relics with `floor_added` before the boss.
HP, max HP, gold: state after the last room before the boss (rest sites included), not the boss room itself.

## Caveats
- **Potions are approximate**: rebuilt from potion picks, purchases, uses and discards in the log (the export has only the final potions); event or relic potion gains and Fruit Juice style effects may be missed.
- **Enchantments** (31 of 50 specs have at least one enchanted card, listed in `enchanted_cards`) and card modifiers are not part of the spec format; the transplanted deck plays those cards un-enchanted.
- fightspec.py notes that `set_player` takes ids only: **upgrade flags need the probe on the ROG (`tools/fightspec_probe.py`)**; until set_player accepts upgraded cards, `deck_upgraded` is information, not applied.
- `ascension` is 10 (the human runs); set it to 0 for the A0 engine. The spec has no `template` (needs an Act 2 gym save so the boss gets Act 2 scaling).
- Seeds `TX<run id prefix>` are labels, not the original run seeds.
