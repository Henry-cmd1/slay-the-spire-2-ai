# Repo cleanup and layout plan (Henry, Dec 14)

Status: docs side done (docs/README.md index, README refreshed). Code moves and branch deletion
are for the ROG thread, **only at a safe point between gates, never during a running generation**.

## 1. Branches (ROG: `gh` signed in as Henry-cmd1; the planning cloud proxy refuses deletes)
Delete (all merged to main, nothing unique): `research/next-changes`, `plan/v9`, `plan/v9-infra`,
`plan/cadence`, `plan/summit-sprint`, `plan/pro-data`, `plan/archive-ladder`, `plan/archive-answers`,
`plan/principles`, `plan/efficiency`, `plan/keep-learning`, `plan/audit`, `plan/cleanup`,
`log/baseline-elite`, `log/codex-profile`, `log/deep-study`, `log/elite-rule`, `log/human-benchmark`,
`log/rebaseline`, `log/v9-step1`, `docs/backlog-readme`, `docs/suggestions`.
Command: `git push origin --delete <name>` for each. **Keep** `main`, `live` (monitor feed),
and `monitor/rebuild` until the monitor thread says it is merged. Turn on "automatically delete
head branches" in the repo settings so this does not recur.

## 2. Root files
- `ROADMAP.md`: v4-era list, superseded by docs/PLAN.md. Add a first line pointing there, move the
  "Background notes / Verified so far" to `docs/history/ROADMAP_v4.md`.
- `rewards/rewards.py` (first preference model from local run histories): move to `tools/rewards/`.
- `scripts/`: keep; add a one-line `scripts/README.md` per script.
- `dashboard/`: keep (monitor); `records/`: only small result summaries stay in git, large data
  goes to the archive / Releases (see ARCHIVE.md).

## 3. Code layout (proposed, applied in one commit by the ROG)
```
simulator/            engine, runner, state: engine.py paths.py setup_headless.py full_run.py first_fight.py
  agents/             turn_planner.py combat_model.py combat_v8.py agent_v6.py deep_net.py value_net.py features.py
  training/           train_v5.py train_v6.py train_tuner.py train_combat.py train_boss.py tune_v7.py v8_loop.py worker.py
  tools/              gym.py bench.py matchup.py seed_search.py rewind.py fight_search.py fight_report.py compare.py inspect_run.py
  data/               codex_profile.py codex_top.py monitor_data.py publish_live.py
  audit.py            pre-training audit (docs/specs/audit.md)
tests/                bench A-vs-A, determinism, runner smoke tests
```
Rules for the move: (a) `git mv` so history is kept; (b) a package `__init__.py` per folder and
a compatibility shim at the old module paths for one version (`from simulator.agents.turn_planner
import *`) so the running worker, job files and the monitor keep working; (c) update imports and
the paths in the docs in the same commit; (d) run the smoke test (one game, one fight bench pair,
bench A-vs-A) before and after, identical results required; (e) never move during a generation or
a gate; do it right after a gate verdict, and tell the planning thread the commit id.
