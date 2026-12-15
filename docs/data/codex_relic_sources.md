# Relic sources before the Act 2 boss (top-player Codex cohort)

597 runs that reached the Act 2 boss (A10 Ironclad, 6 players). Only relics added before the Act 2 boss floor; the starter relic (Burning Blood) is counted separately.
**Total relics at the Act 2 boss: mean 12.79, median 13, p10 10, p90 16** (starter 0.97 + gained 11.82).

## By source (all runs)
| source | relics | per run | share of gained | Act 1 per run | Act 2 per run | room visits per run | relics per visit |
|---|---|---|---|---|---|---|---|
| elite | 3077 | 5.15 | 43.6% | 2.6 | 2.55 | 5.15 | 1.0 |
| ancient | 1431 | 2.4 | 20.3% | 1.29 | 1.11 | 2.0 | 1.2 |
| treasure | 1140 | 1.91 | 16.2% | 0.91 | 1.0 | 2.02 | 0.95 |
| shop | 602 | 1.01 | 8.5% | 0.23 | 0.78 | 1.75 | 0.57 |
| event | 520 | 0.87 | 7.4% | 0.26 | 0.61 | 3.87 | 0.23 |
| unknown->treasure | 147 | 0.25 | 2.1% | 0.14 | 0.1 | 0.25 | 0.97 |
| rest | 40 | 0.07 | 0.6% | 0.04 | 0.03 | 6.24 | 0.01 |
| boss | 37 | 0.06 | 0.5% | 0.06 | 0.0 | 1.0 | 0.06 |
| unknown->shop | 35 | 0.06 | 0.5% | 0.02 | 0.04 | 0.27 | 0.22 |
| monster | 25 | 0.04 | 0.4% | 0.0 | 0.04 | 8.54 | 0.0 |

## By player (skill split: ordered by win rate of the run)
| player | runs | win rate | total mean (median) | gained | ancient | elite | treasure | shop | event | boss |
|---|---|---|---|---|---|---|---|---|---|---|
| tall_strong_guy2014 | 135 | 97% | 13.32 (13) | 12.36 | 2.31 | 5.76 | 1.89 | 1.18 | 0.76 | 0.04 |
| saenn | 138 | 93% | 13.02 (13.0) | 12.07 | 2.5 | 5.07 | 1.96 | 1.06 | 0.97 | 0.07 |
| An | 119 | 92% | 13.2 (13) | 12.2 | 2.55 | 5.33 | 1.91 | 1.08 | 0.97 | 0.03 |
| D_1 | 51 | 92% | 11.06 (11) | 10.06 | 2.18 | 4.29 | 1.76 | 0.57 | 0.8 | 0.04 |
| SphyXius | 90 | 88% | 13.82 (14.0) | 12.82 | 2.33 | 5.71 | 1.96 | 1.36 | 0.97 | 0.13 |
| Buswangc | 64 | 84% | 10.34 (10.0) | 9.39 | 2.34 | 3.64 | 1.89 | 0.28 | 0.61 | 0.06 |

## Notes
- Source = room kind of the floor in `floor_added_to_deck`; `unknown` rooms are resolved through the room's own type (event, or a monster/shop/treasure/elite hiding behind the ? room).
- The export does not say *why* a relic arrived on a floor: relics from events, from elite/boss rewards and from shop purchases are attributed by room, so an event that grants a relic counts as `event`; a relic gained by a card or potion effect mid-fight counts as the fight's room (`monster`/`elite`/`boss`).
- `ancient` includes the Neow choice at floor 1 and the act-start ancients of Acts 2 (Act 3 is beyond the boss). Boss relics from the Act 1 boss count under `boss` (Act 1).
- Our own agent's 6.1 relics is not measured here; compare with the same breakdown on our run logs.
