# Planning log

Running log of the planning thread: research, thoughts, plans and reflections, newest first.
The current plan is `docs/PLAN.md`. Each entry ends with the checks that will show whether
the decision was right, so later entries can grade earlier ones.

---

## 2026-12-14 (12): faster cadence

Henry: progress should accelerate, not repeat the same design. Changes:
- PLAN.md has a Cadence section: 1-day builds, 4-hour gates, a verdict each day, no self-play on an
  unchanged design, a 24-hour plateau alarm, and at least five ranked ideas always queued (12 are).
- Evidence the cadence is possible: on day 1 we ran 6 gated changes; two passed (elite rule +0.22,
  card-pick headroom measured) and four failed (thin deck, Strike-first, potions, learned combat
  net v1) without any of them holding up the next one.
- What was slow today: each 512-seed gate took 1-2 hours on a shared CPU, and the runner bug cost
  half a day of invalid results. The fast runner and the equivalence tests are the leverage, so the
  optimization thread's work is on the critical path of this cadence.
- Self-critique: my plan for v9 had 5 steps over 4-5 days. At the new cadence it should have three
  gated changes a day. The ranked queue fixes that.

---

## 2026-12-14 (11): Henry is right to push on the timeline; summit sprint

Henry thought "6 to 10 weeks to beat the Act 3 boss" was too pessimistic. He is right that I
merged two goals. My estimate was for an agent that beats Act 3 regularly, which needs a learned
combat model and a big training run. A single verified kill is a search problem, and this project
already has the pieces: exact replays from a seed, saves at every fight start, fight rollout search
and the bench.

- New plan: **Summit sprint** (PLAN.md): a Go-Explore search over saved states, fight retries with
  five play styles and many shuffles, on the champion; a kill counts only after three fresh replays
  from the seed, two of which must agree. Target 3-7 days, about 60% chance within 7 days. It is
  honest to call it a search-assisted kill: it uses outcomes found by trying many lines, which a
  live player cannot. The live agent's win rate stays a separate number (6-10 weeks).
- Why I think it can work: the current agent reaches the Act 2 boss in only about 0.4% of plain runs
  but gets Act 1 boss 73% of the time, and fights can be retried from a pre-fight save in seconds.
  Retrying turns a low per-attempt win chance into a near-certain win if the deck can win at all.
  The two-day Act 2 stage tests exactly that, so the sprint can be re-planned early.
- Cost: 60% of CPU for a week on the sprint, 40% for v9. The warm runner pool becomes the top
  optimization item (reload time sets the sprint's speed).
- What I got wrong: I let one ugly baseline (Act 2 boss 0/496) set the pace for every goal. The right
  question is "what is the fastest honest route to each milestone", not "how good is the agent now".
- Grading: first Act 2 boss kill by day 3, first Act 3 boss kill by day 7, a verified line replayed
  twice. If neither, the log says why.

---

## 2026-12-14 (10): fixed-runner baseline, elite rule adopted, and a correction to my own timeline

512 seeds, 496 valid pairs (10 errored per arm):

| | Old champion | Elite rule (a), all acts |
|---|---|---|
| Score | 1.899 | **2.118** (+0.219, t 5.09) |
| Act 1 boss beaten | 314/496 (63%) | 361/496 (73%) |
| Act 2 boss beaten | **0/496** | 2/496 |
| Death per visit: Act 1 hallway / elite / boss | 1.7 / 7.7 / 24.7 % | n.a. / 4.2 / 20.3 % |
| Death per visit: Act 2 hallway / elite / boss | 18.1 / 50.6 / 100 % | 18.7 / n.a. / n.a. % |

- **Adopted:** Henry's rule (a) is the new default; variant (b) skipped. Rewind round 2 runs on
  the new routing; round 1 discarded. The gain is real (t 5.09) and survived the runner fix, and
  it comes from Act 1: fewer elite deaths and more Act 1 bosses reached and beaten.
- **It did nothing for Act 2 hallway deaths (18.1 to 18.7%).** So the elite rule helps get to
  Act 2, not survive it. v9's main target is unchanged.
- **Correction.** On the real runner the champion has **never beaten the Act 2 boss** (0/496; the
  earlier 5/128 came from skipped Kaiser Crab fights) and dies to Act 2 elites half the time. The
  honest ceiling today is: Act 1 boss 73%, Act 2 boss about 0.4%. My feasibility estimate for
  "beat the Act 3 boss in 3 to 6 weeks" (entry 7) assumed the inflated Act 2 numbers. I now put
  it at **6 to 10 weeks**, still likely, because it needs v10/v11 to work. Targets for v10 ("Act 2
  boss 40%") stay as the aim but are unproven. The lesson for planning: check a baseline's
  validity before building a timeline on it.
- Death-chance gaps vs average humans (A0): Act 2 hallway 18.1% vs 2.8%; Act 2 elite 50.6%
  vs 8.6%; Act 1 boss 20-25% vs 16.7%. Act 1 is close to human level; Act 2 is not.
- Open: ~2.5% of games end in "Repeated unchanged state: combat_play" (probably the runner race).
  Those games undercount the agent; the ROG is investigating. New in A/B reports: Act 2 entry
  mean HP fraction, gold, deck size, basics held.

---

## 2026-12-14 (9): first human profile, and how to reach the top-player cohort

### Reference cohort: all non-abandoned Ironclad A0 runs (1,307 runs, 23.8% wins)

(Report: `docs/data/codex_profile_v0.113-0.114.json`, script `simulator/codex_profile.py`.)

| Per act (1 / 2 / 3) | Average humans | Our agent (what we know) | Reading |
|---|---|---|---|
| Deck size at act end | 19.0 / 25.8 / 32.1 | 23-31 in Act 2 | similar |
| Removals | 0.5 / 1.56 / 0.9 | ~0-1 per run (8-9 of 9 basics kept) | humans remove ~3 per run, mostly in Act 2 |
| Cards skipped | 15.7% / 28.3% / 39.5% of rewards | lower (seed search turned 39 picks into skips) | skipping rises by act |
| Elites | 1.30 / 1.15 / 1.06 per act | few (we avoid them) | humans fight about one per act |
| Shop gold per visit | 149 / 262 / 255 | ~255 unspent at Act 2 entry | we hoard gold |
| Hallway death per visit | 0.86 / **2.78** / 1.6 % | 2.4 / **16.2** / n.a. % | Act 2 is the gap |
| Elite death per visit | 5.3 / 8.6 / 7.0 % | 0 (38) / 29 (7 fights) | too few fights to judge |
| Boss death per visit | 16.7 / 25.2 / 33.8 % | 20 / 100 (2 fights) | comparable in Act 1 |

Rest sites (average humans): below 50% HP they heal 76-85% of the time, at 80%+ HP they smith
91-94% of the time. Reading: heal when low, smith when healthy; this is what v9's HP budget should
learn, and a sanity check on the rest head (saenn smiths 76% of all visits because he arrives
healthy).

New facts to act on: humans remove about 1.6 cards in Act 2 and skip 28% of rewards there, and
spend ~260 gold per shop visit. Our agent hoards ~255 gold at Act 2 entry. So the shop/removal
path is where we differ most from average humans: **spend the gold**. Strike-first removal lost
because removing starves buying; spending on both (relics, removal, cards) is the unexplored
combination. This goes to the shop head (v9 step 2b), with gold held at Act 2 entry as a tracked
metric.

### Top-player cohort: found a way

The export's `player_token` is null in the exported files, so a 70%+ cohort could not be built
from them. The site's live API does have it: `GET /api/runs/list` filters by `username`,
`character`, `ascension`, `game_mode`, `winrate_min` and returns run hashes with `player_token`;
`GET /api/runs/shared/{run_hash}` returns the full run (map point history with every choice,
players, damage, seed); `GET /api/leaderboards/elo?limit=100&min_runs=50` lists the top players
with win rates. Rate limit 60 per minute with a free key, so ~300 Ironclad A10 runs by a top
player take ~10 minutes of paging.

Recipe for the ROG (script `simulator/codex_top.py`, to be written):
1. Take the top 100 names from `/api/leaderboards/elo` with win rate >= 70% and >= 50 A10 runs.
2. For each, list A10 Ironclad runs (`game_mode=standard`; note some runs are `dread`, a
   different mode) and fetch each full run; keep the run hash, seed and map_point_history.
3. Run the same profile on this cohort vs the reference cohort. Only differences that survive
   (top vs average, same character and ascension) become candidate changes.
4. Cache for v11 behaviour cloning of non-combat choices. Saenn alone has 138 Ironclad runs
   (123 wins).

Caveat for imitation: top players win through combat skill too, which run histories do not
record; the macro choices they make partly depend on playing well afterwards (smith 76% only
because HP stays high). Weight imitation by situation and test every cloned rule alone.

---

## 2026-12-14 (8): runner bug, re-baseline, and Henry's elite rule

- **Bug:** the headless runner lacked two Godot stubs (CanvasItem.SetVisible, Vector2I.One), so
  the Kaiser Crab fight (an Act 2 boss) threw during setup and the runner jumped to the reward.
  Fixed in c53901e, with a "fight skipped" guard. Every Act 2 boss count, Act 3 score and best
  replay before it is inflated; the v7 "Act 2 boss 5/128" is partly fights never played. Paired
  A/Bs are less affected (both arms got the same skips).
- **Re-baseline:** v9 targets now refer to the champion re-run on the fixed runner, and the
  primary target is the Act 2 hallway death chance per visit (16.2% on the 48-run sample; that
  number was measured on hallway fights, which the bug did not skip). PLAN.md updated.
- **Henry's elite rule, first read (buggy runner, re-running):** variant (a) all acts +0.257
  (t 5.25), Act 1 boss clears 331 -> 387 of 512; variant (b) Act 2+ only +0.152 (t 5.36). The
  largest gain of any single change so far. **My concern was wrong in direction:** I expected
  avoiding Act 1 elites to cost relics and Act 1 boss clears; instead Act 1 clears rose by 11
  points. Likely reason: our combat is weak enough that elites cost more than their relics give,
  unlike for AlphaDefect (whose agent fights elites because it wins them) or saenn (0.84% elite
  death). So the right elite policy depends on combat strength: avoid now, and let the learned
  path head (and later v11) re-open elites as combat improves. Reflection for my planning: weigh
  "what fits our agent's current strength" over "what strong players do".
- Rewind round 1 stopped at 63 seeds (buggy runner); round 2 on the fixed runner, after the elite
  rule if it is adopted, so the path labels are made with the new routing.

---

## 2026-12-14 (7): how the two winning AIs are built, what top humans do, and can we get there

### AlphaDefect (arXiv 2611.31076), as built

- **State:** typed entity records (player, enemies, cards, relics, potions, powers, map nodes,
  event options). Each: kind, vocabulary ID, zone, owner, plus numeric features. Every ID also
  gets a learned projection of its **content-table row** (cost, type, rarity, keywords, numbers,
  effect signature), so rare cards are understood from what they do. **Engine-computed
  consequences** per card: damage and block after modifiers, HP lost if the turn ends now, HP
  left after this action then ending the turn. Draw pile given sorted (order hidden). Enemy
  moves beyond the current intent given as probabilities from move patterns, not from RNG.
- **Network:** 6-layer pre-norm transformer, width 256, 4 heads; piles pooled into slots.
  Legal actions are candidates pointing at up to 2 records; an MLP scores each; softmax. Separate
  combat / non-combat heads. Ironclad runs the encoder twice (second pass sees the first pass's
  policy). A future-readout head predicts the next 12 decisions' outcome and corrects combat scores.
- **Reward:** +0.02/floor, boss bonuses (Act 1 +0.1-0.5, Act 2 +0.5, Act 3 +1.5), +4 win; no HP
  shaping. Practice fights: +-1 win/loss + HP fraction change + partial credit for damage dealt.
- **PPO:** clip 0.2, 2 epochs, gamma 1, GAE 0.95 (separate lambda over non-combat decisions),
  entropy 0.01 combat / 0.05 non-combat, Muon + Adam, EMA 0.999. Batch doubles at plateaus up
  to 131,072 decisions, learning rate halves. Stale data (> 6 updates old) dropped.
- **Practice:** half the engines replay upcoming fights from states saved at map decisions, with
  fresh randomness. Act 3 boss states sampled by [p(1-p)]^3 (fights near 50% win chance). At the
  end 52-55% of practice is boss fights.
- **Compute:** a few hundred CPU engines on 1-2 machines, one RTX learner GPU, 5-10k decisions/s,
  1.3-6.7 billion decisions per character, 25 days total for six characters. No human data.
- **Result:** A10 Ironclad 67.9% greedy, 73.1% with search at elites/bosses.

### HalfVulpes zero-search (arXiv 2611.12088), as built

- Up to 192 entity tokens (5 categorical IDs + 32 numbers each) + 8 memory tokens; 6 blocks,
  width 256, 8 heads, 6.57 M parameters. Each legal action is a token pointing at up to 2
  entities; 3-layer MLP scorer. Auxiliary heads: win probability, floors remaining, end-of-fight
  HP. Note: it sees each enemy's internal next-move ID (more than a human sees).
- Reward: +0.01/floor, +0.02/elite, +0.1/boss, +1 win, -0.1 death, potential-based HP term.
- PPO: gamma 0.9998, GAE 0.99, 65,536 samples per update, 2 epochs, minibatch 4,096, lr 1e-4.
- **Failure-driven restarts:** 12 situations (start of each act; first decision of monster,
  elite, boss fights per act). Half the episodes restart from a stored state; situations
  weighted by recent losses (a fight loss credits 0.65 to the fight, 0.35 to the act start);
  states within a situation weighted by 0.1 + 4q(1-q). +3.6 points on Regent; not significant
  on Silent.
- Compute: several hundred simulator processes, two GPU servers. Restart study: 50 M decisions
  per run; release continuation 118 M; long A10 runs 201 M (after an unreported base history).
- **Result at A0: Ironclad 89.8%** (mean 80.2% over five characters); A10 Ironclad 15.6%.
- What failed: search distillation, second-boss practice, longer continuations (no significant
  gains).

### Best human records (Spire Codex, saenn: 882 runs, 86.8% overall, Ironclad 83.4%, A10 Ironclad 86.7%)

Death chance per visit, our agent (48 recent evaluation runs) vs all submitted human runs vs saenn:

| Room | Our agent | All humans | saenn |
|---|---|---|---|
| Act 1 hallway | 2.4% | 0.98% | 0.09% |
| Act 1 elite | 0% (38 fights; we mostly avoid them) | 7.4% | 0.84% |
| Act 1 boss | 20% | 15.3% | 1.9% |
| **Act 2 hallway** | **16.2%** | **2.6%** | **0.14%** |
| Act 2 elite | 29% (7 fights) | 9.0% | 0.33% |

- The single biggest gap: we die in 1 of 6 Act 2 hallway fights; an average human in 1 of 40,
  saenn in 1 of 700. That is the v9/v10 target in one number.
- saenn **smiths at 76% of campfires** (community 53%, heal 20% vs 42%). Top players can upgrade
  instead of healing because they lose little HP per fight. For us, smithing more would be
  wrong until fights cost less HP (v6 showed it: the network smithed too often and died).
- saenn takes cards very selectively (large take-rate differences per card vs the community)
  and differs at events (e.g. takes risky high-value options more often).

### What to learn or imitate

1. Adopt from both papers for v11: entity tokens with content-table rows, engine-computed
   consequence features, action tokens with a pointer scorer, separate combat/non-combat heads,
   floor-progress rewards with boss bonuses, failure-driven restarts, practice from saved fights.
   Do not give the agent enemy RNG or internal move IDs (the advisor app cannot see them).
2. **Top-player behaviour cloning for non-combat decisions** (card picks, skips, shop, campfire,
   events, path) as v11's warm start, filtered to players at 70%+ win rate and weighted by skill.
   Run histories have no combat actions, so combat is cloned from our planner instead, then
   PPO improves both. This replaces months of RL exploration of macro play with human data.
3. Track "death chance per visit by act and room" as a standing metric beside the score, with
   the human and top-player columns above as the benchmark.

### Honest assessment: can the ROG get there?

Our throughput: ~4.3 games/s, ~300 decisions per game, so ~1,300 decisions/s or ~110 M per
day, CPU-bound on 20 threads. The fast runner (optimization thread) would make it ~3x if it
passes exactness. Learner: a 6.6 M-parameter transformer update of 65k samples takes about a
minute on the 4060; a smaller one (4 layers, width 192) is 3-4x cheaper and fits our data rate.

| Goal | Published compute | On the ROG | My estimate |
|---|---|---|---|
| Beat the Act 3 boss at A0 (Henry's first goal) | small | v10-v11 | **likely within 3-6 weeks** |
| ~80-90% at A0 (HalfVulpes level) | ~10^8-10^9 decisions plus base history | 1-9 days of collection per 10^8-10^9, plus engineering | **plausible in 2-3 months**, about even odds |
| AlphaDefect level, ~70% at A10 Ironclad | 1.3-6.7 B decisions, hundreds of engines | 2-8 months at today's speed, 1-3 with the fast runner | **possible but uncertain**; needs the fast runner and v11 to work first time |
| 90% at A10 (top humans) | no published AI has reached it with Ironclad | | **not realistic on one laptop in the next 6 months**; keep it as the direction, not a date |

Where we can beat the compute gap: the game replays exactly from a seed (Rewind Doctor,
same-seed branches, restarts), top-human behaviour cloning for macro play, and focusing practice
on where runs die. These are data-efficiency levers the big systems did not need.

### Roadmap change

- v11's start becomes: BC of top-player macro decisions + BC of planner combat, then PPO with
  failure-driven restarts and fight practice. v11 is the real "AlphaDefect-style" version.
- Standing metric: death chance per visit (act x room), compared with humans.

---

## 2026-12-14 (6): the human benchmark, and a large human dataset

### Top human players (Spire Codex top-100, solo Ascension 10, read 2026-12-14)

| Player | A10 runs | Wins | Win rate |
|---|---|---|---|
| NPC | 143 | 143 | 100.0% |
| YukiSky | 100 | 98 | 98.0% |
| saenn | 684 | 616 | 90.1% |
| COLD RAIN | 295 | 264 | 89.5% |
| tall_strong_guy2014 | 673 | 540 | 80.2% |
| An | 710 | 551 | 77.6% |
| Buswangc | 927 | 644 | 69.5% |

Ranks 10-100 sit at 30-60%. All players at A10: about 17% (Gamemeca, 240 M sessions);
Ironclad at A10 about 9% (STS Tracker, 297 runs).

"NOSL" (Henry heard of 90% players there): I could not find a platform by that name. My best
reading is "No Save/Load", a label for runs played without reloading saves; StS2 allows
save-and-quit reloads, and 100% over 143 runs suggests some records use them. Treat ~90% over
hundreds of runs (saenn, COLD RAIN) as the honest human ceiling. If Henry has a link, it goes
here.

AI reference points: AlphaDefect 68-73% A10 Ironclad (80-85% for other characters, the team
expects 99% possible with more compute); a bilibili AI (fosk5) 998/1,000 at A10 with the Defect,
but it reloads saves during fights, so it is not comparable.

What the AlphaDefect researcher says their agent does differently from humans: it **fights
elites aggressively for relics** and **rests more than humans** (resting keeps HP for more elite
kills). This is the opposite of Henry's elite-avoidance rule. Both get tested: the gate decides
(step 1b), and Rewind's path branches will show at which acts and HP levels elites pay.

### Spire Codex run export: 3.68 M human runs

Spire Codex publishes every submitted run as JSONL (`/exports/runs-latest.jsonl.gz`, 12.8 GB;
per-patch files of 0.1-2 GB, e.g. v0.113.1 129 k runs, v0.114.0 154 k runs), with a stable
pseudonymous `player_token` per account. Free, documented API; the bulk file is the intended
route. Not reachable from the cloud container; the ROG can download it.

This changes what human data can do for us. Doron Singer's warning was about imitating average
players. With player tokens we can compute each player's A10 win rate from the export itself
and keep only the 70%+ players: thousands of runs by people who win 3 of 4.

Plan for it:
1. **Top-player profile (v9, data only, cheap):** from 70%+ players' Ironclad runs vs our agent:
   deck size by act, removals and upgrades by act, cards skipped per reward, elites per act,
   rest vs smith by HP, shop spending, potion use. Each large gap is a candidate change, tested
   alone. This is "human advice" measured instead of read.
2. **Skill-weighted priors (v9 step 2b):** top-player pick rate for a card given act and deck
   size as an input feature to the pick head.
3. **Macro warm start (v11):** behaviour cloning of non-combat decisions from top players,
   weighted by player skill, then RL. Combat is not in run histories, so combat still comes from
   our planner and the fight gym.

### Roadmap targets

Long-term target: 90% at Ascension 10 (top human level). Intermediate: beat the Act 3 boss at
A0 (Henry's goal), then A0 80% (the published search-free AI), then raise the ascension.

---

## 2026-12-14 (5): Henry's routing rule, and new headroom numbers

### Henry's rule: avoid elites, prefer ? rooms and shops

The ROG is adding it as its own flag with a 512-seed gate. Planning view:

- Today the agent already avoids elites unless healthy: `map_elite` -4, plus `elite_bonus` +3
  at 70% HP or more. So the rule mostly changes healthy-HP choices.
- Evidence for it: Act 2 elites cost 18.4 HP per fight, and 18 of 47 deaths start the fatal
  fight at 15 HP or less. Evidence against it in Act 1: Act 1 elites cost only 7.2 HP, about the
  same as a hallway fight, and they give relics, which the deck needs for the Act 1 boss (19.4
  HP per fight, ~28% of runs die there).
- So the gate runs it in two variants, each alone: (a) all acts, (b) Act 2 and later only.
  Report Act 1 boss clears and relics held at the Act 1 boss next to the score, so an Act 1
  relic loss shows up even if Act 2 survival improves.
- ? rooms and shops: shops only pay with gold to spend (the thinner-deck and removal tests
  showed gold is already contested), so the shop preference should scale with gold.

Interaction with Rewind Doctor:
- Rewind's path branches are same-state comparisons, so they test Henry's rule directly at each
  fork: "elite" vs "?" vs "shop" from the same state, by act and HP. When the cause report lands,
  the planning log will say at which acts and HP levels avoiding the elite actually saved runs.
- Rewind labels were made with the old routing finishing each branch. If the rule is adopted,
  labels from the second Rewind round (run with the new champion) replace the first round's for
  path decisions; card, rest and shop labels from round one stay valid.
- If (a) or (b) passes, it becomes the default; the learned path head (step 4) must then beat
  the rule, not the old weights.

### Other results since the last entry

- Bench A vs A: 0 difference in 862 fight pairs. The bench is fully deterministic, so any
  difference there is the change. Good: combat changes can now be judged quickly.
- Thinner-deck combo at 512 seeds: t 0.38. The 192-seed +0.058 was noise, as RESEARCH.md warned.
- **Per-seed deck search: +0.34** (2.485 -> 2.827 on 240 seeds with Act 2 deaths), 129 picks
  changed, 39 of them to SKIP and only 6 from skip to a card. This is the largest headroom
  measured so far. It sees the future, so it is an upper bound, but it says two things: card
  picks matter a lot, and the champion takes cards it should skip. The global `skip_margin`
  knob did nothing, so skipping is situational: it needs a learned head, not a threshold.

### Plan change

Step 5 (pick/shop heads trained on same-seed labels) moves up to run right after the Rewind
cause report, ahead of the path head, because its headroom is now measured (+0.34 upper bound)
and the path head's is not. Training set: seed-search branches (same-seed, card picks) plus
Rewind labels. Loss: pairwise ranking between options from the same state.

---

## 2026-12-14 (4): first v9 results, and a wrong call graded

- **Strike-first removal: lost.** 2.07 -> 2.00 on 512 paired seeds, beyond chance. Fewer runs
  cleared Act 1: removals spent the gold that bought better cards and relics. Dropped.
- **Reflection.** The human advice ("remove Strikes at every chance") was right as a direction
  but wrong as a fixed rule: humans weigh removal against what else the gold buys, and our rule
  did not. Same pattern as the thinner-deck parts (nothing helps alone). Lesson for planning:
  human advice enters as a candidate option scored in context (Rewind labels, value net), not
  as a rule. I predicted this test as the cheap win of v9; it was not. The data point that
  deep runs had removed 5-6 basics was correlation (long runs visit more shops).
- **Fast runner: failed exactness** (state carried between games, fast load_save crashes,
  4.0 s vs 13.9 s per game). v9 stays on the old runner. The equivalence gate did its job.
  No change to v9's order: Rewind Doctor does not depend on it, only gets slower.
- **Rewind Doctor full run** (1,000 seeds) started, ~4-6 h. Now it is also the test of whether
  removals ever matter: if "remove instead of buy" shows up as a cause, the removal decision
  goes to a learned shop head that compares the two.
- **BC combat net** training on the 4060 each cycle (v10 warm start), as planned.

Next decision point: the Rewind cause report. If rest/path dominate, steps 3-4 go ahead. If
card picks or shops dominate, step 5 moves up. If fewer than 25% of deaths are fixable by one
macro decision, v10 (learned combat) starts early.

---

## 2026-12-14 (3): GPU inference and warm pool timing

Question from the ROG: move batched GPU inference and the warm runner pool earlier than v10?

- Warm pool with in-process fight reset: **yes, now.** It is the bottleneck for everything v9
  runs (Rewind Doctor replays, bench, gym) and changes no decision, so it can be gated by an
  equivalence test instead of a score test. Risk: hidden state not reset (RNG, relic counters,
  power stacks) giving subtly different fights. The equivalence gate in PLAN.md is designed to
  catch exactly that.
- GPU inference in the play path: **not yet.** The networks in v9 are small, and the game engine
  dominates the time per game, so the GPU would not speed anything up and would add a process
  to keep alive. It becomes the play path in v10.
- Henry wants the GPU busy: give it real work that helps the next version, behaviour cloning
  of the planner's combat decisions as the v10 warm start, rather than busy work.

Smoke test of Rewind Doctor: 1 fixable death in 6 lost runs (rest instead of upgrade at Act 1
floor 13). Too few to judge; the grading rule (at least 25% of deaths fixable by one macro
decision) waits for the 1,000-seed run.

How this will be graded: warm pool passes equivalence and speeds Rewind/bench at least 3x; the
BC network reaches > 85% top-1 agreement with the planner before v10 starts.

---

## 2026-12-14 (2): plan for v9 and the roadmap

### What I looked at

- Live branch: 48 recent evaluation runs (`training/*/summary.json`) and the v6 champion
  record (gen 50, score 2.12, 91/128 Act 1 clears, 5/128 Act 2 clears, floors 6-48).
- v8 code on main: `gym.py`, `bench.py`, `matchup.py`, `seed_search.py`, `v8_loop.py`.

### What the runs say

| Act / room | Fights | Mean HP lost |
|---|---|---|
| Act 1 hallway | 331 | 7.0 |
| Act 1 elite | 38 | 7.2 |
| Act 1 boss | 40 | 19.4 |
| Act 2 hallway | 142 | 15.4 |
| Act 2 elite | 7 | 18.4 |

- 18 of 47 deaths began the fatal fight at 15 HP or less (17 in hallway fights). Dying in a
  hallway at low HP is a decision made floors earlier: the path, skipping a rest, or not
  buying healing.
- Starting basics are almost never removed (8-9 of 9 kept). Deck size 23-31 in Act 2. The
  deepest runs (floors 44-45) had 3-4 basics left and 11 upgrades.

### Other projects, and what I take or reject

- **AlphaDefect** and **HalfVulpes zero-search**: take fight practice from saves and failure-
  driven restarts (v10, v11). Their scale (billions of decisions) is beyond one laptop, so v10
  focuses practice on the fights where our runs actually die, and v11 is warm-started.
- **vvsuby/sts2-rl-agent**: BC from human A10 Ironclad wins (Spire Codex replays), then PPO
  with a KL anchor; 380 decisions/s on 16 engines; BC teacher scored 0 wins, mean floor 7.85.
  Reject as a near-term path: BC from humans alone plays badly, and their engine is no faster
  than ours. Keep the KL-anchor idea for v11 (anchor PPO to our own champion, not humans). Note
  they give the agent the enemy's next moves by copying the monster RNG; we must not, since the
  advisor app cannot see that.
- **zhiyue/sts2-rl-agent**: pure-Python re-implementation at ~1,200 combats/s, PPO gets ~92%
  of Act 1 combats. Interesting for speed, but a re-implementation drifts from the real game.
  Better: ask the optimization thread whether an in-process fight reset in the real runner can
  reach a similar speed.
- **tomokinotes boss simulator**: confirms that paired fight-level tests settle what whole-run
  tests cannot. Already adopted (bench).
- **Doron Singer**: imitating humans makes picks worse; mechanical features beat card IDs.
  So human data goes in only as features (v9 component 3).

### Human player advice, and whether to use it

| Advice (sources below) | Our data | Decision |
|---|---|---|
| Remove Strikes at every chance; removal beats a mediocre 25th card | We keep almost all basics; deepest runs removed 5-6 | Test a Strike-first removal rule alone (v9 step 1) |
| Act 1: take damage and energy (Bloodletting, Pommel Strike, Twin Strike); avoid early Powers | Unknown for our agent | Feature only (pick lift), let data decide |
| Have a scaling plan by the Act 2 boss (Demon Form, Pyre, Barricade + Body Slam, Crimson Mantle) | Act 2 boss beaten 4% | Matchup evaluator must see scaling; add "has scaling" features |
| Have two real block cards before the first elite | Act 1 elites cost only 7.2 HP | Low priority |
| Save a defensive potion and full HP for the hardest bosses (Kaiser Crab, Test Subject) | Runs carry 2-3 unused potions | HP budget (v9 component 2) covers the HP half; potion saving later |
| Skip Primal Force, Rampage, Bludgeon, Perfected Strike, Fiend Fire (negative pick lift) | Unknown | Feature only |

Human data is correlational (pick lift compares runs that took a card with runs that skipped
it), so it can mislead in the same way our whole-run value network does. Hence: features and
single-rule A/B tests, never imitation.

### Decision

v9 = "Survive Act 2": Rewind Doctor (death-targeted branching over every macro decision,
causal labels), an HP budget for rests and paths, and a Strike-first removal rule. Details,
gates and budget in `docs/PLAN.md`.

Why not jump straight to learned combat (v10)? Because the data says many deaths are decided
before the fight starts, and Rewind Doctor is cheap (about a day of ROG time) and also produces
the restart points v10 and v11 need. If its cause report shows combat is the main cause, v10
starts early.

### How this decision will be graded

- Cause report: if fewer than 25% of deaths are fixable by any single macro decision, the
  "macro failure" reading was wrong and v10 moves up.
- v9 target: Act 2 boss 20/128 and score 2.5. Stop rule in PLAN.md.

### Resources not used yet (to try)

- HalfVulpes' released Ironclad policy as a reference ceiling (game version check needed).
- Spire Codex human replays (states and decisions) for the matchup evaluator's encounter
  pool and as a sanity check of our card pick rates.
- MetaBot "For AI Agents" data page; Reddit/Discord strategy threads for Act 2 bosses.
- The game's own content tables (card text, enemy move sets) as features (AlphaDefect: IDs plus
  content rows; removing engine numbers cost 8.3 points).

### Sources

- MetaBot Ironclad deep dive (4,616 runs): https://metabot.gg/en/slay-the-spire-2/guides/ironclad-deep-dive-cards-relics-archetypes
- MetaBot card win rates: https://metabot.gg/en/slay-the-spire-2/cards/win-rate
- Ironclad guide: https://slaythespiretwo.com/articles/ironclad-complete-guide
- vvsuby/sts2-rl-agent: https://github.com/vvsuby/sts2-rl-agent
- zhiyue/sts2-rl-agent: https://github.com/zhiyue/sts2-rl-agent
- Earlier sources: `docs/RESEARCH.md`

---

## 2026-12-14 (1): first research pass

Survey and ranked next changes in `docs/RESEARCH.md`. Main conclusions: whole-run tests at
192 seeds cannot see changes under ~0.1 score; build a fight bench; learn combat from paired
rollouts on saved fights; give the planner the engine's own numbers.

Grading (done 2026-12-14 (2)): the bench was built the same day and the ROG now uses 512-seed
gates, so the measurement advice was taken. Whether it raises the ceiling is not known yet.

---

## Self-review schedule

Every second version, or when a version misses its target, add a "Reflection" entry: which
planned changes worked, which predictions failed, what research was missing, and what to
change in how this thread plans.
