# eval512 runner errors and the load test (Mac laptop, 2026-12-15, build 0.111.1 dll 0dba5816, net 3c133258bb89, standard runner)

## 1. The 20 runner errors are a deterministic stall, not a load artifact
All 20 had `error = "Repeated unchanged state: combat_play"` (the same combat state returned after the agent's action, until the repeat guard stopped the game).
| Where | Seeds (chunk) | Count |
|---|---|---|
| **Act 2 Elite, enemy Decimillipede** | MEV0067, 0100, 0132, 0133, 0144, 0149, 0202, 0203, 0209, 0215, 0231, 0302, 0313, 0324, 0437, 0439, 0458 | **17** |
| Act 2 Elite, Ceremonial Beast | one of the above | 1 |
| Act 2 Boss, Rocket (Crusher/Rocket) | MEV0162 | 1 |
| Act 1 Boss | MEV0328 | 1 |
Rerun of exactly these 20 seeds (6 workers, same policy and net): **18 of 20 error again with the same message at the same fight, with identical scores**; 2 did not reproduce (MEV0162 and MEV0344 both ended in a defeat, scores differ from the first run: whole games are not bit-repeatable, see replay-unsafe events).
The Decimillipede fight is where the stall is: 22 plays, no HP change, then repeated state. This looks like an engine/agent interaction in that fight (Decimillipede has three segment parts that the monster book lists with no HP), not CPU load; the Windows host should look at what the agent plays there (target choice, an unplayable action, or the segment mechanic).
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

## 3. After the Windows host's runner fix (Kaiser Crab audio NRE, Decimillipede Node.GetIndex stub)
Mac rebuilt the runner from main d616d1a: new runner stamp **aff3656f548d** (old f938cf9c3d02; the Windows host's is fddecd80de21-3fb1fa1b, stamps differ by platform). Two-fight smoke test passes.
- `bench_dump` 50 fights x 2 on the new runner: **100/100 rows identical to the old Mac runner's output** (and so to the Windows host's old output); the Windows host's new bench output was not on origin to diff.
- The 20 eval512 error seeds on the new runner: **18 now complete** (defeats at later floors, scores mostly 2.94), **2 still error** ("Repeated unchanged state: combat_play": MEV0302 at the Act 2 boss, MEV0328 at the Act 1 boss; MEV0328 failed before too).
- The worker now runs the new runner: seed batches `...0100` and later, eval seed prefix `MEW`, labels in `pending-equivalence-newrunner` (not published until the Windows host's new-runner diff passes). Old-runner data stays as is.

## 4. Same seeds on the new runner, paired with the Windows host (docs/data/experiments/mac/mev512_rog_fixed_runner.json)
Mac runner aff3656f548d, dll 0dba5816, net 3c133258bb89, `ab_test` arm A `{}`, seeds MEV0000-0511, load 4.0-4.8 at 6 workers; Windows host runner 454e88d72dfa-3fb1fa1b.
| | n valid / errors | mean score (se) | Act 1 cleared | Act 2 cleared |
|---|---|---|---|---|
| Mac old runner (first run) | 492 / 20 | 1.970 (0.038) | 67.1% | 3 |
| **Mac new runner** | **510 / 2** (MEV0328 Act 1 boss, MEV0302 Act 2 boss) | **2.024 (0.037)** | 69.2% | 5 |
| Windows host fixed runner | 508 / 4 | 2.226 (0.035) | 77.2% | 8 |
Paired per seed: Mac new vs Mac old +0.025 (se 0.013), 456 of 492 games identical (the fix only changes the games that stalled); **Mac new vs Windows host -0.195 (se 0.043), only 20 of 507 pairs identical**; Mac old vs Windows host -0.240 (se 0.044).
Death per visit on the Mac new runner: A1 hallway 1.3%, elite 7.0%, boss 20.0%; A2 hallway 17.3%, elite 36.7%, boss 92.1%.
**The Mac and Windows host do not play the same policy.** Bench fights match exactly (bench_dump 100/100 on both runners), but whole games share almost no seeds' outcomes: `train_v6.base_policy()` reads `records/v5/champion.json` (in git) **plus `records/v6/params_override.json`, which is not in git** (the v7-deck-builder retune adopted after a paired test). The Mac has no `params_override.json`, so it plays the v5 parameters without the override; the Mac's seed-search "champion" and all its eval numbers are for that weaker policy. Fix: the Windows host publishes `records/v6/params_override.json` (small) to the repo or `live`, the Mac copies it into `records/v6/`, and eval/seed batches are rerun and stamped with its hash. Until then do not compare Mac whole-game numbers with the Windows host's, and do not treat Mac seed-search batches as champion-policy data.

## 5. With the override (records/v6/params_override.json = {"avoid_elites": 1.0}, sha d86730ab24a2b73b; records/v5/champion.json sha 3a26d93991e8a0a6)
Mac runner **6bcc0acfe16b** (main e613bf5+), dll 0dba5816, net 3c133258bb89, seeds MEV0000-0511, load 5.0-6.3 at 6 workers. `bench_dump` 50x2 on this runner: 100/100 identical to `bench_replay_rog_50_fixed_runner.jsonl` (the Windows host's file was made on the previous runner build; no file for this exact build).
| | valid / errors | mean score (se) | Act 1 cleared | Act 2 cleared |
|---|---|---|---|---|
| Mac, no override (runner aff3656f548d) | 510 / 2 | 2.024 (0.037) | 69.2% | 5 |
| **Mac, with override** | **508 / 4** (MEV0130, 0303, 0328, 0344) | **2.235 (0.034)** | **77.6%** | **8** |
| Windows host fixed runner | 508 / 4 | 2.226 (0.035) | 77.2% | 8 |
Paired per seed: Mac(override) minus Windows host **+0.009 (se 0.013)**, 508 pairs, **81 identical**; Mac(override) minus Mac(no override) +0.204 (se 0.044), 80 identical.
Means, clear rates and error counts now agree with the Windows host within noise, so the missing override was the policy difference. Only 16% of games are identical seed by seed (the Mac matches itself on 93% across runner builds): whole-game outcomes are **statistically equivalent but not seed-for-seed reproducible across platforms** (the engine's non-draw RNG, events and replay-unsafe parts differ between Windows and macOS); pair Mac and Windows host results by distribution, not by seed.
Death per visit (Mac with override): A1 hallway 0.8%, boss 17.9%; A2 hallway 18.1%, boss 90.6% (elites are now avoided: A1 elite 34 visits).
Mac batches `...0200` and later use this policy and runner; earlier batches (no override) are not champion-policy data.
