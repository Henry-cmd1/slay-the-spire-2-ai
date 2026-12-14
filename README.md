# Slay the Spire 2 AI

An agent that learns to play Slay the Spire 2. It trains against the real game engine running headless (no window, no graphics), using the game files from your own Steam install. The long-term goal is a companion app that reads your screen and recommends the best move: which card to play, which reward to take, what to buy, and which path to take on the map.

**Milestone 1 (current):** a model that reliably beats Act 1 as Ironclad, single player, Ascension 0, on Apple Silicon Macs.

## How it works

```
 Steam install ──► headless runner (.NET, real game rules) ◄──JSON──► Python agent ──► records/ ──► monitor page
```

- **Simulator.** `simulator/setup_headless.py` builds a headless runner from the open-source [sts2-cli](https://github.com/aAltria/sts2-cli-update) project, linked against your installed game assemblies. Every damage number, card effect, enemy AI and RNG roll comes from the real game. One Act 1 attempt takes about 2 seconds.
- **Agent (turn planner).** In combat, the agent searches sequences of plays for the current turn using visible energy, damage, block and enemy intents. It scores each end-of-turn outcome on damage dealt, kills, and projected HP loss, and replans after every action. Outside combat it follows weighted rules for map routing, card rewards, shops, rest sites and Neow.
- **Training (v4 tuner).** The planner's behaviour is controlled by about 20 weights (how much it values damage against HP loss, how much it likes rest sites against elites, how picky it is with card rewards, and so on). Each generation, the tuner plays 12 weight sets on the same 16 fresh seeds, moves toward the best-scoring ones (the cross-entropy method), and then evaluates the new weights on 64 fixed evaluation seeds. The best evaluated weights are kept as the champion.
- **Monitor.** `dashboard/serve.py` serves a local page that starts training and shows checkpoints, the tuner's progress, the current weights, the training log, run history and turn-by-turn replays.

## Quick start

Requirements: macOS on Apple Silicon, Slay the Spire 2 installed through Steam (build `26655341`), Python 3.10+. No Python packages are needed.

```sh
python3 -m pip install -r requirements.txt   # numpy, for the v6 value network
python3 simulator/setup_headless.py          # one-time: downloads the runner source and .NET SDK, then builds
python3 simulator/first_fight.py --smoke --fights 2   # sanity check: plays two seeded fights
python3 dashboard/serve.py                   # monitor at http://127.0.0.1:8765
```

Open <http://127.0.0.1:8765> and click **Start training**. One generation (192 training runs and 64 evaluation runs) takes about five minutes on an 8-core Mac. Tick **Keep training after each generation** to keep going; **Stop after this generation** ends cleanly.

The same trainer runs from a terminal:

```sh
python3 simulator/train_tuner.py --generations 5
```

Setup checks the hash of the installed `sts2.dll` and stops if the game has updated. After a game update, the source patches in `setup_headless.py` may need adjusting.

## Repository layout

| Path | Role |
| --- | --- |
| `simulator/setup_headless.py` | Downloads dependencies and builds the headless runner against the installed game. |
| `simulator/full_run.py` | Runs one seeded game against the runner, records the trace, and recovers from engine states that ignore an action. Also holds the v1 heuristic policy. |
| `simulator/turn_planner.py` | The combat turn search and out-of-combat rules, with every tunable weight in `DEFAULTS`. |
| `simulator/train_tuner.py` | **Current trainer (v4).** Tunes the planner's weights. |
| `simulator/train_combat.py`, `train_boss.py` | Earlier trainers (v3 policy gradient, v2 action policy, v1 strategy bandit), kept for comparison. |
| `simulator/first_fight.py` | Smoke test and an interactive JSON pipe to the runner. |
| `dashboard/` | Monitor server (`serve.py`) and page (`index.html`, `monitor.js`, `replay.js`, `artwork.js`). |
| `rewards/rewards.py` | Card-reward preference baseline fit to your own run history files. |
| `records/` | Models, checkpoints and run summaries. Per-run traces are local only. |

Game assemblies, extracted game text, the .NET SDK, the built runner and per-run traces are never committed. See `.gitignore`.

## Results so far

Act 1 boss clears on the fixed evaluation seeds:

| Policy | Boss clears | Mean floor | Interrupted runs |
| --- | --- | --- | --- |
| v1 strategy bandit | 1/32 | 11.59 | 9 |
| v2 action policy | 1/32 | 10.97 | 4 |
| v3 turn planner | 4/32 | 12.44 | 4 |
| v4 starting weights (v3 planner plus bug fixes) | 7/64 | 12.92 | 0 |

The monitor always shows the latest numbers.

## Monitor details

The monitor ranks runs with victories first, then the highest act and floor reached, then HP. **Replay** opens any evaluation run at its best point; step through floors and turns to see the hand, actions, offers, deck, relics, potions and enemy intents. Card and relic artwork loads from the [Slay the Spire Wiki](https://slaythespire.wiki.gg), so pictures need an internet connection.

For an offline copy of the monitor:

```sh
python3 dashboard/serve.py --snapshot dashboard/training-monitor.html
```

## Known limitations

- Relic purchases crash the current headless build, so the agent never buys relics.
- The turn search approximates card effects and can misjudge interactions (for example, multi-hit cards or effects that trigger on draw).
- Card rewards use a fixed value table, and the agent never removes cards at shops.
- Training targets Act 1 only. Runs stop after the Act 1 boss.

See [ROADMAP.md](ROADMAP.md) for what comes next.

## Credits

The headless runner is [sts2-cli](https://github.com/wuhao21/sts2-cli) by Hao Wu, via the [aAltria/sts2-cli-update](https://github.com/aAltria/sts2-cli-update) fork (MIT). Slay the Spire 2 is made by Mega Crit. This project is unofficial and needs your own copy of the game.
