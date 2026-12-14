# Slay the Spire 2 AI

An agent that learns to play Slay the Spire 2 as Ironclad (single player, Ascension 0). It trains
against the real game engine running headless, built from the game files of your own Steam install.
**Goal: beat the Act 3 boss.** Long-term: a companion that reads your screen and recommends moves.

Current state and the full experiment log: [docs/STATUS.md](docs/STATUS.md). Research notes and the
ranked list of next changes: [docs/RESEARCH.md](docs/RESEARCH.md).

## Where it stands (2026-12-14)

| Version | What changed | Ceiling (game score: ~1 per act climbed) |
|---|---|---|
| v4 | Turn planner with ~20 tuned weights | Act 1 boss 7/64 |
| v5/v6 | Card values, shop/rest rules, small value network for card choices | 1.86 |
| v7 | Deep ensemble value network (GPU) for card rewards and shops | **2.12**: Act 1 boss 72%, Act 2 boss 4%, Act 3 boss not yet |
| v8 (building) | Separate play and deck models linked by a matchup evaluator; fight gym, fight bench, per-seed deck search | in progress |

Rule since v8: a version that stops improving at its gate for a few cycles is replaced by a
fundamental change, not trained longer. Each change is tested on its own.

## How it works

```
 Steam install ──► headless runner (.NET, real game rules) ◄──JSON──► Python agents ──► GitHub `live` branch ──► monitor
```

- **Simulator.** `simulator/setup_headless.py` builds a headless runner from the open-source
  [sts2-cli](https://github.com/aAltria/sts2-cli-update) project against your installed game. Every
  number, card effect, enemy AI and RNG roll is the real game's. A full game takes ~10 s; games run
  in parallel, one runner process each. Save loading is patched in, so a fight can be replayed
  exactly from a checkpoint, and a seed with the same actions replays exactly.
- **Play model.** `simulator/turn_planner.py` searches plays for the current turn and scores the
  outcome (damage, kills, HP the rest of the fight should cost). v8 adds learned corrections trained
  in the fight gym (`gym.py`: saved hard fights, each candidate play replayed with the same shuffles).
- **Deck model.** `simulator/agent_v6.py` + `deep_net.py`: card rewards, shops and removals scored
  by a GPU-trained ensemble predicting the run's outcome. v8 adds `matchup.py` (how well this deck
  beats each monster and the act boss) and `seed_search.py` (replay a seed with every card option
  and keep the best).
- **Training loop.** `simulator/v8_loop.py` runs nonstop on the training PC: self-play generation
  with a GPU fit and a champion gate, per-seed deck search, matchup data and fit. It restarts itself
  after updates, crashes and reboots (scheduled task + `~/spireai_supervisor.pyw`).
- **Measuring.** `ab_test.py` (paired whole-game A/B on common seeds; use 512 seeds, 192 cannot see
  changes under ~0.1) and `bench.py` (paired per-fight HP and deaths on saved fights: the fast,
  precise gate for combat changes).

## Viewing results (any browser or phone)

**Monitor:** a private claude.ai page built from `dashboard/` (only the owner can open it). It shows
whether training is running, the training computer's CPU/GPU/memory/temperatures/fans, every model
version's score, how far the 128 test games get, and game-screen replays of the three best games
with every card reward, shop and path the AI was offered.

The training PC force-pushes a small snapshot (~2 MB) to the `live` branch every few minutes
(`simulator/publish_live.py`; `simulator/monitor_data.py` builds the monitor's `monitor/` files and
replays). An hourly scheduled task copies that folder into the Claude project's files
(`scripts/sync_monitor_files.sh`), where the private page reads it; opened from any static server
instead, the page reads the branch straight from GitHub. Nothing runs on the Mac. `scripts/health_sampler.py` on the training PC adds the machine readings (CPU temperature and
fan speed need LibreHardwareMonitor with its web server on). `python3 dashboard/serve.py` serves the
same page locally if wanted. Only scores, replays and hardware numbers are published: no host
name, user name or file path.

## Quick start (training computer)

Requirements: Slay the Spire 2 on Steam, Python 3.10+, `pip install -r requirements.txt`
(numpy; torch with CUDA for GPU fits). Windows or macOS.

```sh
python simulator/setup_headless.py                 # one-time build of the runner
python simulator/first_fight.py --smoke --fights 2 # sanity check
python simulator/v8_loop.py                        # continuous training
python simulator/ab_test.py --seeds 512 --b '{"skip_margin": 0.03}'   # paired A/B of a change
python simulator/bench.py --fights 600 --b '{"q_net": 1}'            # per-fight gate for combat changes
```

`config.json` (not committed) holds `records`, `game_dir` (if Steam is not found) and `workers`.

## Repository layout

| Path | Role |
| --- | --- |
| `simulator/setup_headless.py` | Builds the headless runner against the installed game (with save loading). |
| `simulator/full_run.py` | Plays one seeded game; recovery from stuck states; fight-search hook. |
| `simulator/engine.py` | Minimal client for one runner process (replays, rollouts). |
| `simulator/turn_planner.py`, `agent_v5.py`, `agent_v6.py` | Combat planner and the full-game agent. |
| `simulator/deep_net.py`, `train_v6.py` | Value ensemble and the self-play trainer with the champion gate. |
| `simulator/matchup.py`, `seed_search.py`, `gym.py`, `bench.py`, `fight_search.py` | v8 pieces (see above). |
| `simulator/v8_loop.py`, `publish_live.py`, `worker.py` | Continuous loop, GitHub publishing, older job worker. |
| `dashboard/`, `simulator/monitor_data.py`, `scripts/health_sampler.py` | Web monitor (GitHub Pages), its data files and the machine-health sampler. |
| `docs/STATUS.md`, `docs/RESEARCH.md` | Status, experiment log, next steps. |

Game assemblies, the .NET SDK, the built runner, traces, networks and raw training data are never
committed.

## Credits

The headless runner is [sts2-cli](https://github.com/wuhao21/sts2-cli) by Hao Wu, via the
[aAltria/sts2-cli-update](https://github.com/aAltria/sts2-cli-update) fork (MIT). Slay the Spire 2 is
made by Mega Crit. This project is unofficial and needs your own copy of the game.
