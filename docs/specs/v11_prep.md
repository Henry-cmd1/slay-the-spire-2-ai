# v11 prep during v10 training (Henry, Dec 15: "let research and planning threads work on distillation and moving the workflow to OSC")

Goal: when v10 finishes, v11 starts the same day, on OSC if granted. Nothing here touches the v10 jobs on the ROG (quiet-runner rule: prep work runs on the cloud container or short ROG slots between rounds, never next to a bench or paired-label round).

## Work packages (owner; gate)
| # | Package | Owner | Gate |
|---|---|---|---|
| A | **Teacher wrapper**: runs SpireNet host on the pinned 0.114.0 copy, logs per decision: state (raw host encoding plus our re-encoding), action probabilities, value. Depends on D1 (PLAN.md): hash accepted, 100+100 games reproduce. | ROG (via coordinator) | D1 passes |
| B | **Student architecture** (our entity transformer, size AD 6x256 first; sizing table in PLAN.md) with action-pointer scorer, separate combat/macro heads; pure PyTorch, config-driven, no machine paths. | planning writes spec; ROG or cloud implements | forward/backward test, params and speed table |
| C | **Distillation data + trainer**: KL to teacher probabilities, value regression (HL-Gauss), top-player Codex macro decisions as extra targets, planner combat labels from our archive; held-out fights for D2. Sharded files, resumable. | cloud container (CPU smoke tests) then GPU | D2: within 5 points of teacher |
| D | **OSC workflow**: Apptainer recipe (Python, PyTorch, .NET runtime for the headless runner); game files mounted from Henry's licensed copy, never baked in; Slurm scripts (actor array jobs on CPU nodes, learner on GPU nodes, 7-day walltime, requeue); actor/learner by shared-filesystem shards (trajectory files, checkpoint files, no sockets across nodes at first); config-driven runs; checkpoint every 30 min. Per portability.md rules 1-10. | planning writes the files into `osc/`; speed thread does the Linux runner | Linux runner equivalence gate (saved fights identical to the Windows fast runner) |
| E | **Dual-machine rule**: every v11 script runs unchanged on ROG (Windows) and OSC (Linux): paths from config, `pathlib`, no shell-specific code, tests on both. | all | CI smoke test on Linux in the cloud container |

## Order
1. D skeleton and B spec now (no dependency). 2. C smoke-tested on synthetic data. 3. A when the ROG finishes the SpireNet trial. 4. Linux equivalence gate with the speed thread. 5. First distillation run on the ROG; then the same config on OSC.

## What we need from Henry about OSC
Cluster (Ascend, Pitzer, Cardinal: which has GPUs now; a page said Ascend was decommissioned); project/allocation ID and how he got it (class, research, own); allowed CPU-core-hours and GPU-hours and per-job limits; storage (home, scratch, project quota in TB); whether Apptainer containers and outbound internet (GitHub, pip) are allowed; whether the game files may be copied there (his licensed copy; check OSC policy); how to log in (SSH key; he runs the login, never give us credentials). Until answered, D uses generic Slurm settings.

## Risks
Game licence on shared clusters; actor CPU time dominates; different dll hash on Linux (Linux build of 0.115.0 or the same dll under Mono/dotnet: the speed thread's Linux runner decides); weights licence (private use only).
