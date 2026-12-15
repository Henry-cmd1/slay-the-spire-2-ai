# Slay the Spire 2 AI

An agent that learns to play Slay the Spire 2 as Ironclad (single player, Ascension 0). It trains
against the real game engine running headless, built from the game files of your own Steam install.
**Goal: beat the Act 3 boss.** Long-term: a companion that reads your screen and recommends moves.

## Documents

Start at **[docs/README.md](docs/README.md)** (index and reading order). **Training is paused (Dec 15); to resume read [docs/RESUME.md](docs/RESUME.md) (ROG) and [docs/PLANNING_RESUME.md](docs/PLANNING_RESUME.md) (planning).** Main ones:

| File | What it is |
|---|---|
| [docs/STATUS.md](docs/STATUS.md) | Current state: machines (ROG, Mac, OSC), results flow, experiment log |
| [docs/RESUME.md](docs/RESUME.md), [docs/PLANNING_RESUME.md](docs/PLANNING_RESUME.md) | Restart sheets: what is closed, what was in progress, exact commands |
| [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) | Index of closed, kept and invalid experiments with data locations |
| [docs/specs/learned_combat.md](docs/specs/learned_combat.md) | Learned combat route, pending Henry's go |
| [docs/PLAN.md](docs/PLAN.md) | The plan: roadmap v10 to v13 and the app, cadence rules, idea queue |
| [docs/PLANNING_LOG.md](docs/PLANNING_LOG.md) | Dated research and decisions, each graded later |
| [docs/PRINCIPLES.md](docs/PRINCIPLES.md) | Human decision principles mapped to features and checks |
| [docs/RESEARCH.md](docs/RESEARCH.md) | Survey of other Slay the Spire AIs and papers (also RESEARCH_MODELS, RESEARCH_SPIRENET) |
| [docs/SUGGESTIONS.md](docs/SUGGESTIONS.md) | Henry's suggestions and how each was handled |
| [docs/specs/](docs/specs/) | Specs for queued work (reranker, route scorer, build migration, v11 prep, ...) |
| [osc/README.md](osc/README.md) | GPU-only training path on the Ohio Supercomputer Center (prepared, not submitted) |

## Where it stands (2026-12-15)

Measured on the fixed runner (512 seeds, after the Kaiser Crab fix; earlier Act 2 numbers were inflated):

| Version | What changed | Result |
|---|---|---|
| v4 | Turn planner with ~20 tuned weights | Act 1 boss 7/64 |
| v5/v6 | Card values, shop/rest rules, small value network for card choices | score 1.86 |
| v7 | Deep ensemble value network (GPU) for card rewards and shops | score 1.899, Act 1 boss 63%, Act 2 boss 0/496 |
| v7 + elite avoidance (champion) | Path rule: avoid elites, prefer ? rooms and shops | score **2.118-2.128**, Act 1 boss 73%, Act 2 boss 2/496; flat since gen 60, self-play loop stopped |
| v8/v9 tooling | Fight gym and bench, matchup model, seed search, Rewind Doctor death analysis | measurement and data tools |
| v10 (in progress) | Learned combat net: behaviour cloning of the planner (87.4% top-1), then paired-label improvement and a residual reranker | gated on the fight bench, then 512 seeds |
| v11 to v13 (planned) | v11 distill SpireNet plus Spire Codex player data (GPU training on OSC), v12 search, v13 combine | see docs/PLAN.md |

Reference: average human Ironclad A0 players die in 2.8% of Act 2 hallway fights (we: 18%); the best
human players win about 90% at Ascension 10. Long-term target: 90% at Ascension 10.

Rules: one unproven change at a time, gated on 512 paired seeds or the fight bench; a change is
adopted or dropped within a day; no training on an unchanged design; each version changes
something structural.

Compute: the ROG laptop trains (RTX 4060); a MacBook Air is a second game-playing worker (`scripts/mac_worker.py`,
results on the `mac-results` branch); the `sts2-fastsim` runner pool speeds up games; OSC is for GPU-only training.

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
| `simulator/v8_loop.py`, `publish_live.py`, `worker.py` | Continuous loop, GitHub publishing, job worker. |
| `simulator/combat_bc.py`, `combat_v8.py`, `reranker.py`, `fit_rerank.py`, `pair_labels.py`, `pile_features.py` | v10 learned combat net: behaviour cloning, features, residual reranker, paired labels. |
| `simulator/rewind.py`, `summit.py`, `audit.py`, `monster_book.py` | Death analysis, Act 3 search, pre-training audit, monster data. |
| `scripts/` | Worker setup and health (`setup_rog.ps1`, `setup_mac_worker.sh`, `mac_worker.py`, `health_sampler.py`, `sync_monitor_files.sh`). |
| `osc/` | Slurm scripts, container recipe and notes for GPU-only training on OSC. |
| `dashboard/`, `simulator/monitor_data.py`, `scripts/health_sampler.py` | Web monitor (GitHub Pages), its data files and the machine-health sampler. |
| `docs/` | Status, plan, logs, research, specs and reference data (`docs/data/`). |

Game assemblies, the .NET SDK, the built runner, traces, networks and raw training data are never
committed.

## Credits

The headless runner is [sts2-cli](https://github.com/wuhao21/sts2-cli) by Hao Wu, via the
[aAltria/sts2-cli-update](https://github.com/aAltria/sts2-cli-update) fork (MIT). Slay the Spire 2 is
made by Mega Crit. This project is unofficial and needs your own copy of the game.
