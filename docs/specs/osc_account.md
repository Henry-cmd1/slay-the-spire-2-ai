# OSC Pitzer account facts (read-only survey, Dec 14 2026)

Sources: Henry's MyOSC portal (logged in by Henry, read-only) and public OSC docs. No credentials recorded.

## Project / allocation
OSC bills in **dollars**, not core-hour grants. Two active projects:

| Project | Title | Type | Budget remaining (as of Dec 14) | Storage |
|---|---|---|---|---|
| **PAS3311** | BuckAI: Undergraduate Research Using Machine Learning | Academic Project, Ohio State, PI/charge-account owner is not Henry | **$419.85 of $500** (FY from July 1; $71.68 used) | 0.2319 of 0.4883 TB (project space) |
| PAS2137 | Computational Physics (Physics 5810) | class project | $485.23 left, $6.30 used | 0.0008 TB |

PAS3311 also shows a "Standard Annual EDU Credit" of $1,000 (2026-07-01 to 2027-06-30), $893.31 remaining. How it interacts with the $500 budget is unclear; ask OSC or the PI before relying on it.
Usage last 30 days (all projects, all clusters incl. Ascend/Cardinal): about 3,564 + 471 core+GPU hours.
Budgets are set by the project's charge account owner, so Henry cannot raise them himself. Use must match the purpose the PI approved (ML research for BuckAI); use PAS3311 only if that is OK with the PI.

## Rates (Ohio academic, osc.edu service costs page)
- Standard compute $0.003 per core-hour; GPU $0.090 per GPU-hour on top of the cores.
- Per node-hour: Pitzer Skylake standard $0.12, GPU node $0.30; Pitzer expansion (Cascade Lake) standard $0.14, GPU node $0.32.
- Project storage $3.20 per TB-month.
- Rough budget: $419.85 buys about 3,500 standard node-hours (about 140k core-hours) or about 1,300 GPU node-hours (2x V100 each). Ascend/Cardinal rates not listed.

## Pitzer hardware (docs)
- Standard: 224 Skylake 40-core and 340 Cascade Lake 48-core nodes, 192 GB RAM.
- Dual GPU: 32 nodes 40-core, 2x V100 16 GB, 384 GB; 42 nodes 48-core, 2x V100 32 GB, 384 GB.
- Quad GPU: 4 nodes 48-core, 4x V100 32 GB NVLink, 768 GB.
- Large/huge memory: 12 x 768 GB, 4 x 3 TB.
- V100 is the only GPU type on Pitzer (RTX 4060 on the ROG is a newer architecture; V100 is strong on FP64/FP16 only, no FP8).

## Batch limits (Pitzer batch_limit_rules)
- cpu / cpu-exp: 7 days walltime; gpu, gpu-exp, gpu-quad: 7 days; debug and gpudebug: 1 hour; hugemem/largemem: 24 h; longcpu (restricted) 14 days.
- Per user and per project: 576 running jobs, 140 running GPU jobs, 6,480 cores, 1,000 submitted jobs. Max 4 debug jobs.
- Dual GPU nodes allow serial jobs sharing a node (1 or 2 GPUs); parallel jobs get whole nodes.

## Storage
- Home: 500 GB, 1,000,000 files, backed up, not raisable.
- Scratch (/fs/scratch): 100 TB, 25M files, not backed up, files unaccessed for 60 days purged (touching files to dodge it is a violation).
- Project space /fs/ess/PAS3311: shared quota 0.4883 TB (0.2319 used), backed up.
- $TMPDIR: node-local disk (about 1 TB on standard nodes), deleted at job end.

## Containers and network
- Apptainer (Singularity) available on all clusters including Pitzer, no setup; also Podman. Example runs on Pitzer GPU compute node. Do not run heavy work on login nodes.
- Compute nodes: docs say all outbound traffic goes through a NAT (192.148.249.248-251), implying outbound access exists, but destinations are not documented. Not confirmed; test with a tiny debug job (curl to github.com) before depending on it, or pull images and clone on the login node.

## Policy (OSC User Code of Ethics)
- Use accounts only for the purpose the PI specified; use must match project objectives.
- "Playing games for purely recreational purposes" is listed as questionable use. A game-playing AI is research/ML, but frame it as ML research under the BuckAI project and get the PI's OK.
- Respect copyrights and licenses; copying licensed software or data to avoid fees is prohibited, and unauthorized copying or distribution may be a criminal offense. So do not copy the Slay the Spire 2 game files to OSC; the Linux simulator should run on our own reimplementation and data only (check docs/specs/portability.md). Also no wasteful compute and no circumventing charges.
- Run jobs through Slurm only; no jobs were submitted and nothing was changed in this survey.

## Open questions for Henry / PI
1. Does the PI of PAS3311 approve this use, and does the $1,000 EDU credit extend the $500 budget?
2. Compute-node outbound internet: test with a debug job.
3. Home/scratch usage for Henry's own account was not checked (OnDemand or `OSCusage`/`quota` on a login node would show it).
