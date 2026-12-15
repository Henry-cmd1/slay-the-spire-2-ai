# Mac elite_bench PRE-RULE (main ~d17d798, no kaiser_rocket_first; standard runner, 20 per encounter x 2 shuffles)
| act | room | enemies | fights | death | 95% CI | mean HP lost |
|---|---|---|---|---|---|---|
| 1 | Boss | Ceremonial Beast | 40 | 15.0% | 7-29% | 45.7 |
| 1 | Boss | Kin Follower+Kin Priest | 40 | 15.0% | 7-29% | 46.975 |
| 1 | Boss | Kin Priest | 38 | 68.4% | 52-81% | 45.13157894736842 |
| 1 | Boss | Vantom | 40 | 22.5% | 12-38% | 48.65 |
| 1 | Elite | Bygone Effigy | 40 | 7.5% | 3-20% | 14.325 |
| 1 | Elite | Byrdonis | 40 | 0.0% | -0-9% | 16.725 |
| 1 | Elite | Phrog Parasite | 40 | 0.0% | -0-9% | 20.075 |
| 1 | Elite | Wriggler | 40 | 27.5% | 16-43% | 35.15 |
| 2 | Boss | Crusher+Rocket | 40 | 92.5% | 80-97% | 71.575 |
| 2 | Boss | Knowledge Demon | 40 | 90.0% | 77-96% | 62.425 |
| 2 | Boss | Rocket | 30 | 100.0% | 89-100% | 30.133333333333333 |
| 2 | Boss | The Insatiable | 40 | 85.0% | 71-93% | 72.075 |
| 2 | Elite |  | 14 | 64.3% | 39-84% | 37.142857142857146 |
| 2 | Elite | Decimillipede | 38 | 57.9% | 42-72% | 36.73684210526316 |
| 2 | Elite | Entomancer | 40 | 42.5% | 28-58% | 31.2 |
| 2 | Elite | Infested Prism | 40 | 42.5% | 28-58% | 35.375 |

## POST-RULE (kaiser_rocket_first=1, sandpit_floor=5) vs PRE-RULE, side by side
Post-rule stamp: main bf4c543, agent_v6 3d4db321857d50ba, agent_v5 1ce1ce601731679b, runner 6bcc0acfe16b, dll 0dba5816282c6483, net 3c133258bb89, override d86730ab24a2b73b, champion.json 3a26d93991e8a0a6, flags sandpit_floor=5, kaiser_rocket_first=1; 20 per encounter x 2 shuffles, Acts 1-2, 2 workers, standard runner. Pre-rule: main ~d17d798, agent_v6 dcc7466a595728b1 (no kaiser_rocket_first).
| act | room | enemies | n pre/post | death pre | death post | HP lost pre | HP lost post |
|---|---|---|---|---|---|---|---|
| 1 | Boss | Ceremonial Beast | 40/40 | 15.0% | 15.0% | 45.7 | 45.7 |
| 1 | Boss | Kin Follower+Kin Priest | 40/40 | 15.0% | 15.0% | 47.0 | 47.0 |
| 1 | Boss | Kin Priest | 38/38 | 68.4% | 68.4% | 45.1 | 45.1 |
| 1 | Boss | Vantom | 40/40 | 22.5% | 22.5% | 48.6 | 48.6 |
| 1 | Elite | Bygone Effigy | 40/40 | 7.5% | 7.5% | 14.3 | 14.3 |
| 1 | Elite | Byrdonis | 40/40 | 0.0% | 0.0% | 16.7 | 16.7 |
| 1 | Elite | Phrog Parasite | 40/40 | 0.0% | 0.0% | 20.1 | 20.1 |
| 1 | Elite | Wriggler | 40/40 | 27.5% | 27.5% | 35.1 | 35.1 |
| 2 | Boss | Crusher+Rocket | 40/40 | 92.5% | 97.5% | 71.6 | 72.5 |
| 2 | Boss | Knowledge Demon | 40/40 | 90.0% | 90.0% | 62.4 | 62.4 |
| 2 | Boss | Rocket | 30/30 | 100.0% | 100.0% | 30.1 | 30.1 |
| 2 | Boss | The Insatiable | 40/40 | 85.0% | 85.0% | 72.1 | 72.1 |
| 2 | Elite |  | 14/14 | 64.3% | 64.3% | 37.1 | 37.1 |
| 2 | Elite | Decimillipede | 38/38 | 57.9% | 57.9% | 36.7 | 36.7 |
| 2 | Elite | Entomancer | 40/40 | 42.5% | 42.5% | 31.2 | 31.2 |
| 2 | Elite | Infested Prism | 40/40 | 42.5% | 42.5% | 35.4 | 35.4 |

Only Crusher+Rocket changes (92.5% -> 97.5%, 37 -> 39 deaths of 40, within noise); every other encounter is identical game for game.
