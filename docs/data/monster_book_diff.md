# Monster book vs community wiki

Book = `docs/data/monster_book.json` (game assemblies, ascension 0). Main wiki source: https://bloxodes.com/wiki/slay-the-spire-2/enemies
(108 enemies, base = A0 values with the A8/A9 changes listed per move; saved as `docs/data/wiki_notes/bloxodes_enemies.json`). The check is
`scripts/wiki_vs_book.py` (needs the two bloxodes pages parsed to enemies.json). Boss and elite pages of
https://slay-the-spire-2.pages.dev (guide, EA data) were read first and are in `monster_wiki.json`. mobalytics.gg has names and images only;
untapped.gg and metabot.gg did not load automatically.

## Result: the book and the wiki agree at A0
- **HP:** all 93 monsters present in both have identical A0 HP ranges (min and max). 0 differences.
- **Attack damage and hit counts:** the wiki lists 157 per-move A0 values (from its "Ascension Changes" lines); **147 equal the book**.
  The other 10 are book gaps, not contradictions: the book has no numeric damage for the move (empty or computed in code).
  Cultist Dark Strike (wiki 9, Damp Cultist 1), Gas Bomb Explode 8, Sewer Clam Jet 10, Sneaky Gremlin Tackle 9, Waterfall Giant Pressure Gun
  (wiki 20 at A0; book stores a code expression), Entomancer Spear! 18, Devoted Sculptor Savage 12, Slimed Berserker Furious Pummeling 4x4,
  The Lost Eye Lasers 4x2. These are scripted or Strength-scaled moves worth filling from the engine.
- **Earlier boss differences were ascension effects**, not book errors (the first pass compared A0 book values with A8/A9 wiki values):
  Vantom Dismember 26 (A0) / 30 (A9); Soul Fysh Scream 13 / 15; Waterfall Giant HP 240 / 250 (A8); Kaiser Crab HP 199/189 at A0 on the
  pages.dev guide vs the book's 209/199 is the exception to re-check (the bloxodes page agrees with the book).
- **Names:** wiki "Assassin/Axe/Brute/Crossbow/Tracker Raider" = book RubyRaider; Hatchling = Byrdpip; "Test Subject #C14" = TestSubject.
  Wiki only: The Merchant, Mysterious Knight and Decimillipede segments have no HP in the book (event / part monsters).
- **Doormaker + Door** (pages.dev boss guide) do not exist in this build; Act 3 bosses are Aeonglass, Queen, Test Subject (ROG, from the assemblies).
- **Torch Head Amalgam** opens with a 26 hit in the book; the wiki lists Tackle and Weak Tackle without that value (move names unmatched).

## Elites
Mechanics on the pages.dev elite guide (Phrog Parasite spawns Wrigglers, Skulking Colony Hardened Shell, Terror Eel stun threshold, Decimillipede segment
revival, Entomancer Dazed on hit) are worth confirming in the book's `branches` and phase events; HP and move numbers agree (above).

## Open
- Move order (transition rules) was compared by name only for bosses; hallway move patterns ("Cycles through ...") can be checked automatically the same way as damage; not done yet.
- Fill the 10 numeric gaps above from the engine, then the book is complete against the wiki.
