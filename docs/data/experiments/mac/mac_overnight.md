# Mac overnight report (Mac laptop M3, 6 runners, AC)
_updated 2026-12-15 08:18 local_

All Mac data is a separate pool (`mac-results` branch, `pending-equivalence` labels); not mixed with Windows host results until the bench diff passes.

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
| 12-15 02:00 | 6 | 144 | 3c133258bb89 | 0dba5816 |
| 12-15 03:00 | 5 | 120 | 3c133258bb89 | 0dba5816 |
| 12-15 04:00 | 2 | 48 | 3c133258bb89 | 0dba5816 |
| 12-15 05:00 | 3 | 72 | 3c133258bb89 | 0dba5816 |
| 12-15 06:00 | 7 | 168 | 3c133258bb89 | 0dba5816 |
| 12-15 08:00 | 1 | 24 | 3c133258bb89 | 0dba5816 |

Total published batches: 66 (first 12-14 17:55, last 12-15 08:15).
Thermal: `Note: No thermal warning level has been recorded ; Note: No performance warning level has been recorded ; Note: No CPU power status has been recorded`

## Health log (last 12)
```
03:18 last batch 36 min ago, AC=True, seed_search=True, labels=False -> RESTARTED worker
03:48 last batch 4 min ago, AC=True, seed_search=True, labels=False
04:15 last batch 3 min ago, AC=True, seed_search=True, labels=False
04:18 last batch 6 min ago, AC=True, seed_search=False, labels=True
04:48 last batch 36 min ago, AC=True, seed_search=False, labels=True
05:18 last batch 66 min ago, AC=True, seed_search=False, labels=False -> RESTARTED worker
05:48 last batch 15 min ago, AC=True, seed_search=False, labels=False
06:18 last batch 0 min ago, AC=True, seed_search=True, labels=False
06:48 last batch 8 min ago, AC=True, seed_search=True, labels=False
07:18 last batch 29 min ago, AC=True, seed_search=False, labels=True
07:48 last batch 59 min ago, AC=True, seed_search=False, labels=False -> RESTARTED worker
08:18 last batch 4 min ago, AC=True, seed_search=True, labels=False
```

## Produced besides seed batches
- paired labels `mac_20261215T0235Z.jsonl`: 6712 decisions (pending-equivalence, local)
- paired labels `mac_20261215T0549Z.jsonl`: 1251 decisions (pending-equivalence, local)
- paired labels `mac_20261215T0745Z.jsonl`: 318 decisions (pending-equivalence, local)
- paired labels `mac_20261215T0916Z.jsonl`: 1170 decisions (pending-equivalence, local)
- paired labels `mac_20261215T1150Z.jsonl`: 1073 decisions (pending-equivalence, local)
- docs: monster book patch, move-order check, top-player fight lengths, bloxodes potions/relics (see git log)

## Pools and tags (equivalence CONFIRMED: Windows host bench_dump identical on all 76 valid pairs; same build 0.111.1, dll 0dba5816 only)
- POLICY FIX 2026-12-15 ~11:05Z: batches `...0200` and later, and eval/labels from then on, use runner `6bcc0acfe16b` + `records/v6/params_override.json` (sha d86730ab24a2b73b) + `records/v5/champion.json` (3a26d93991e8a0a6). Batches `...0100`-`0199` and everything earlier ran WITHOUT the override: not champion-policy data.
- RUNNER SWITCH 2026-12-15 ~10:30Z: batches `...0100` and later, eval seeds `MEW*`, and `pending-equivalence-newrunner` labels use runner stamp `aff3656f548d` (Decimillipede/Kaiser Crab stall fix); older batches/labels use `f938cf9c3d02`. Never mix.
- Seed-search batches: branch `mac-results`, `seedsearch/<tag>_summary.jsonl.gz` (+ `seedsearch_<tag>.jsonl.gz`), tag `macworker00NN`, seeds `SSmacworker00NN000xx` (24 per batch, disjoint from Windows host tags and the fixed gate seeds). Champion net `3c133258bb89` from batch 0030 on (earlier batches: v5 deck policy, `none`). Per batch `<tag>.net`, and from 0036 `<tag>.build.json`.
- Paired labels: `mac-results:labels/mac_<stamp>.jsonl.gz` + `.meta.json` (pair_labels.py format, reranker=1 untrained = planner, `--seed 71`).
- Codex macro shards: `docs/data/codex_macro_bc/` on main and `mac-results:codex_macro_bc/`.

## v10 eval part 1 (Mac, 512 fresh seeds MEV0000-0511, standard runner, build 0.111.1, champion net 3c133258bb89)
- 492 valid + 20 runner errors; mean score 1.970 (se 0.038); Act 1 boss cleared 67.1%; deaths/visit: A1 hall 1.3%, elite 7.7%, boss 22.4%; A2 hall 18.0%, elite 46.9%, boss 93.6%.
- The 20 errors are a deterministic stall (17 in the Act 2 Decimillipede elite); 3-runner vs 6-runner reruns identical on 96/100 games, no load artifact. Details: `docs/data/mac_eval512_errors.md`; data `mac-results:eval512/`.

## Waiting on the Windows host
- `docs/data/game_book/*.json` for the cards/relics/potions cross-check
- v10 result for the full evaluation; v11 data generation after v10 wraps up
