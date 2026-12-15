# RESUME (paused by Henry on 2026-12-16 ~03:40 local; all jobs stopped, machine idle)

Read this first when work restarts. Everything below is committed on `main`; large local data is mirrored in
`C:\Users\jiang\sts2-backup\20261216\` (see "Where things are").

## Restart checklist
1. Re-enable the worker only if Henry wants the old v8 loop (it is NOT needed for v11 work):
   `Enable-ScheduledTask -TaskName "SpireAI Worker"`, and delete `records-local\v8_loop.stop` first.
   (The v11 work below runs as foreground Python jobs, no task needed.)
2. `cd C:\Users\jiang\slay-the-spire-2-ai; git pull --rebase origin main`; `cd C:\Users\jiang\sts2-fastsim; git pull`
   (fastsim main has --horizon, --graded-weight, --override-se, lookahead, the `extra` fix 9dd6751).
3. Check the standard runner stamp is still `454e88d72dfa-3fb1fa1b` (`python -c "from full_run import RUNNER_STAMP"` in simulator/).
   Never mix rows with other stamps (the Mac is `51311d0cd659-0dba5816`).
4. Heartbeat for the monitor (optional): `python simulator/v10_heartbeat.py --set step="..."`.

## Champion (unchanged, nothing new was promoted)
- Policy: agent_v6 on the v5 champion net `champion_net.json` sha256 prefix `3c133258bb89` (25 MB, in the Drive records folder
  `...\SpireAI\records\v6\`, copy in the backup folder), `champion.json` `04cf44cde61e`, plus params override `docs/data/params_override.json`
  (`avoid_elites 1.0`) and defaults `sandpit_floor 5`, `kaiser_rocket_first 1` (boss rules found this week).
- Baseline E0 (512 paired whole games MEV0000-0511, stamp 454e88d72dfa-3fb1fa1b): score 2.256, Act 1 clear 77.8%, Act 2 clear 2.56%,
  85 Act 2 boss entries, OUR transplant arm 13.5-15.9% (boss fights from our own entry decks, 20 shuffles each).
- Guards for any change: score >= E0 - 0.05, Act 1 clear within 3 pts, Act 2 clear above 2.56%. One change at a time, 512 paired seeds.
- Live branch `live` was NOT updated this pause (champion weights unchanged; `publish_live.py` needs Henry's approval for weights).

## Closed (do not rerun without a new idea; numbers in docs/PLANNING_LOG.md and docs/data)
- Macro imitation of human picks (card/rest/ancient BC, lambda prior 0.25-2.0 on 128 seeds): every weight loses; DAgger card labels: split-half corr 0.355, champion's pick already beats alternatives (+0.058 readiness), closed.
- Elite policies E1/E2/E3/E1h, relic arms R1-R3, gold arms G1a/G1b, smith/rest arms W1-W3, B1 (heal before Act 1 boss <95%: neutral), UP1/UP2 (route to rest sites for upgrades: no gain in count, -0.02/-0.04 score).
- Boss rollout search with graded value (Insatiable graded loss 66.7 -> 64.2, deaths 43/43; Knowledge Demon 78.3 -> 76.6, deaths 36/36; Kaiser Crab with --delta 0.3: loss 87.8 -> 84.2, deaths 47 -> 45 of 48; the default target-rate calibration searched nothing on Kaiser): below the +8 pts / -6 HP bar; dropped where death > 85%.
- Elite graded search (gym specs): Decimillipede 31->26%, Prism 35->30%, Entomancer 38->37% deaths (bar 8 pts): small but real, below bar.
- Two-turn lookahead (Decimillipede): -5.2 and 0.0 pts: closed. Horizon cut mode (h3 agreement 82%, step ratio 0.57): fails the 85%/0.5 bar.
- Kin Priest "alone" deaths (69.7%) are an entry-HP effect (100% below 40 HP, 11% above 60), not a play bug.

## In progress when paused
- **HS1 (live Act 2 hallway-fight search)**: `simulator/live_search.py` (HallSearch, TurnSearch subclass: paired rollouts, override only above 1 se, per-fight rollout budget) wired into `arm_eval.py` as arms HS1/HS1b/HS1c. Pilot 24 seeds: 2.2x wall time for HS1c. A first 512-seed run of HS1c (**INVALID, do not cite**: score 2.211, Act 1 77.9%, Act 2 clear 3.13%, OUR 19.1%) is **NOT VALID**: it was run with the FASTSIM hook set for the whole process, which also switched the game runner (relics at entry 7.77, 0.62 elite fights per game: a different game), so it has no paired baseline. Fix before rerunning: either run the E0 baseline under the same FASTSIM env too, or apply the hook only to the rollout Engine (not the game runner in `full_run.practice`).
- **ES1** (E1h-style elite policy + live search): not started; bound: elites are visited 0.09/game, so it can only matter if the policy visits them.
- **Act 2 elite log rules** (Decimillipede, Infested Prism, Entomancer), then Knowledge Demon heal timing: not started. Bench numbers: docs/data/elite_bench_rules_v3.json.
- **Fight net on search targets** (planner step c): only if a search arm passes; expert-iteration spec in docs/specs/v11_next.md.
- Low priority queue: r16 student inference bench (`python infer\bench_infer.py --clients 48 --requests 300 --rows 8 --model student --wait-ms 2`, plain and `FASTSIM_INFER_HALF=1`, in sts2-fastsim); 4a rerun on the new stamp; v10 full eval (docs/specs/v10_full_eval.md); 0.115.0 migration (docs/specs/build_migration.md); Seeker Strike second-prompt stall; rebuild the standard runner when idle; Wriggler elite and THE_KIN_BOSS specs do not build from gym saves (gym_specs.py).

## Resume order
1. Fix and rerun HS1c (baseline E0 under the same environment; 512 seeds; guards above; wall time <= 2x).
2. Act 2 elite log rules, one at a time, then Knowledge Demon heal timing.
3. If (1)+(2) do not lift Act 2 clear above 4% within 3 days of compute, make the fight net (expert iteration on search outputs, docs/specs/v11_next.md) the main line; the Act 2 wall needs a stronger fight player.

## Commands
- Whole-game arm (512 seeds + OUR transplant), from `simulator/` (arms in `arm_eval.py` ARMS; outputs `.data/elite/<ARM>_v3.json` + `.specs.jsonl`):
  `python arm_eval.py --arm E0 --seeds 512 --workers 18 --out ../.data/elite/E0_v4.json`
  `python transplant_run.py --arm our --upgrades 1 --specs ../.data/elite/E0_v4.specs.jsonl --template ../.data/gym/saves/GY516690492_2_16.json --shuffles 20 --workers 18 --out ../.data/transplant/our_E0_v4.json`
- Boss/elite rollout search (fastsim): `python tools/rollout_search.py --main C:/Users/jiang/slay-the-spire-2-ai --specs <specs.jsonl> --template <act-2 save> --encounter THE_INSATIABLE_BOSS --shuffles 2 --workers 16 --fights 6 --target-rate 0.3 --limit 40 --fast-replay --dedupe --graded-weight 60 --k2 12 --override-se 1.0`
  Elite specs from our gym saves: `python simulator/gym_specs.py --out .data/elite/gym_specs.jsonl --per 40`.
- Elite bench: `FASTSIM=1 PYTHONPATH=C:\Users\jiang\sts2-fastsim\hook python tools\elite_bench.py --main C:\Users\jiang\slay-the-spire-2-ai --workers 16 --per-encounter 20 --shuffles 4`.

## Where things are
- Repo (all code, specs, results): `main`; result files indexed in docs/EXPERIMENTS.md (rollout search results in docs/data/experiments/rollout_search/, plus elite_bench_rules_v3, transplant tables, models/macro_bc.pt in docs/data/).
- Local data (not in git) mirrored to `C:\Users\jiang\sts2-backup\20261216\`: elite/ (arm rows and specs: E0..UP2, HS1c, pilots), transplant/, boss_logs/ (incl. kin.json), dagger/ (label smoke and K=4 noise run), v11/ (planner shards, student BC runs), upg/, gym/ (4,265 entry-state saves), seedsearch/, champion/ (net + json), pinned/, hum_all.jsonl, macro_bc.pt, v10_status.json.
- Specs/plans: docs/specs/v11_next.md (planner entry 45+), docs/PLANNING_LOG.md, docs/data/params_override.json, docs/data/arm_configs.json.
