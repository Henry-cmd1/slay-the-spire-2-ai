> Superseded: the current roadmap is in [docs/PLAN.md](docs/PLAN.md). Kept for history.

# Roadmap

## Next steps (in order)

1. Let the v4 tuner run for 20+ generations and check that evaluation boss clears rise above the 7/64 starting point.
2. Replace the fixed card-reward value table with a learned deck-building model (rewards, shops, card removal, upgrades), since deck quality is the main limit on Act 1 boss clears.
3. Improve the combat search: exact multi-hit and Strength math, draw and exhaust effects, potion timing, and a two-turn lookahead for boss fights.
4. Extend training past Act 1, then to the other characters and to ascensions.
5. Build the companion app: read the game screen (screenshot capture plus card, relic and enemy recognition), turn it into the same state format the simulator emits, and show the planner's recommendation.

# Background notes

Target single-player Ironclad on Mac first. Run `python3 rewards/rewards.py` to rebuild the first preference model and HTML review from local run histories. It fits a conditional softmax over card IDs and skip. It treats an unpicked three-card group as a skip. It ignores deck context, upgrades, and exceptional reward screens. Its objective is predicting recorded picks.

## Verified so far

- The Apple Silicon runner starts on Steam build `26655341` using the bundled .NET 9 runtime. Save loading is disabled in this build.
- The two-fight Ironclad baseline captures the full Act 1 map, opening event, both fights, and their card offers. It verifies taking a map branch after skipping the first reward.
- A local native replay snapshot reports revision `cc1f9462`, which appears in the installed assembly. The replay still needs action-level decoding and validation.

See [README.md](README.md) for commands and the folder layout.

## Training milestones

1. Extend the seeded smoke tests beyond two fights with a fixed set of paths covering elites, shops, events, and rest sites.
2. Wrap the host in reset(seed), observe(), legal_actions(), step(action). Keep hidden draw order and RNG state private. Record state, chosen action and successor for each decision.
3. Decode the native replay and confirm the replay revision against the simulator build. Compare hands, energy, targets, HP and effects after each action. Track first divergence. Floor summaries alone cannot validate turn order.
4. Inventory every card by character, upgrades and availability. Exercise effects and interactions. Test shuffle, reshuffle and reward generation independently across fixed seeds, eligibility conditions and unlocks. Track unsupported cases per build.
5. Train a legal-action combat policy, then a full-run policy including skip, shops, routing and upgrades. Evaluate on separate seeds against random and heuristic policies using win rate, floor reached, HP loss and uncertainty.
6. Extend the HTML review into a turn inspector. Record a prediction before revealing the real action or outcome. Add screenshot/manual input for live decisions and compare results on real runs.
7. Expand across characters and ascensions with the same regression suite and versioned checkpoints.

Public references: https://github.com/HalfVulpes/sts2ai | https://github.com/aAltria/sts2-cli-update | https://github.com/ptrlrd/spire-codex | https://github.com/boardengineer/RunReplays
