# Relic sources before the Act 2 boss (top-player Codex cohort)

597 runs that reached the Act 2 boss (A10 Ironclad, 6 players). Only relics added before the Act 2 boss floor; the starter relic (Burning Blood) is counted separately.
**Total relics at the Act 2 boss: mean 18.94, median 19, p10 15, p90 23** (starter 0.97 + gained 17.96).

## By source (all runs)
| source | relics | per run | share of gained | Act 1 per run | Act 2 per run | room visits per run | relics per visit |
|---|---|---|---|---|---|---|---|
| elite | 4279 | 7.17 | 39.9% | 2.6 | 2.55 | 7.07 | 1.01 |
| ancient | 2027 | 3.4 | 18.9% | 1.29 | 1.11 | 2.97 | 1.14 |
| treasure | 1716 | 2.87 | 16.0% | 0.91 | 1.0 | 2.98 | 0.96 |
| shop | 1251 | 2.1 | 11.7% | 0.23 | 0.78 | 2.99 | 0.7 |
| event | 1034 | 1.73 | 9.6% | 0.26 | 0.61 | 5.71 | 0.3 |
| unknown->treasure | 204 | 0.34 | 1.9% | 0.14 | 0.1 | 0.35 | 0.98 |
| unknown->shop | 69 | 0.12 | 0.6% | 0.02 | 0.04 | 0.38 | 0.31 |
| rest | 54 | 0.09 | 0.5% | 0.04 | 0.03 | 8.77 | 0.01 |
| monster | 47 | 0.08 | 0.4% | 0.0 | 0.04 | 12.09 | 0.01 |
| boss | 43 | 0.07 | 0.4% | 0.06 | 0.01 | 3.91 | 0.02 |

## By player (skill split: ordered by win rate of the run)
| player | runs | win rate | total mean (median) | gained | ancient | elite | treasure | shop | event | boss |
|---|---|---|---|---|---|---|---|---|---|---|
| tall_strong_guy2014 | 135 | 97% | 20.49 (20) | 19.53 | 3.3 | 8.49 | 2.87 | 2.58 | 1.52 | 0.07 |
| saenn | 138 | 93% | 19.31 (19.0) | 18.36 | 3.52 | 7.21 | 2.93 | 2.06 | 1.9 | 0.08 |
| An | 119 | 92% | 18.98 (19) | 17.98 | 3.55 | 6.65 | 2.87 | 2.42 | 1.89 | 0.04 |
| D_1 | 51 | 92% | 16.61 (17) | 15.61 | 3.24 | 5.88 | 2.75 | 1.43 | 1.75 | 0.04 |
| SphyXius | 90 | 88% | 19.6 (20.0) | 18.6 | 3.3 | 7.77 | 2.92 | 2.24 | 1.72 | 0.13 |
| Buswangc | 64 | 84% | 15.7 (16.0) | 14.75 | 3.31 | 5.44 | 2.81 | 0.88 | 1.53 | 0.06 |

## Notes
- Source = room kind of the floor in `floor_added_to_deck`; `unknown` rooms are resolved through the room's own type (event, or a monster/shop/treasure/elite hiding behind the ? room).
- The export does not say *why* a relic arrived on a floor: relics from events, from elite/boss rewards and from shop purchases are attributed by room, so an event that grants a relic counts as `event`; a relic gained by a card or potion effect mid-fight counts as the fight's room (`monster`/`elite`/`boss`).
- `ancient` includes the Neow choice at floor 1 and the act-start ancients of Acts 2 (Act 3 is beyond the boss). Boss relics from the Act 1 boss count under `boss` (Act 1).
- Our own agent's 6.1 relics is not measured here; compare with the same breakdown on our run logs.
