# bloxodes.com wiki tables (Mac laptop, 2026-12-15), for the game-book cross-check

- `bloxodes_enemies.json`: 108 enemies (A0 values with A8/A9 changes); compared with the monster book, see `docs/data/monster_book_diff.md`.
- `bloxodes_potions.json`: all 63 potions (name, one-line summary, rarity, character pool, effect text). Page dated 2026-11-01, build not stated.
- `bloxodes_relics_partial.json`: **122 of 296 relics only**. The relics list is paginated by a script (pages 1-6 return overlapping or differently structured HTML), so the remaining 174 were not reachable with `curl`; the rest needs a browser session. Page dated 2026-11-18, build not stated.
- Cards: `/wiki/slay-the-spire-2/cards` returns 404; no card table obtained yet.
Cross-check against `docs/data/game_book/*.json` once it exists on main; the game assemblies win on conflicts. The wiki pages carry no game version, so a difference may be a build difference.
