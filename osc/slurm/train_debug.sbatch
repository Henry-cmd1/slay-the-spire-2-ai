#!/bin/bash
# 20-minute debug job: 1 V100, checks GPU, fp16, container, data path, outbound internet. Cost about $0.03.
#SBATCH --account=PAS3311
#SBATCH --job-name=sts_debug
#SBATCH --time=00:20:00
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8
#SBATCH --gpus-per-node=1
#SBATCH --output=%x-%j.out
set -euo pipefail
# Without these, torch from ~/.local is picked up and crashes (seen on Pitzer, Dec 15).
export APPTAINERENV_PYTHONNOUSERSITE=1
echo "node: $(hostname)"; nvidia-smi -L
SCRATCH_DIR=${SCRATCH_DIR:-/fs/scratch/PAS3311/$USER/sts}
IMG=${IMG:-$SCRATCH_DIR/sts_train.sif}
echo "--- outbound internet (expect failure on compute nodes)"
timeout 10 curl -sI https://github.com | head -1 || echo "NO outbound internet"
echo "--- container + torch + fp16"
apptainer exec --nv --no-home "$IMG" python - <<'PY'
import torch
print("cuda", torch.cuda.is_available(), torch.cuda.get_device_name(0))
x=torch.randn(4096,4096,device="cuda",dtype=torch.float16); print("fp16 matmul ok", (x@x).float().mean().item())
print("bf16 supported:", torch.cuda.is_bf16_supported())
PY
echo "--- data path"; ls -lh "$SCRATCH_DIR"/shards 2>/dev/null | head || echo "no shards yet"
