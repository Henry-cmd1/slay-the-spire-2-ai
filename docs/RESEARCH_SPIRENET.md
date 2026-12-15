# SpireNet / SpireAdvisor / AlphaDefect: what they did, what we can use (2026-12-15)

Requested by the maintainer: study AlphaDefect and `github.com/YuuLuo/spire-advisor`, consult their experience, and possibly distill their model into a better one.
Sources read: the SpireAdvisor repo page (v1.9.0), the SpireNet repo (`github.com/YuuLuo/spirenet`), its `docs/TRAINING.md`, its releases (v1.0 to v2.1) and LICENSE;
AlphaDefect (arXiv 2611.31076) was studied earlier (PLANNING_LOG 7-8, RESEARCH.md). Numbers below come from those pages as retrieved on 2026-12-14/15; I have not run any of it.

## What exists
| Project | What it is | Game build | License | Weights |
|---|---|---|---|---|
| **SpireNet** (YuuLuo) | RL agents for StS2, six characters, plays A10 from public information, full code (host, tokenizer, training, eval panels) | v1.x: 0.113.1; v2.0/2.1: **0.114.0** | **MIT** (code); weights are release assets, no separate license stated | `*-ema.pt` per character, 19.4M params for Ironclad, v2.1 |
| **SpireAdvisor** (YuuLuo) | In-game mod: C# (.NET 9) mod plus a Python inference server on 127.0.0.1:47800; HUD shows ranked actions, P(win), value; optional single-step assist and auto-play | v0.115.0 (0.114.0 also) | MIT | not in repo: downloaded from SpireNet releases |
| **AlphaDefect** (paper) | Entity transformer + PPO, A10 Ironclad 68% greedy / 73% with search; Defect-focused | 0.11x | paper only (no weights known to us) | none found |
| HalfVulpes (paper) | Zero-search RL with failure-driven restarts, A0 Ironclad ~90% | see earlier | paper | released policy mentioned; version check needed |

**SpireNet v2.1 Ironclad (`IRONCLAD-S49-v41954-ema.pt`): 87.6% win at A10** (1,752 of 2,000 games, dev + blind panels), greedy, no search. Earlier: v1.0 4M model 74.1% (1,000 fixed seeds).
The other characters: Silent 89.9%, Defect 90.4%, Regent 86.8%, Necrobinder 81.7%, Fool 72.6%. Our own target (90% at A10) is within 2.4 points of what is already public for Ironclad.

## How SpireNet trains (TRAINING.md, concrete)
- **Model:** pre-norm entity transformer, no positional encoding, layer norms conditioned on character / ascension; presets 4M (d 224, 4 layers) and 19M (d 384, 8 layers); a pointer head scores each legal action from source, target and global tokens; auxiliary heads: value, win probability, floors, HP.
- **State:** the host (SpireHost, .NET 9, loads the game's own `sts2.dll` headless) sends tables per decision: cards, creatures, powers, intents, relics, potions, map, legal actions. Row = token: learned id embedding + MLP over static catalog features + symlog numbers. Powers pooled onto owner. Hidden information (draw order, seeds, RNG, unrevealed rooms) withheld; the host adds **enemy move forecasts and turn summaries (CALC)** from public move patterns (our monster book and game book, in the same spirit).
- **Algorithm:** asynchronous PPO, 16-32 actor processes with 50-60 host processes each, bf16 CUDA-graphed inference on EMA weights; one epoch per 77,824-sample iteration, minibatch 8,192, `target_kl` 0.03, staleness drop, EMA decay 0.997-0.9985; samples where the policy is already confident are subsampled (except strategic decisions).
- **Reward:** +0.01 floor, +0.02 elite, +0.1 boss, +1 win, -0.1 death, HP term 0.1; shaping fades to 0.25x; GAE lambda 0.99 computed **separately for combat and out-of-combat decisions**; **HL-Gauss distributional value head** (51 bins on [-0.5, 2.5], sigma 0.05) in the 19M lines.
- **Exploration at strategic decisions only** (map, card reward, event, shop, rest): mixed into the behaviour policy and corrected exactly in the learner; larger entropy bonus there; combat temperature 0.8-1.0.
- **Curriculum:** ascension raised when the sampled win rate reaches 15% (a* set every 20 minutes; 30% a*+1, 20% a*+2, 20% a*, 10% a*-1, 10% A10, 10% lower); final lines train A10 only.
- **Kickstart distillation 4M -> 19M:** student imitates teacher policy and value while the teacher acts, then the teacher term fades (full weight until a release file appears, then 1,200 updates); Silent 19M matched its 4M teacher after about 0.2B samples.
- **Hard-case replay:** half of the episodes (p_hard 0.5) replay seeds of recent losses, mid-run snapshots of lost games with hidden information resampled, or snapshots of rare-deck wins; panel seeds never replayed.
- **Random card bans** (20% of episodes ban 30% of draftable cards, masked at rewards and shops): forces robustness to deck variety.
- **ExIt search:** workers fork games at chosen decisions, evaluate each candidate over many sampled worlds (draw order and RNG resampled, never read), write labels when the best beats the net by a margin; **result: combat search +2.6 points on Fool, about 0 on Silent; out-of-combat search no gain and turned off.**
- **Compute:** 4x RTX 5090, about 180 CPU cores, about 300 GB RAM, 55-70k samples/s (4M) and about 32k/s (19M); **Ironclad took about 15.2 B samples** (about 3 days of that machine); total 14-21 B per line.
- **Stopping rule:** stop when the gain over nine hours, averaged over three panel readings, falls below one point. Evaluation: fixed 1,000-seed panels, Wilson intervals, SE 1.3 points at 1,000 games, and GPU greedy play is not bit-repeatable (100 of 1,000 games flipped on a rerun): compare on paired seeds, several runs.

## Where this changes our plan
2. **Search expectations lowered.** v12 (specs/v12_search.md) assumed AlphaDefect's +5 points from search. SpireNet reports +2.6 on one character, about 0 on another, and nothing out of combat. Treat search as +0 to +3 points, below the cost of better hard-case replay and relabelling; v12 priority drops behind fine-tuning and replay.
3. **The advisor app already exists in a form:** SpireAdvisor reads the game from inside a mod (no screen reading) and shows ranked actions; it is MIT. Our app plan (screen reading, PLAN.md) should be revisited: building on its mod/server protocol with our model behind it is much cheaper than screen capture.
4. **Ideas to adopt** (each as a gated ablation): separate GAE lambdas for combat and out-of-combat, HL-Gauss value head, EMA weights, exploration mixing at strategic decisions with exact correction, confident-sample subsampling, hard-case replay from lost games and rare wins (matches our Summit/Rewind/seed ladder), random card bans for robustness, stopping rule (matches Cadence 8), paired-seed evaluation with several runs (matches our 512-seed paired gates), staleness limits for async learners.
5. **Their forecasts match our monster book:** the "FORECAST/CALC" tables are what specs/monster_book.md and game_book.md build; cross-check ours against theirs when their host is available (it is a free test of our tables).

## Can we use their weights? Compatibility, license, build
- **License:** code MIT (copyright YuuLuo 2026). Release pages state no separate weight license; the MIT covers the repo, so use is very likely allowed with the copyright notice kept, but **ask the author to confirm in an issue** before shipping anything derived from the weights. We keep attribution in docs and any release.
- **Game build:** the v2.1 weights are for **0.114.0**; SpireNet's host refuses other dll hashes. SpireAdvisor targets 0.115.0, so a newer weight set or a build-agnostic path may exist: check the releases page for 0.115. **Our own build is unverified** (Spire Codex runs span 0.113 to 0.115; PRO_DATA.md says to record our dll hash). First check: hash and version of the maintainer's `sts2.dll`.
- **StS2 vs StS1:** both are StS2 (not the first game). AscensionAI (StS1) is irrelevant to the weights.
- **What distillation means here (options):**
  A. **Teacher in their host.** Run SpireHost + their Ironclad weights on the maintainer's game (own copy, matching build) and record its games: action lists, decisions, values. At A0 it should win most games and kill the Act 3 boss, which gives our first verified kills (Tier B if the game log shows it) and an expert dataset 1000x larger than human replays, with real value estimates. We keep their games in our archive format (seed, actions, build stamp); a replay equivalence test checks that our runner replays their action lists (same dll, same seed, same actions).
  B. **Kickstart our own net from theirs** (their method): our v11 transformer (or theirs) is trained to imitate the teacher's policy and value on states from our own games, then the teacher term fades while PPO/paired-label rounds improve it. This needs their observation tables for those states, i.e. the host.
  C. **Adopt their stack as v11's base:** use their host, tokenizer and architecture, load the weights, and continue training with our additions (hard-case replay from our Summit and Rewind archives, the quiet-runner discipline, paired-seed gates, A0 and A10 curricula, bosses first). This is the fastest path to our final target: from 87.6% to 90% at A10 is about 2.4 points, inside what their own stopping rule treats as near plateau, so "better" will come from careful fine-tuning, hard-case replay, search at bosses (+0 to +3) and ensembling, not from scale.
  D. **Do none of the above;** keep v10/v11 from scratch. Not recommended: it spends months to approach what is public.
- **Recommendation:** A first (days), then C with B-style kickstart if the build matches; keep v10 (planner + reranker) running in parallel because it is cheap, gives a fallback and an independent player, and its labels (paired same-state HP differences) are a different signal from PPO. Own the result: the final model is ours to train, test, and ship under MIT with attribution.

## First steps (small, reversible)
1. Read our `sts2.dll` version and SHA-256 (Windows host or Mac, whichever has the game) and compare with 0.114.0 and 0.115.0; read the SpireNet releases page for a newer weight set and for the dll hash it requires.
2. Clone `spirenet` and `spire-advisor` (read-only, outside our repo), build SpireHost on a matching build, run the Ironclad v2.1 weights for 100 games at A0 and 100 at A10 on a quiet machine; record win rate, Act 3 boss kills, time per game.
3. Replay equivalence: take 20 of its winning games and replay the action lists in our runner (same dll): identical states? Our archive can then store them.
4. Open an issue on `YuuLuo/spirenet` asking whether the released weights may be used and redistributed for distillation under the MIT terms, with attribution; no private details.
5. Decide A/B/C from the results and update PLAN.md (this note and PLANNING_LOG 23 record the decision rule: if the build matches and step 2 reproduces their numbers within 3 points, adopt C with kickstart).
