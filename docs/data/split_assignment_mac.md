# Seed split ROG:Mac = 3:1 (sts2-fastsim tools/split_seeds.py 6c121ea; `plan --start 0 --count 512 --weights rog=3,mac=1`)
The Mac runs **128 of the 512 MEV seeds**, i = 2, 6, 10, ... (every 4th, offset 2; deterministic; `MEV%04d`), for arms in order **E0, R1, R2, R3, E1h** (configs: docs/data/arm_configs.json). The ROG skips these 128.
Seed list: `mac-results:arms/seeds_mac.txt` (indices) . Outputs: `mac-results:arms/<ARM>/<ARM>_mac.json` plus `arms/<ARM>/stamp.json` (Mac runner stamp 51311d0cd659 built from main 45e8861, dll 0dba5816282c6483, net, override, champion, agent_v6/v5 hashes, arm-param hash, rule flags sandpit_floor=5 and kaiser_rocket_first=1). Standard runner at 6 workers; the Mac does not mix with ROG rows from another runner stamp (compare by distribution).

## Results on the Mac's 128 seeds (runner 51311d0cd659, standard; per-seed rows in mac-results arms/)
| arm | valid | score | Act 1 clear | Act 2 boss entries | Act 2 clears | relics at boss entry | elite fights/game |
|---|---|---|---|---|---|---|---|
| E0 | 127 | 2.273 | 81.1% | 24 | 0 | 5.96 | 0.09 |
| R1 | 127 | 2.242 | 80.3% | 21 | 0 | 6.10 | 0.09 |
| R2 | 126 | 2.248 | 79.4% | 23 | 1 | 6.09 | 0.10 |
| R3 | 127 | 2.258 | 81.1% | 22 | 0 | 6.18 | 0.09 |
| E1h | 127 | 2.264 | 81.1% | 23 | 0 | 6.04 | 0.09 |
All arms are within noise of E0 on 128 seeds (se of a score about 0.07); none raises relics beyond +0.2. Arm params and hashes in each `stamp.json`.

## G1a / G1b on the Mac's 128 seeds (runner 51311d0cd659, main 2fee714)
| arm | valid | score | Act 1 clear | Act 2 entries | Act 2 clears | relics at entry | shop relics/entry |
|---|---|---|---|---|---|---|---|
| G1a (save_reach 120) | 127 | 2.252 | 80.3% | 22 | 0 | 6.05 | 0.36 |
| G1b (save_reach 250) | 127 | 2.269 | 80.3% | 23 | 1 | 6.13 | 0.43 |
(E0 on the same seeds: 2.273, 5.96 relics, 0.29 shop relics.) Within noise. M1-M4 blocked: see report (no `.data/macro_bc.pt` on origin; torch not installed on the Mac).
