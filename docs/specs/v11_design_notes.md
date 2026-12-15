# v11 design notes from AlphaDefect (arXiv 2611.31076, read Dec 15; first 100k of 120k characters) and HalfVulpes (abstract only)
## Architecture choices to copy (ours = AD size S: 6 layers x 256, 4 heads)
- Entities = ID embedding + learned projection of a content-table row (our game book rows). Powers and intents attached to owners; piles as mean-pooled slots with count terms. Ablations: no identities = 0 wins; no engine-computed consequences = -8.3 points (our planner already has these numbers: feed them as features).
- Action pointer scorer: MLP over referenced records, candidate features, global vector; softmax over candidates. Separate combat/non-combat scoring and value heads.
- **Future-readout head with zero-initialised correction to combat scores** (predicts the next 12 decisions): same idea as our residual reranker; the zero init gives parity by construction. Their version learns from PPO, not from noisy paired labels.
- **Privileged inputs in the value head only** (draw order, pre-rolled encounters, next enemy move) during training, zeroed at play and in search: cheap, fits our draw-pile work; add to the v11 value head.
- Optimiser: Muon for hidden matrices plus Adam for the rest, EMA 0.999 of weights, on plateau halve lr and double batch (cap 131k decisions), discard decisions from weights older than 6 updates. PPO: clip 0.2, 2 epochs, value coef 0.5, entropy 0.01 combat / 0.05 non-combat, GAE lambda 0.95 gamma 1, separate semi-MDP GAE for non-combat, advantages standardised per decision type. Our RTX 4060 makes batch sizes of 100k+ impractical on the Windows host: start at 16-32k decisions.
## Practice from saves (their core)
Half the actors play full runs, half replay upcoming fights from saves with fresh randomness, covering bosses, normals, elites, and Act 3 boss pairs sampled in proportion to [p(1-p)]^3 with p from the value head (maximum uncertainty); at the end boss fights are 52-55% of practice. HalfVulpes: failure-driven restarts beat uniform by 3.6 points on three Regent initialisations (Silent effect small, sign changed): treat the gain as modest and map-specific. Our version: restart pool from the death catalogue with the same p(1-p) weighting.
## BC to PPO transition (they used no BC; we do, so the risks are ours)
Known failure modes: policy collapse when PPO begins (value head untrained), entropy too low to explore, forgetting the BC prior. Plan:
1. **Value warm-up:** freeze the policy for the first N updates (N = 200) and fit the value and auxiliary heads on the BC policy's on-policy returns.
2. **Kickstarting KL:** loss += beta * KL(pi_BC || pi) with beta 0.1 decayed linearly to 0 over the first 20M decisions (SpireNet's recipe also had a distillation term; the schedule is ours to tune). Log KL and win rate every eval; if KL falls below 0.02 while the score falls, raise beta (restart).
3. Entropy coefficient start 0.02 (combat), 0.05 (non-combat), lower lr 3e-5 for 5M decisions, then the paper's scale.
4. Keep the planner as an opponent in every eval and as a fallback rollout policy for 10% of practice fights (prevents drift on solved states).
5. Stop rule: <1 point score gain over 9 h (turning-point rule).
## Combat top-1 target
Windows host smoke test: 72% held-out top-1 on 75k decisions (v1 reached 87.4% on a bigger set). Agreement is not the gate; parity (HP lost) is.
## v12 search design notes
AlphaDefect: information-set tree search in boss and elite fights using only player-visible information, hidden randomness resampled, value queried with privileged inputs zeroed; v0.111.0 used rollout search only in Act 3 boss fights; gains +3 to +5 points (Ironclad +5.2: 67.9 to 73.1). Our v12 plan (v12_search.md) stays two layers; adopt: (a) determinisation count K = 8-32 sampled draw orders and enemy RNG per decision, (b) value head with privileged input zeroed at leaves, (c) search only at boss and elites and when the policy's top-2 gap is small, (d) budget in engine rollouts per decision on the fast runner. Gate D4 stays: +2 points on the bench at equal wall time.
## Unknown / to read later
Appendix tables (initial batch size, per-character learning rates) in the last 20k characters; HalfVulpes full paper (restart weighting and uncertainty estimate).
