# OSC workflow (skeleton; see docs/specs/v11_prep.md and docs/specs/portability.md)
Planned files: `container.def` (Apptainer), `slurm/actors.sbatch` (CPU array), `slurm/learner.sbatch` (GPU, requeue), `configs/*.yaml`. Game files are mounted from the user's licensed copy (`GAME_DIR`), never stored here. Nothing runs until access and the Linux runner gate exist.
