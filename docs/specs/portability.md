# Design for portability: training on a Linux GPU cluster (Ohio Supercomputer Center)

Henry (Dec 14): he may get access to OSC (many GPUs). Not now; **design v11 and later so the move is easy**, and do not port anything yet. Facts used here come from OSC's public
pages and should be rechecked when access exists: Slurm batch system, GPU partitions with long walltime (the Ascend page listed 7 days for GPU, 4 days CPU-only, a 1-hour debug and a
1-day preemptible partition; that cluster is described as decommissioned, so check the current clusters), nodes with 4 GPUs and 88 cores, per-user limits around 32 GPUs and 704 cores, and
Apptainer (not Docker) for containers. Compute nodes often have limited or no internet.

## Would it help?
Yes, later. Our limit today is the single RTX 4060 (about 4,200 training samples/s for a 4.7 M-parameter net, specs sizing table) and 20 CPU threads (4.3 games/s). A cluster changes
the size class: A100/H100 give 10-30x the training throughput (the 1.3-6.7 B decisions AlphaDefect used become days, not months), and many-core nodes give 10-50x the game rate. Both
matter: game generation is the bottleneck first, training second. It also lets us use the bigger sizes (XL 8x320) and many parallel seed-ladder and summit searches. It does not
help before v11: v10 is limited by design, not compute.

## Rules to follow from now on (cost almost nothing)
1. **No machine-specific paths or tools in code.** All paths come from one config (`paths.py` + a config file); no Windows-only calls (`unthrottle`, GHelper, scheduled tasks) outside a `platform/` shim;
   `pathlib` everywhere; line endings and shell scripts work on Linux; Python and .NET versions pinned in one `requirements` and one `global.json`.
2. **A container recipe** (Apptainer definition file) with Python, PyTorch, the .NET runtime and our code, built from the repo, and a run script that works the same on the ROG (WSL or Docker) and on a cluster.
   **Game files are not in the image or the repo**: the runner reads them from a mounted folder; Henry copies his own installed game to the cluster storage (check the Steam terms and OSC policy before doing so; this is his call).
3. **Linux runner test:** build and run the headless runner on Linux (the cloud container is Linux, and the MacBook gives a second platform). Equivalence gate: replay 50 saved fights from `bench_set_v2` with the same actions and shuffles; states must be
   identical to the ROG's at every step, and bench A-vs-A = 0. Platform differences (floating point, file ordering, culture settings) show up here, so do it early and rerun at each runner change. Every log keeps `runner_stamp` plus the OS.
4. **Actors and learner split by files, not sockets.** Game workers (CPU nodes, or many cores on any node) write **columnar shards** (the `archive/shards.py` format: memory-mapped columns, vocab files, content-addressed) with a manifest; the learner reads
   shards from shared storage and writes checkpoints. No network between nodes is needed, which fits batch queues; the GPU inference server is optional and per-node.
5. **Batch-job friendly training:** every long job saves an atomic checkpoint (model, optimizer, step, RNG, data cursor) every 15-30 minutes, handles SIGTERM (Slurm sends it before the walltime ends), and **resumes with one command**; jobs are
   shorter than the walltime and requeue themselves (array jobs or `--requeue`); preemptible partitions then cost nothing. The ROG already needs this for reboots.
6. **Config-driven runs:** one YAML per experiment (model size, data shards, steps, seeds, bench set); run id and git commit recorded; results written to a run folder and summarised to a small JSON that can be pushed to GitHub (the monitor reads it). Never rely on a notebook or a live process.
7. **Throughput hygiene:** mixed precision (bf16/fp16), `torch.compile` optional, batched inference, data loader prefetch with pinned memory (already in `shards.py`), and a benchmark script that prints samples/s and decisions/s per device, so a new machine is characterised in minutes.
8. **Data movement:** datasets stay in shards with manifests; code and docs in GitHub; large files by Globus/rsync/Releases from the login node (compute nodes may have no internet, so download Spire Codex data and models beforehand). Keep the dataset small enough to copy: shards of old data are compacted, not deleted.
9. **Scale-out search tools:** Summit, Rewind and seed-ladder workers are independent per seed or per checkpoint; write them as "work queue of items, results as shard files" so 500 cores do 500 items with no coordination code.
10. **Multi-GPU only when needed:** single-GPU first; if a model needs more, use PyTorch DDP via `torchrun` behind one flag; no architecture depends on it.

## When access exists (first day)
Request a small allocation, copy the repo and the game folder, build the container, run the Linux runner equivalence gate, run the benchmark script, run one array job of 200 fight rollouts, and one resumable 2-hour training job; then plan the first cluster-scale run (v11 BC + PPO) with the turning-point rule (Cadence 8) per run.
