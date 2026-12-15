# Monster book patch: blank damage values filled from the game code (A0)

`docs/data/monster_book_patch.json` holds, per monster and move id, the damage and hit count the book left blank (the extractor stored the
property name instead of the number). Values are Ascension 0 (last argument of `GetValueIfAscension`), read from the decompiled `sts2.dll`
(`scripts/book_patch.py`, run on the Mac laptop; the decompiled code stays local).

| Monster | Move | A0 damage x hits | Wiki (bloxodes) |
|---|---|---|---|
| Calcified Cultist | Dark Strike | 9 x1 | 9 |
| Damp Cultist | Dark Strike | 1 x1 | 1 |
| Gas Bomb | Explode | 8 x1 (death blow) | 8 |
| Sewer Clam | Jet | 10 x1 | 10 |
| Sneaky Gremlin | Tackle | 9 x1 | 9 |
| Entomancer | Spear! | 18 x1 | 18 |
| Devoted Sculptor | Savage | 12 x1 | 12 |
| Slimed Berserker | Furious Pummeling | 4 x4 | 4x4 |
| The Lost | Eye Lasers | 4 x2 | 4x2 |
| Waterfall Giant | Pressure Gun | 20, +5 after every use | 20 |
| Waterfall Giant | Explode | the Steam Eruption power total: Pressurize adds 15, every other move adds 3 | |
| Axebot | Hammer Uppercut | 14 x1 | not compared |
| Punch Construct | Fast Punch | 5 x2 | not compared |
| Tough Egg | Nibble | 4 x1 | not compared |
| Tracker Ruby Raider | Hounds | 1 x8 | not compared |
| The Forgotten | Dread | 13 + the Forgotten's current Dexterity (Debilitating Smog moves 2 Dexterity from the player) | not compared |

All 10 wiki-vs-book gaps from `monster_book_diff.md` are now settled, and the code agrees with the wiki on every one. Four more blanks (not in the
earlier diff because the wiki was not compared on them) are filled too. Ascension effects live in the same lines of code (first argument).
Waterfall Giant's other moves at A0: Stomp 15, Ram 10, Pressure Up 13, Pressurize adds 15 Steam Eruption. "The Lost Eye Lasers" in the wiki is monster `TheLost`.
