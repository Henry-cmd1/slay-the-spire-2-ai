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

## Re-plan with the real OSC facts (Dec 15, from docs/specs/osc_account.md)
Pitzer, project PAS3311; about $420 left (maybe +$893 EDU credit); CPU $0.003/core-h, GPU $0.09/GPU-h (V100 16/32 GB, 2-4 per node); 7-day walltime; scratch 100 TB purged after 60 days; project space 0.49 TB; Apptainer yes; outbound internet from compute nodes unverified; recreational game-playing is questionable use (PI approval needed); do not copy licensed game files there now.
**Decision: OSC = GPU training only for now. Actors, teacher games and data generation stay on the ROG and Mac. Data shards go to OSC.**
- Budget: $420 = about 4,600 V100-hours or about 140k core-hours (estimates from the stated prices).
- Distillation (20-50M decisions, 5-10 epochs, AD 4.7M net, V100 fp16 about 8-10k samples/s, guess): about 15-40 GPU-hours = $1-4. The ROG's 4060 can do this too; OSC adds speed and larger nets, not necessity.
- 19M-size student, 3 seeds, ablations: a few hundred GPU-hours = $20-40. Hyperparameter sweeps fit easily.
- RL stage is limited by actor throughput (ROG about 110M decisions/day, Mac about similar order), not by GPUs. 1 B samples = about 4-10 days of both machines; learner cost on V100s about 30-100 GPU-hours. So **$420 is enough for v11 distillation and a first RL stage; it is not enough to fund 15 B-sample actors, and it was never going to be GPU-bound.**
- Where the money would really matter: CPU actors on OSC (140k core-hours is on the order of 20 B decisions if the game ran there). That needs the PI's written OK and a licence check. Do not ask until D1 and v11 BC show it is worth it (decision D3 revised: ask the PI after the student reaches the D2 gate).
- Shards: compact encoding about 0.3-1 KB per decision, 50M decisions = 15-50 GB compressed; copy by scp/Globus to scratch (purged at 60 days, keep the master copy on the ROG/GitHub release or Drive), checkpoints back by the same route. V100 has no bf16: use fp16 with loss scaling; the config holds dtype.
- Unverified: outbound internet on compute nodes (assume none: pre-stage the container, wheels and data on the login node).

## OSC rules from the Dec 15 debug test (osc/README.md)
V100 16 or 32 GB (size for 16 GB), fp16 only; compute nodes have outbound internet; `APPTAINERENV_PYTHONNOUSERSITE=1` and `--no-home` mandatory. **Henry's rule: leave nothing on OSC.** Every OSC run is a closed cycle (upload shards, run, download outputs, verify checksum, run `osc/slurm/finish.sh`); v11 plans OSC jobs as short self-contained runs of at most 24 h whose results are fully downloadable, with the image rebuilt from `osc/container.def` each time (5 min) and checkpoints resumed only within one cycle.
