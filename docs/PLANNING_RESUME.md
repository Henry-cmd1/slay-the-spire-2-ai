# Planning thread resume sheet (paused Dec 15, 19:40Z by Henry)
Machine/ops resume steps are in docs/RESUME.md (ROG thread). This sheet is the planning side.

## State at pause
- Champion = v7 planner + value net, avoid_elites 1.0, boss rules ON (sandpit floor 5, Rocket-first). Reference (ROG, fixed runner, 512 paired seeds): score 2.244-2.256, Act 1 clear 77.6-77.8%, Act 2 boss clear 2.56%, OUR transplant 13.5-15.9%.
- Closed with results in PLANNING_LOG: reranker, learned combat net v10, gate 4a/4b, E1/E1h elites, R1-R3 relic arms, G1a/b gold, W1-W3 smithing, UP1/UP2 routing, B1 boss heal, M1-M4 human BC, lambda prior, DAgger on cards, boss rollout search, two-turn lookahead.
- Unfinished when paused: ES1 (E1h + live elite search), HS1 (live search on Act 2 hallway fights, was being built; its first 512-seed HS1c run is INVALID: mismatched runner, FASTSIM hook switched the game runner, no paired baseline), log rules for Act 2 elites (Decimillipede, Prism, Entomancer) and Knowledge Demon heal timing, Kaiser Crab search rerun at delta 0.3, 4a rerun on fixed runner (low), 0.115.0 migration (build_migration.md).
- Open Henry decisions: (1) go for the learned combat route (docs/specs/learned_combat.md) after ES1/HS1/log rules if Act 2 clear is still < 4%; (2) OSC: PI approval and his own login (osc/PI_NOTE.md), nothing runs there until he is back; (3) SpireNet parked. Mac was turned off by Henry.
- Data caveats: whole games are not bit-repeatable across machines, compare by distribution; paired tests within one machine only. Codex relic counts were bugged twice and corrected (Act 2 boss entry: humans 12.8 vs ours 6.1); mark numbers unverified until a second query agrees. HUM transplant on corrected specs: 39.0% with upgrades, 14.8% without, OUR 15.9%.

## First steps on resume
1. Read docs/RESUME.md, PLAN.md section "When the planner is the ceiling", PLANNING_LOG entries 36-49, specs/v11_next.md, specs/learned_combat.md.
2. Ask the coordinator to restart the ROG queue in this order: ES1 and HS1 (512 paired each), then the Act 2 elite and Knowledge Demon log rules, then the grading gate.
3. When those report: if Act 2 clear is still < 4%, put the learned combat go/no-go to Henry (cost: 3 days build, 12+ days training, displaces the queue).
4. Keep SUGGESTIONS.md current and end each report to Henry with "how your suggestions were handled".
5. Speed thread: re-run the deferred r20 throughput run (fight gym serving, estimates in specs/learned_combat.md "Serving constraints") before sizing the learned-combat budget.
