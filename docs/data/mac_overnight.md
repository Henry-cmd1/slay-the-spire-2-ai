# Mac overnight report (MacBook Air M3, 6 runners, AC)
_updated 2026-12-15 02:18 local_

All Mac data is a separate pool (`mac-results` branch, `pending-equivalence` labels); not mixed with ROG results until the bench diff passes.

## Seed-search batches (24 seeds each, champion net where stamped)
| hour (local) | batches | seeds | net hash | game dll |
|---|---|---|---|---|
| 12-14 17:00 | 1 | 24 | none | - |
| 12-14 18:00 | 6 | 144 | none | - |
| 12-14 19:00 | 12 | 288 | none | - |
| 12-14 20:00 | 8 | 192 | 3c133258bb89 | - |
| 12-14 21:00 | 5 | 120 | 3c133258bb89 | - |
| 12-14 23:00 | 2 | 48 | 3c133258bb89 | 0dba5816 |
| 12-15 00:00 | 7 | 168 | 3c133258bb89 | 0dba5816 |
| 12-15 01:00 | 1 | 24 | 3c133258bb89 | 0dba5816 |
| 12-15 02:00 | 2 | 48 | 3c133258bb89 | 0dba5816 |

Total published batches: 44 (first 12-14 17:55, last 12-15 02:11).
Thermal: `Note: No thermal warning level has been recorded ; Note: No performance warning level has been recorded ; Note: No CPU power status has been recorded`

## Health log (last 12)
```
23:48 last batch 3 min ago, AC=True, seed_search=True, labels=False
23:48 last batch 3 min ago, AC=True, seed_search=True, labels=False
00:18 last batch 1 min ago, AC=True, seed_search=True, labels=False
00:48 last batch 5 min ago, AC=True, seed_search=True, labels=False
01:18 last batch 35 min ago, AC=True, seed_search=False, labels=True
01:48 last batch 65 min ago, AC=True, seed_search=True, labels=False -> RESTARTED worker
02:18 last batch 8 min ago, AC=True, seed_search=True, labels=False
```

## Produced besides seed batches
- paired labels `mac_20261215T0235Z.jsonl`: 6712 decisions (pending-equivalence, local)
- paired labels `mac_20261215T0549Z.jsonl`: 1251 decisions (pending-equivalence, local)
- docs: monster book patch, move-order check, top-player fight lengths, bloxodes potions/relics (see git log)

## Pools and tags (equivalence CONFIRMED: ROG bench_dump identical on all 76 valid pairs; same build 0.111.1, dll 0dba5816 only)
- Seed-search batches: branch `mac-results`, `seedsearch/<tag>_summary.jsonl.gz` (+ `seedsearch_<tag>.jsonl.gz`), tag `machenrysma00NN`, seeds `SSmachenrysma00NN000xx` (24 per batch, disjoint from ROG tags and the fixed gate seeds). Champion net `3c133258bb89` from batch 0030 on (earlier batches: v5 deck policy, `none`). Per batch `<tag>.net`, and from 0036 `<tag>.build.json`.
- Paired labels: `mac-results:labels/mac_<stamp>.jsonl.gz` + `.meta.json` (pair_labels.py format, reranker=1 untrained = planner, `--seed 71`).
- Codex macro shards: `docs/data/codex_macro_bc/` on main and `mac-results:codex_macro_bc/`.

## Waiting on the ROG
- bench_dump diff (equivalence gate) for publishing the labels
- `docs/data/game_book/*.json` for the cards/relics/potions cross-check
- v10 result for the full evaluation; v11 data generation after v10 wraps up
