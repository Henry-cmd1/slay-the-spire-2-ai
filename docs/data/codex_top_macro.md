# Top-player macro summaries (658 A10 Ironclad runs, 6 top players, 83.6% wins)

Source: `simulator/codex_macro.py` -> `docs/data/codex_top_macro.json`. Answers questions 2, 3 of docs/specs/top_player_questions.md in part.
Caveats: the run export has the path taken, not the map options, so "elite share" is the share of fight nodes that were elites at a given HP,
not a choice probability. HP before = current - healed + damage taken. Elite share is also not independent of path shape (elites are
placed by floor). Not answered here (need replays or card tables): block density, cycle time.

## Rest site (the clearest result)
| Act | HP < 40% | 40-60% | 60-80% | >= 80% |
|---|---|---|---|---|
| 1 heal / smith | 63.5 / 36.2 | 14.9 / 83.7 | 1.4 / 98.8 | 1.6 / 97.0 |
| 2 heal / smith | 68.2 / 34.4 | 27.4 / 72.1 | 4.8 / 94.0 | 2.6 / 97.3 |
| 3 heal / smith | 83.1 / 20.2 | 61.1 / 38.9 | 30.5 / 66.4 | 6.8 / 92.9 |

Top players smith above 40% HP in Acts 1-2 and above 60% in Act 3 almost always; they heal below 40% about two thirds of the time.
Compare our rest rule (heals more) before changing anything; gate any change on 512 seeds.

## Elite share of elite + hallway fights, by HP before the fight
Act 1: 52.5% (<50% HP), 50.9% (<70%), 23.2% (<85%), 36.4% (>=85%). Act 2: 50.5 / 55.5 / 37.4 / 30.4. Act 3: 43.4 / 51.4 / 32.5 / 33.4.
Reading: no sign that top players avoid elites at low HP (they are not rarer there). The high shares below 70% HP mean elites are
fought and then healed or smithed through, which fits the HP margin they carry. Needs the map options to say more.
