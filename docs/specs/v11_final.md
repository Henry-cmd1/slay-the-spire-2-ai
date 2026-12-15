# v11 final plan and budget (Dec 15, 14:50Z)

Henry approved building v11 now, in parallel with planner fixes (boss rules, relic/gold arms). Gates already running keep running. No OSC use (waits for Henry, PI approval, his login). SpireNet stays parked.

## What v11 is
Macro-first student plus the existing planner as the combat player.
- Student: entity-token network (deck, relics, potions, map, monster book), separate heads for card reward, shop, rest/smith, event, route, potion; per-card deck counts as input; engine-computed consequences as features; value head. Plan details in v11_design_notes.md.
- Stage 1, behaviour cloning on Codex top-player macro decisions (35k decisions, 70%+ win players; held-out agreement already card_reward 55%, rest 85%). Plug in at play time and measure on the whole game.
- Stage 2, PPO for the macro heads only, planner plays every fight: failure-driven restarts from saved states at Act 2 and Act 3 boss entries and hard elites, sampled by [p(1-p)]^3, KL anchor to the BC student (kickstarting), value warm-up first.
- Boss rules (sandpit floor, Rocket-first) stay on. The planner is not retrained in v11.

## Does it help? (honest)
The transplant test says our Act 2 boss decks win 16% against 51% for top-player decks played by the same planner, so the deck gap is the largest single lever, and macro decisions are what v11 changes. Expect gain mostly in boss readiness (relics, removals, card quality). Guess, not evidence: Act 2 clear from 2.6% to 5-10% for the BC student, more after PPO. It will not be "much better" at the first gate; the big jump needs PPO against the real objective. Risk: BC cards from humans who also play combat better than our planner, so some picks may not fit our play. That is why Stage 2 grades on our own whole-game results.

## Budget (ROG, Mac helps with evaluation only)
| Step | Cost | Stop / grade |
|---|---|---|
| Student build and plug-in (BC, 4060) | build 1 day, training 2-6 h | Gate G1: 512 whole-game seeds paired vs champion; score no worse than -0.05, Act 1 clear within 3 points |
| Boss-readiness grade | 512 seeds on both machines | G2: boss entries with relics and deck score up, Act 2 clear > 2.56%, OUR transplant arm > 15.9% |
| PPO macro heads with restarts | 3 days ROG, about 110M decisions/day, learner on GPU | stop at the turn: no gain in 2 consecutive checkpoints (512-seed gate each ~12 h) or a better redesign; hard cap 5 days |
| Mac | evaluation seeds and actor data when idle | |
Report build time, training time and gain per training hour per stage.

## Order of work for the ROG thread
1. Student architecture and BC trainer from specs; held-out agreement per decision type.
2. Plug into agent_v5 behind a flag (`macro_student`), per-head switches so each head is added one at a time (cards, then shops/rests, then route).
3. G1 gate per head, then G2.
4. Audit before PPO: log check, bug scan (as with the no-boss bug), seeds identical, error rate under 1%.
5. PPO stage only after G2 passes for at least one head.
Priority conflict: gate runs for E1h and gold arm keep their machine slots; BC training uses the GPU only, so it does not block the CPU runners.

## Not in v11
OSC runs, combat net, rollout search (v12), SpireNet distillation.
