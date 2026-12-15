# Learned combat policy+value (decision pending Henry's go; Dec 15, 19:40Z)

Goal: pass the planner ceiling. Planner = one-turn search over a value net. Evidence it is the ceiling: boss search gives progress not wins, elite search -1 to -5 death pts, lookahead 0, Act 2 clear 2.5-3%. AlphaDefect abstract: greedy learned play 62-77% at A10 after 1.3-6.7 B PPO decisions; search adds +3 to +6; engine-computed consequences worth 8.3 pts.

## Trigger (go/no-go gate)
Start only after ES1, HS1 and the Act 2 elite/Knowledge Demon log rules report and Act 2 clear is still < 4% on 512 paired seeds, and Henry says go. It displaces the ROG queue.

## Design
- Inputs: entity tokens (hand, draw pile counts by card, discard, exhaust, relics, powers, potions, each enemy with intent, block, buffs); engine-computed consequences per playable card (damage after enemy block/vulnerable, block gained vs incoming damage, energy left, draw/exhaust effects); monster book embedding; HP, floor, act, boss id. Per-card draw-pile odds as inputs (Henry's draw-pile request).
- Heads: card/potion/target pointer head (softmax over legal actions), end-turn as an action, value head with privileged inputs (draw order, next enemy moves) used only in training and zeroed at play; separate from macro heads (macro frozen at champion).
- Training: (1) BC warm start from the planner's own choices (not human labels), parity check on held-out fights as in v10 but graded on boss bench outcomes, not top-1 agreement (v10 failed parity twice); (2) PPO per v11_design_notes: clip 0.2, 2 epochs, entropy 0.01, GAE 0.95, EMA, value warm-up before policy updates, KL anchor to BC net; (3) fights from restarts at boss and elite entry states sampled by [p(1-p)]^3, half whole runs.
- Reward: fight win/loss plus small HP-lost term; whole-game reward only at the macro level (not trained here).
- Throughput: ROG about 110M decisions/day on the fast runner; 1.3 B in about 12 days. Combat decisions are the majority; measure combat-only rate first. OSC (V100) only for the learner if actors saturate the 4060, never for actors; frozen until Henry returns.

## Grading
Boss/elite bench (40+ fights per boss, paired seeds): death rate and HP lost vs planner; transplant OUR arm (82 boss entries, 20 shuffles); whole game 512 paired (score >= E0 -0.05, Act 1 clear within 3 pts, Act 2 clear > planner). Checkpoint each ~12 h; stop at the turn: no gain over 2 checkpoints or a better redesign.
Stages: S1 BC parity on bench (stop if death rate > planner + 5 pts); S2 PPO 3 days, report vs planner; S3 continue to 12+ days only if S2 trend is positive on the bench.

## Cost and risk
Build about 3 days. Training 12+ days before a verdict on beating the planner (guess). Risks: v10 parity failures (encoder lacked consequence features), sparse reward at bosses (use restarts and HP term), non-bit-repeatable games (use paired seeds within one machine only). Fallback: keep planner; use the net as value leaf in the planner (value distillation), which needs no parity.

## Serving constraints (speed thread, sts2-fastsim docs/FIGHT_GYM.md; estimates, not yet measured)
- RTX 4060 serves about 18k rows/s, so the fight net must score all legal candidates in one forward pass (pointer or attention head over the candidate set), not one row per candidate.
- Inference server: batch 256, 2-5 ms wait, fp16, 8 environments per worker. Estimate about 100k gym fights per hour on 16 idle workers.
- The speed thread's r20 throughput run is deferred until resume (pause); measure it first on resume, then fix the combat-only decision rate used in the budget above.
