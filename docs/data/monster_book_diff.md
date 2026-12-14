# Monster book vs community wiki (bosses; elites and hallway monsters still to do)

Book = `docs/data/monster_book.json` (game assemblies, ascension 0). Wiki = https://slay-the-spire-2.pages.dev/guides/bosses ("EA v1.0 data").
Assemblies and logs win; items below are for the ROG to check against logs. mobalytics.gg's boss page has only names and images (no numbers);
bloxodes.com, metabot.gg and untapped.gg gave no usable fetch (403/404/DNS) so far; sts2.untapped.gg/guides/bosses-intro is the next page to read.
Everything else in the boss tables matches (Ceremonial Beast, Kin Priest/Follower, Lagavulin Matriarch, Knowledge Demon, The Insatiable,
Crusher/Rocket moves, Queen moves, Test Subject, Waterfall Giant moves).

| Monster | Move / field | Book | Wiki |
|---|---|---|---|
| Vantom | Dismember damage | 26 | 27 (30 at A8+) |
| Soul Fysh | Scream damage | 13 | 11 (12 at A9+) |
| Waterfall Giant | HP | 240 | 250 (260 at A8+) |
| Crusher / Rocket (Kaiser Crab) | HP | 209 / 199 | 199 / 189 (209 / 199 at A8+); the book's numbers equal the wiki's ascension values |
| Torch Head Amalgam | first move | STRONG_TACKLE 26, then Tackle 18, Beam 8x3, Tackle 14, Tackle 14 | Tackle 14-18 (15-19); no 26 hit |
| Queen | Burn Bright for Me | +1 Strength on player, 20 block | not described on the wiki page |
| Doormaker + Door (Act 3) | whole boss | missing from book and encounters.json | listed, HP 489+155, Beam 31, Get Back In 40 |
| Aeonglass (Act 3) | whole boss | in book | not on the wiki page |
| Boss pool | Act 1b | Lagavulin Matriarch, Soul Fysh?, Waterfall Giant | mobalytics lists Soul Fysh, Waterfall Giant, Lagavulin Matriarch; Act 1a Kin Priest listed as boss "Kin Priest" (= The Kin) |

Open: the wiki numbers may be a different build (Doormaker, Soul Fysh Scream). Check each row against logged fights before changing the book.

## Elites (qualitative only)
The wiki's elite page has mechanics but no numbers. All 13 elites it names (incl. Phantasmal Gardener, Skulking Colony, Terror Eel) exist in the book
and encounters.json; the first move of Bygone Effigy (asleep) agrees. To check against the book/logs: Phrog Parasite spawns enemies after death
(book has only INFECT/LASH), Skulking Colony's per-turn HP cap, Terror Eel's one-time stun, Decimillipede segment revival, Entomancer's Dazed on hit.
Hallway monsters: not yet collected.

## ROG notes (ascension explains the boss differences)
The book is extracted at A0, so wiki conflicts come from ascension or build, not book errors: Vantom Dismember 26 at A0 and 30 at A5+; Soul Fysh Scream
13 at A0 and 15 at A5+; Waterfall Giant HP 240 at A0 and 250 at A8+; Torch Head Amalgam opens with a 26 hit. Doormaker and Door do not exist in this
build (Act 3 bosses: Aeonglass, Queen, Test Subject), so the wiki's Doormaker entry is from another build. Compare wiki values against the matching ascension only.
