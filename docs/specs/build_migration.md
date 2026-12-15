# Plan: move to the newest game build (0.115.0) and keep older builds pinned

The maintainer (Dec 15): train our model on the newest game version too. Facts found: the newest public build is **0.115.0 (beta branch, published Dec 11)** and the studio calls it the last planned patch before the year-end break, so it should stay current for weeks.
Its listed changes touch Necrobinder, The Fool, one monster (Fossil Stalker) and Dread unlocks; nothing listed for Ironclad cards or relics, but monster, relic and event numbers must be re-extracted anyway.
Our machines: the Mac is on 0.111.1, the Windows host's `sts2.dll` is on some other build (to be read), SpireNet's v2.1 weights need 0.114.0 (its host refuses other dll hashes), SpireAdvisor supports 0.115.0 and 0.114.0, Spire Codex pro replays are 0.109-0.115 and their build label must match ours to replay (PRO_DATA.md).
Everything build-specific (saves, bench sets, archives, tables, labels) must carry the dll SHA-256 and the version label from now on; mixing builds is an error.

## Step 0 (do now, minutes, before anything updates): freeze and pin
1. **Turn off automatic updates for the game on both machines** (Steam, game Properties, Updates: only update when launched) so nothing changes under a running job.
2. **Copy the current game folder** (the assemblies the runner reads) to `pinned/<version>-<sha8>/`, outside the repo and git, with a text file of version label, `sts2.dll` SHA-256, date. Keep one pinned copy per build we have used. These copies replay old games and old saves exactly; they are also the only way to run SpireNet v2.1 (0.114.0) later: if no machine has 0.114.0, obtain it by Steam's beta branch selector or a depot download of that manifest (the maintainer's decision; this uses his own account and game).
3. Record the build (version, dll SHA) in `docs/STATUS.md` and in every `runner_stamp` (already stamped; confirm it includes the dll hash).

## Step 1: choose and install the target
- Target = **0.115.0** (latest; matches the newest pro data and SpireAdvisor). The beta branch must be selected in Steam (Properties, Betas). Install on the Windows host first, then the Mac (the Mac should end on the same build as the Windows host so their results mix).
- The runner builds from the installed assemblies (`setup_headless.py`, sts2-cli): rebuild it; check the engine patches still apply (event wait patch, the CanvasItem and Vector2I stubs, load_save); fix what broke.

## Step 2: re-establish trust (gates, in order; each a pass/fail)
1. Runner smoke: 10 games finish; the audit's check 1-3, 5, 6, 9 pass.
2. **Fast runner equivalence:** the old gate again (200 saved fights, then bench A-vs-A) on the new build; the fast runner stays off until it passes.
3. Determinism: whole-game replay pairs (audit check 8) and the event probe rerun; the replay-unsafe event list is rebuilt (it is build-specific).
4. **Re-extract the monster book and the game book** (`monster_book.json`, `game_book/*.json`) from the new assemblies; diff against the old tables and list every changed row in `docs/data/build_diff_0.114_to_0.115.md`; verify rows against the live engine (the game book harness).
5. **Rebuild bench_set_v2 saves** on the new build (quota collection; old saves are valid only on the old build and stay with it); re-run bench A-vs-A (0 difference).
6. **Re-baseline** the champion planner (and the elite rule and the reranker checkpoint) on 512 seeds, quiet runner: this is the new reference row; the old build's numbers stay as history, not as baselines.
7. Audit full run; FAIL blocks training as usual.

## Step 3: what moves and what does not
- **Models:** the planner is rules; its weights carry over. The value nets (deck, matchup) and the reranker are trained on build-specific data: they keep working as warm starts (Cadence 10) but must be **re-fitted on new-build data**; check how far the old fit is off with a held-out set from the new build before retraining.
- **Labels and archives:** old-build data stays in the archive with its build stamp and is used for training only if its row/tables match the new build for the cards and monsters involved (a build-diff filter), or down-weighted; never used for exact replay on the new build.
- **Pro data:** replay verification works only when the replay's build label equals ours (v0.115.0 now); this is a benefit of the move.
- **SpireNet:** its host and weights need 0.114.0. Keep a second install or pinned copy of 0.114.0 for teacher games; check the releases page for a 0.115 weight set; our own games run on 0.115.0. Teacher data from 0.114.0 is usable as demonstrations only at the level of actions and values for states we can re-encode, so prefer a 0.115 weight set if one appears.

## SpireNet needs 0.114.0 on the Windows host (added Dec 15)
- Mac check (`docs/data/spirenet_eval.md`): SpireNet v2.0 to v2.2 weights (newest v2.2, Dec 4) run only on game **0.114.0**, `sts2.dll` SHA-256 `ddceb87905b6096deb7be975922e24a53992453675df26df545b1c46b1826c5d`; their host refuses any other dll. No 0.115.0 weight set exists. The M3 Mac cannot run it (needs Windows/Linux x64 with CUDA), so the trial moves to the **Windows host**.
- Our main target is 0.115.0 (newest), so one update does NOT cover both: we need **two separate folders on the Windows host**: main game (0.115.0, our runner) and `pinned/0.114.0-ddceb879/` (SpireNet only, never used for our training data).
- Keep the 0.114.0 copy outside the Steam library path our runner reads; verify its dll SHA before use. Trial = 100 games A0 + 100 games A10 on a quiet machine, then replay equivalence of 20 wins on our engine (0.114.0 vs our books). Downloading and running their binaries and weights needs the maintainer's OK (given by "distill their model", assumed to cover the repo's MIT code and release weights; no contact with the author).
- **the maintainer's Steam steps:** (1) turn off auto-update for the game; (2) copy the current folder to `pinned/<version>-<sha8>/`; (3) for 0.115.0: Properties, Betas, pick the beta branch, let it update; (4) for 0.114.0: if Betas lists an older-version branch use it into a spare library folder, else a depot download of that manifest with his own login (steamcmd or DepotDownloader) into its own folder. This is his decision; it uses his account.

## Timing (clean boundary)
Migrating discards build-bound saves and labels, so do it early. Order: Step 0 immediately (it costs nothing); finish the **first paired-label round** of the reranker to confirm direction (about 2 hours); then freeze rounds, do Steps 1-2 (estimate 6-10 hours: install, rebuild, quota saves, 512-seed re-baseline), and resume rounds on 0.115.0 with a short refit. If the first round shows the reranker does not move the bench, migrate at once.
Do not run a long training job across a build switch. Each job records the build; the monitor shows the build on every result.

## Open items for the maintainer
Steam beta branch opt-in (needed for 0.114/0.115); whether to keep a second machine or folder on 0.114.0 for SpireNet; disk space for pinned copies (a few GB each).

## Platform hashes (Dec 15, from the pinned builds)
Both machines are v0.111.1 (Steam build 26655341, commit cc1f9462) but `sts2.dll` differs: Windows host (Windows) 3fb1fa1b..., Mac 0dba5816.... Likely a platform build difference, not a version difference. Rules: (1) Mac and Windows host data stay in separate stamped pools until the cross-machine bench diff passes; (2) SpireNet's 0.114.0 hash ddceb879... may be a platform-specific hash too: on the Windows host the Windows 0.114.0 dll will probably NOT equal it, so the trial must first check whether their host accepts the Windows hash (their README lists one hash); if it refuses, that is a D1 blocker to report, not to patch around.

## Update Dec 15 (03:20Z): 0.114.0 cannot be fetched
Steam offers only public (0.111.1) and public-beta (0.115.0, build 27301894, dll 395dc110...). No 0.114.0 branch; older manifests are not reachable without a depot-hash source. 0.115.0 is on the Windows host at `C:\SpireNet\game_beta`, pinned for migration. **Decision:** (1) the SpireNet trial on 0.114.0 is dropped for now; (2) migrate our own work to 0.115.0 as planned; (3) SpireNet route = wait for or find a 0.115 weight set (their weights followed each patch: v1 for 0.113.1, v2 for 0.114.0; SpireAdvisor already lists 0.115.0), and meanwhile use their open code and docs for the recipe; (4) a host port to 0.115.0 is a one-day time-boxed attempt only if no weight set appears within a week: update the host's build constants and vocab by their own mechanism (MIT code), never bypass the hash guard blindly, and accept the result only if 100 A10 games reproduce within 3 points and 20 wins replay-verify; (5) the Windows host checks the spirenet and spire-advisor releases and branches for 0.115 now and once a day (cheap).

## Whole games on the fast runner (the maintainer, Dec 15)
After round-2 labelling the Windows host moves whole games and benches to the fast runner. Rules: (1) **new reference row**: re-baseline the champion (512 seeds) on the fast runner at the switch; numbers from the old runner stay as history and are never compared with fast-runner numbers (stamp `runner=fast|std` on every result, the monitor shows it). (2) The equivalence gate was 200 saved fights; 12 of 200 (6%) differ on event-page choices, so the fast runner is exact for fights but not for event handling. Before trusting whole-game results: list the 12 (match them against `replay_unsafe_events.json`), decide per event whether the fast runner's choice is wrong or only differently racing, and fix or add them to the avoid list; add a **paired whole-game check** (same 128 seeds, same policy, both runners): paired score difference must be inside noise (|diff| < 2 SE) with the event differences accounted for. (3) On the build migration the gate repeats on 0.115.0 with both parts (200 fights; whole-game pairs). (4) Reranker rounds and benches on saved fights are unaffected (A-vs-A exact); only whole-game numbers (512-seed gates, 4a/4b) carry the new baseline.
