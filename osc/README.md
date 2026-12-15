# OSC GPU-only training path (ready, NOT submitted)
Status: prepared Dec 15. **Nothing is submitted until Henry has PI approval and logs in himself** (we never hold credentials).
Scope: GPU training from data shards only. **No game files, no actors, no .NET on OSC.** Cost target: a few dollars (Pitzer GPU $0.09/GPU-h).

## Steps (Henry runs, or pastes into his terminal)
1. PI approval (see `PI_NOTE.md`). 2. Build the image on a machine with Apptainer or on OSC login node: `apptainer build sts_train.sif osc/container.def` (outbound internet needed only for this build; compute nodes probably have none: build and pip-install on the login node). 3. Copy repo, image and shards to `/fs/scratch/PAS3311/$USER/sts` (`scp`/Globus; scratch purges after 60 days, so keep masters on the ROG). 4. `sbatch osc/slurm/train_debug.sbatch` and read the output. 5. If the debug job passes: `sbatch osc/slurm/train.sbatch osc/configs/distill_ad.yaml`.

## Debug test plan (about $0.03)
GPU visible; fp16 matmul works (V100 has no bf16; the script prints it); container runs with `--nv`; outbound internet check (curl); shard directory readable. Expected cost under $0.10. Fail cases: no GPU on the debug queue (use the `--partition` OSC suggests), image build fails (build elsewhere, copy the .sif), internet blocked (expected, fine).

## Shards
Compact files from the ROG: 50M decisions = 15-50 GB compressed; split in 1 GB parquet shards with a manifest (sha256, build stamp, dll SHA). Upload with `rsync --partial` or Globus; checksum on arrival.

## Cost guard
Per job `--time` caps spend (24 h x 1 GPU = $2.16). Do not request more than 1 GPU until the debug job and one real run are checked. Check balance with `OSCusage` before and after.

## Patent / licence
We train on our own data, our own code and MIT-licensed material; no weights from restricted sources go there. SpireNet weights (no licence statement) are not used. The game files stay off OSC. No patents are involved that we know of; this is not legal advice.
