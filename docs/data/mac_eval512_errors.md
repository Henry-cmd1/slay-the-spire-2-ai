# eval512 runner errors and the load test (MacBook, 2026-12-15, build 0.111.1 dll 0dba5816, net 3c133258bb89, standard runner)

## 1. The 20 runner errors are a deterministic stall, not a load artifact
All 20 had `error = "Repeated unchanged state: combat_play"` (the same combat state returned after the agent's action, until the repeat guard stopped the game).
| Where | Seeds (chunk) | Count |
|---|---|---|
| **Act 2 Elite, enemy Decimillipede** | MEV0067, 0100, 0132, 0133, 0144, 0149, 0202, 0203, 0209, 0215, 0231, 0302, 0313, 0324, 0437, 0439, 0458 | **17** |
| Act 2 Elite, Ceremonial Beast | one of the above | 1 |
| Act 2 Boss, Rocket (Crusher/Rocket) | MEV0162 | 1 |
| Act 1 Boss | MEV0328 | 1 |
Rerun of exactly these 20 seeds (6 workers, same policy and net): **18 of 20 error again with the same message at the same fight, with identical scores**; 2 did not reproduce (MEV0162 and MEV0344 both ended in a defeat, scores differ from the first run: whole games are not bit-repeatable, see replay-unsafe events).
The Decimillipede fight is where the stall is: 22 plays, no HP change, then repeated state. This looks like an engine/agent interaction in that fight (Decimillipede has three segment parts that the monster book lists with no HP), not CPU load; the ROG should look at what the agent plays there (target choice, an unplayable action, or the segment mechanic).
Effect on the numbers: 17 of 512 games (3.3%) are cut at an Act 2 elite, so Act 2 results are biased low-and-short; the eval512 summary leaves them out as errors, which also removes the Act 2 games that would have continued to the Act 2 boss.

## 2. Load test: 100 games at 3 runners vs the same seeds (MEV0000-0099) at 6 runners
| | 6 runners (load 3.9-5.3) | 3 runners (load 2.8-4.9, nothing else running) |
|---|---|---|
| valid / errors | 99 / 1 | 99 / 1 |
| mean score (se) | 2.096 (0.085) | 2.066 (0.086) |
| Act 1 cleared | 71.7% | 69.7% |
| deaths Act 1 boss | 22/93 | 24/93 |
| deaths Act 2 elite / boss | 6/16, 11/13 | 7/17, 10/12 |
**96 of 100 games are identical** (score and status); the 4 that differ (MEV0000, 0009, 0061, 0080) move in both directions, within the known whole-game nondeterminism. **No sign of a load artifact** that cuts bosses short or raises the error rate at 6 runners on this machine (runners 6 on 8 threads); the mean differs by 0.03, a third of one standard error.
Data: `mac-results:eval512/rerun_errseeds_6w.json`, `eval512/rerun_3w/MEV_0000_0099.json` and `compare.json`, `error_seeds.json`.

## 3. After the ROG's runner fix (Kaiser Crab audio NRE, Decimillipede Node.GetIndex stub)
Mac rebuilt the runner from main d616d1a: new runner stamp **aff3656f548d** (old f938cf9c3d02; the ROG's is fddecd80de21-3fb1fa1b, stamps differ by platform). Two-fight smoke test passes.
- `bench_dump` 50 fights x 2 on the new runner: **100/100 rows identical to the old Mac runner's output** (and so to the ROG's old output); the ROG's new bench output was not on origin to diff.
- The 20 eval512 error seeds on the new runner: **18 now complete** (defeats at later floors, scores mostly 2.94), **2 still error** ("Repeated unchanged state: combat_play": MEV0302 at the Act 2 boss, MEV0328 at the Act 1 boss; MEV0328 failed before too).
- The worker now runs the new runner: seed batches `...0100` and later, eval seed prefix `MEW`, labels in `pending-equivalence-newrunner` (not published until the ROG's new-runner diff passes). Old-runner data stays as is.
