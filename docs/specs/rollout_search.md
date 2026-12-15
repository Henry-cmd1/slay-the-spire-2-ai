# Selective rollout search at play (v11 experiment, first layer of v12; Dec 15)
Why: round-2 labels showed that only 22% of combat decisions have a significant better action than the planner's top choice (mean regret 2.0 HP there, planner top best 66%). Learned corrections gained -0.22 HP; the oracle itself (engine rollouts) is the lever.
## Algorithm (per combat decision)
1. **Trigger:** planner top-3 candidates; search only if the planner's score gap top1-top2 is below delta, with delta chosen so the trigger fires on about 25% of decisions (calibrate on the round-2 labels: ROC of gap vs "significant alternative").
2. **Rollouts:** for each candidate, K rollouts from the current state; each rollout resamples hidden information (draw order, enemy RNG) independently of the evaluation seed; candidates share the same resamples (common random numbers); after the first action the planner finishes the fight (the labeller's design). Loss = HP lost at fight end (death = large penalty, as in labels).
3. **Successive halving:** K = 4 for all 3, drop the worst by mean, K = 8 more for the remaining 2, final 16; stop early if one candidate leads by 2 SE.
4. **Override rule:** play the searched best only if its mean beats the planner's top by more than 2 SE (round-2 analysis: noise otherwise); else the planner's choice.
5. **State cloning:** needs mid-turn state. If the fast runner cannot clone mid-fight, rebuild by replaying the fight's action prefix from the pre-fight checkpoint (cost grows with turn number; measure it). Report rollouts per second.
## Grade
Held-out 700+ hard fights (bench_set_v2, the round-2 pairs), rollout seeds different from evaluation seeds: HP lost per fight down at least 0.5 and deaths down; cost per fight in seconds on the fast runner; decisions searched (%). A pass leads to whole-game 512-seed gate and to using search-improved play as **ExIt labels** (search choice as target for the macro/combat student later). If the oracle gain is under 0.3 HP even with K = 16, combat is at the planner's ceiling for this deck quality and effort moves to macro.
## Link to v12
Same machinery with information-set resampling of hidden draws and a value head at leaves (v12_search.md, AlphaDefect notes in v11_design_notes.md). Gate D4: +2 points on the bench at equal wall time.
## Risks
Winner's curse (handled by the 2 SE rule), cost (limit by trigger and time cap per decision), rollouts using the planner as finisher understate good lines that need the better player later.
