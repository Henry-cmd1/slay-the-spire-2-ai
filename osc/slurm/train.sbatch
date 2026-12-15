#!/bin/bash
# Config-driven training job, resumable. Resubmit the same script after walltime/preemption; it resumes from the latest checkpoint.
# Usage: sbatch osc/slurm/train.sbatch osc/configs/distill_ad.yaml
#SBATCH --account=PAS3311
#SBATCH --job-name=sts_train
#SBATCH --time=24:00:00
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8
#SBATCH --gpus-per-node=1
#SBATCH --requeue
#SBATCH --signal=B:USR1@300
#SBATCH --output=%x-%j.out
set -euo pipefail
# Without these, torch from ~/.local is picked up and crashes (seen on Pitzer, Dec 15).
export APPTAINERENV_PYTHONNOUSERSITE=1
CONFIG=${1:?config yaml}
SCRATCH_DIR=${SCRATCH_DIR:-/fs/scratch/PAS3311/$USER/sts}
IMG=${IMG:-$SCRATCH_DIR/sts_train.sif}
cd "$SCRATCH_DIR/repo"
# trainer writes a checkpoint every 30 min and on SIGUSR1 (needs the trainer to handle it; see docs/specs/v11_prep.md package C)
apptainer exec --nv --no-home --bind "$SCRATCH_DIR":"$SCRATCH_DIR" "$IMG" \
  python -m sts_train.run --config "$CONFIG" --data "$SCRATCH_DIR/shards" --out "$SCRATCH_DIR/runs" --dtype fp16 --resume
