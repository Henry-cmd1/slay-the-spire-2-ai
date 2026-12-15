# Spec: residual reranker (plan B for v10 parity, and the base for paired-label learning)

Written 2026-12-14 night while the Windows host is paused (nothing restarts until the maintainer says so). Ready to build the moment the Windows host resumes.

## Why
Pure imitation failed parity (+5.94 HP per fight, PLAN.md "Parity result and the fix"): the net chooses from scratch and its errors compound. The reranker keeps the planner and **adds a learned correction**, so
parity holds by construction and every improvement is measured as a change from a known-good player. It is also the clean answer to v8 round 0's failure: `agent_v5.q_blend` already adds a learned action value to
the planner's score, and it was worse (-0.14 / -0.18 / -0.06 at q_weight 1 / 3 / 0.4) because its labels were Monte Carlo returns from single trajectories (they teach which states are good, not which action is better).
The reranker differs in four ways: paired same-state labels, a zero-initialised correction, a restriction to the planner's top candidates, and a penalty that keeps it close to the planner.

## Design
1. **Hook:** in `agent_v5.py` (the combat branch that calls `turn_planner.rank_turn`, next to `q_blend`): `scores = rank_turn(...)` (planner scores, already relative to the best, scaled by `ESTIMATE_SCALE` = 7, floor -12).
   New param `reranker` (0 = off, default). When on: take the top K = 5 legal actions by planner score (always include `end_turn` if legal, never drop a forced action), compute `delta_i` for each, play `argmax(score_i + delta_i)`.
2. **Net:** reuse `combat_bc.BCNet` structure (state encoder `s1,s2`, action encoder `a1`, head `q1,q2`), with inputs: the v2 state (incl. pile features, `p_in_next_hand`, `next_turn_potential`, later monster-book and game-book rows), the action's features, **the planner score of this action and its rank**, and the gap to the best.
   Output `delta_i` = `cap * tanh(head(...))`, final layer **initialised to zero** (weights and bias), `cap` = 3 score units to start (equals 21 estimated HP; the planner's top-2 gap is usually under 1, so this lets the net reorder near-ties and override clear mistakes but not throw out the planner; raise the cap only if rounds ask for it).
   Test: with zero initialisation, the reranker's bench A-vs-B must show **exactly 0 difference** (same as A-vs-A); if not, there is a bug.
3. **Fallbacks:** if the net file is missing, the state has more actions than K allows, or inference errors, play the planner's choice (log it). Keep a counter `reranker_changed_choice` per fight (how often it overrides) in the logs.

## Training (paired labels, the real signal)
- **Data:** the paired-label rounds in PLAN.md (fast-runner rollouts from saved pre-fight states): for each decision on the hard encounters, play each of the top K candidate actions first with the same shuffles (8 rollouts, 16 for near-ties), finish each with the **current reranker** (on-policy, so no DAgger gap),
  label per action = mean HP lost (death = -40, as in `fight_search.py`), advantage `A_i = mean(label) - label_i` (higher is better).
- **Loss:** listwise on `score_i + delta_i` against the advantages: softmax cross-entropy to `softmax(A_i / T)` with temperature T about 2 HP, plus pairwise hinge when the gap between two actions' labels is significant (paired SE below the gap), **plus L2 on `delta`** (weight lambda, start 0.1) so decisions with no evidence stay with the planner. Weight each decision by the gap between best and worst candidate label (big stakes count more) and 3x for the worst encounters.
- **Held-out:** split by game (seed) as for the net; all reported numbers on held-out saves only; bench set `bench_set_v2`.
- **Rounds:** about 2 hours each (PLAN.md budget). After each: bench A-vs-reranker on held-out fights: HP lost, death rate, by encounter, and the override rate. Keep the best checkpoint; never replace it without the bench improving.
- **Round 0 baseline:** zero-initialised (identical to the planner): record it as the reference row.

## Gates
1. Unit tests: zero-init equals planner on 200 states; the cap holds; missing net falls back.
2. Bench round r: paired HP lost per hard fight vs planner; the first-round grade is -1.5 HP on held-out hard fights within 24 hours of the first round; stop a design after two rounds under 0.3 HP.
3. When the bench improves, 512 paired seeds on a quiet machine (the champion changes only after a win), then the efficiency table row.
4. Ablations: with and without pile features, with and without `next_turn_potential`, K = 3 vs 5 vs 8, cap 2 vs 3 vs 5; one at a time.

## Risks and answers
- *The correction learns noise:* the L2 term, the cap, the paired labels (SE shown per decision) and the held-out bench.
- *Labels depend on the finishing policy:* using the current reranker for finishing makes it on-policy; stale data from earlier rounds is kept but down-weighted.
- *Top-K misses the right action:* log how often the best-labelled action is outside the top K; if over 10%, raise K or add actions from the style variants (`fight_search.VARIANTS`).
- *Compute at play:* K = 5 net evaluations per decision on top of the planner is about 1-2 ms with the numpy net; fine.
- Later: the same interface takes the net-guided planner (the net as a leaf value inside `rank_turn`), and in v11 the transformer replaces the MLP behind the same head.
