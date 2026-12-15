# Mac laptop as a second training machine

Hardware: Mac laptop, Apple M3 (4 performance + 4 efficiency cores), 8 GB RAM, fanless, ~85 GB free.
Runner built from the Steam install (hash check passed), two-fight smoke test passes.

## Throughput (scripts/mac_bench.py, v5 policy without net, 150 s per row, AC power)

| Workers | Games/hour | s per game per worker | Errors |
|---|---|---|---|
| 1 | 686 | 5.2 | 2 |
| 2 | 2,223 | 3.2 | 2 |
| 4 | 3,526 | 4.1 | 4 |
| 6 | 5,526 | 3.9 | 1 |
| 8 | 7,056 | 4.1 | 3 |

(The Windows host makes ~15,500 games/hour.) These are 2.5-minute runs: the Air has no fan and will throttle
under sustained load, so the launchd job uses **6 workers** (leaves two cores for the OS, keeps the
runner timing race rare, STATUS.md "CPU overload"). Raise with `MAC_WORKERS=8` when setting up.
With the champion net loaded games are longer, so expect fewer games per hour.

## How it joins without conflicts

- **Work:** `scripts/mac_worker.py` loops `simulator/seed_search.py` batches (24 seeds) with tag
  `mac<host><n>`, so seeds are `SSmac<host>NNNN#####`: disjoint from the Windows host's tags and from the fixed gate seeds.
- **Results:** gzipped summaries and branch runs go to the orphan branch `mac-results` (separate clone in
  `~/sts2-ai/results`). Never main, never `live` (the Windows host force-pushes `live`). Not Drive.
- **Power:** polls `pmset` every 10 s; on battery it kills the batch (redone later) and idles. `caffeinate -ims`
  keeps the Mac awake while on AC.
- **Do not mix** Mac results with the Windows host's in gates: the runner build and load differ.
- **Limit:** `champion_net.json` is not on the `live` branch, so the Mac currently searches with the v5 deck
  policy. To use the v7 champion, copy it to `~/sts2-ai/repo/records/v6/champion_net.json`.

## Commands

```bash
bash scripts/setup_mac_worker.sh          # build, smoke test, install and load the launchd job
touch ~/sts2-ai/mac_worker.stop           # stop after this batch loop
tail -f ~/sts2-ai/mac_worker.log
```
Keep the lid open or use `caffeinate`; closing the lid on AC without an external display sleeps the Mac.
