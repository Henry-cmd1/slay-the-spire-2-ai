#!/bin/bash
# Run by Henry on OSC AFTER downloading the outputs. Usage: osc/slurm/finish.sh <expected_manifest_sha256>
# Deletes everything this project put on OSC, but only if the outputs' manifest hash equals the hash Henry computed on the downloaded copy.
set -euo pipefail
EXPECT=${1:?sha256 of runs/MANIFEST.sha256 as computed on the downloaded copy}
SCRATCH_DIR=${SCRATCH_DIR:-/fs/scratch/PAS3311/$USER/sts}
[ -f "$SCRATCH_DIR/runs/MANIFEST.sha256" ] || { (cd "$SCRATCH_DIR/runs" && find . -type f ! -name MANIFEST.sha256 -exec sha256sum {} + | sort -k2 > MANIFEST.sha256); }
ACTUAL=$(sha256sum "$SCRATCH_DIR/runs/MANIFEST.sha256" | cut -d' ' -f1)
if [ "$ACTUAL" != "$EXPECT" ]; then echo "MISMATCH: outputs on OSC differ from the downloaded copy. Nothing deleted."; exit 1; fi
squeue -u "$USER" -h | grep -q . && { echo "Jobs still queued/running: cancel them first. Nothing deleted."; exit 1; }
rm -rf "$SCRATCH_DIR"
rm -f "$HOME"/sts_*.out 2>/dev/null || true
echo "Removed $SCRATCH_DIR. Remaining under scratch for this project:"; ls -la "$(dirname "$SCRATCH_DIR")" 2>/dev/null || true
du -sh "$HOME" 2>/dev/null || true
