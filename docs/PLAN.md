# Model plan

Owner: the planning thread ("Plan each model version and roadmap"). It evaluates each version,
researches, and plans the next one, including its training budget. The ROG thread builds and
trains what is planned here. The reasoning and history behind this plan are in
`docs/PLANNING_LOG.md`; sources are in `docs/RESEARCH.md`.

Updated 2026-12-14. Champion on the fixed runner (512 seeds): v7 with the elite-avoidance rule, score 2.118, Act 1 boss 73%, Act 2 boss 2/496. (Earlier figures of 2.12 and Act 2 boss 4% came from a runner bug.)

## Long-term roadmap

| Version | Theme | Main new idea | Target on the 128-seed gate | Rough time |
|---|---|---|---|---|
| v8 (now) | Instruments | Fight gym, fight bench, matchup evaluator, per-seed card search | Gate tools that see 0.05 changes | finishing |
| **v9** | **Survive Act 2** | **Rewind Doctor**: every death is rewound to its macro decisions (path, rest, shop, removal, events, picks), each branch replayed, and the earliest decision that would have prevented the death becomes a causal label. Plus an HP budget that treats HP as a currency spent along the map. | Act 1 boss 85%; Act 2 hallway death chance per visit halved; Act 2 boss +10/128 over the fixed-runner baseline | 4-5 days |
| v10 | Learned combat | **Principles awareness** (docs/PRINCIPLES.md: draw-pile probabilities, cycle time, HP floor etc. as features, each with a behaviour check) before any pro-replay training. Combat policy network trained in the fight gym: BC from the planner, then policy improvement on saved fights with paired rollouts, focused where runs die (failure-driven restarts). Batched GPU inference server. | Act 2 boss 40%, first Act 3 boss wins | 1-2 weeks |
| v11 | One learned agent, distilled | Our entity transformer, OSC-ready (portability.md), **initialised by distillation**: teacher = SpireNet Ironclad (0.114.0, ROG only) plus Spire Codex top-player macro and our planner's combat. Then PPO with failure-driven restarts and hard-case replay from our archive, on 0.115.0. Gated on the SpireNet trial (decision D1). | Student within 5 points of teacher on A0; A0 Act 3 boss 30%+ then 80% | 3-4 weeks, ROG first, OSC when granted |
| v12 | Search at the hard fights | Information-set search at elites and bosses (hidden draws resampled) on the v11 value head (docs/specs/v12_search.md). Expectation +0 to +3 points (SpireNet's own ExIt: +2.6 on one character, about 0 on another); kept only if it passes D4. | +2 points on the bench at equal time | 1 week |
| v13 | Combine the winners | Best of v11 and v12 (plus planner rules that still add on top), larger network and more OSC compute, ascension curriculum to A10. See "v11 to v13 roadmap" below. | A10 win rate 85%+ (stretch 90%) | open |
| (sprint) | **Summit sprint** | Go-Explore search for a first verified Act 3 boss kill | one hop-verified kill (Tier A), then a continuous kill (Tier B) | target 3-7 days, in parallel with v9 |
| App | Advisor | Screen reading into the same state format; the v11/v12 policy recommends moves. | | after v11 |

**Final target: 90% win rate at Ascension 10**, the level of the best human players on
Spire Codex (saenn 90.1% over 684 runs, COLD RAIN 89.5% over 295). Milestones on the way: beat
the Act 3 boss at A0; 80% at A0; then climb the ascensions.

Reference points from published StS2 agents: a search-free learned policy reaches 80% at A0
(HalfVulpes, arXiv 2611.12088); AlphaDefect reaches 68% greedy and 73% with search at A10 with
Ironclad. These are on the same headless engine we use, so the targets above are reachable.

## Seed ladder: replay the same seeds until they are won (added 2026-12-14, Henry)

Today training games use fresh seeds each generation, and the 128/512 gate seeds are fixed only to
compare versions. Seed search, Rewind Doctor and the summit sprint replay a seed to produce labels
but stop after one pass. Henry's idea, made a training loop:

1. **Ladder set:** a pool of seeds (start with 64). For each seed keep its prefix tree (archive).
2. **Play until a win or a budget.** Each attempt forks the best known line (Go-Explore cell,
   Rewind alternatives, fight retries). A seed is "solved" when a line wins and replays verified.
3. **Learn from the difference.** At every fork on a winning line, sibling losing branches give
   advantage labels (win line outcome minus sibling outcome); in solved seeds also the reverse,
   from the death's last 12 floors back to the first decision that mattered. Heads (pick, skip,
   shop, rest, path, combat) train with a pairwise ranking loss on these same-state pairs.
4. **Distil:** re-play the solved seeds with the updated model and **no search**. A seed is
   "learned" when the model alone wins it. Seeds learned leave the ladder; new unsolved seeds enter,
   so the difficulty keeps rising.
5. **Guard against memorising seeds.** The model sees states, not seeds, but fixed seeds repeat
   decks and enemies. Every cycle measure (a) learned seeds, and (b) the same models on held-out
   seeds. If (a) rises and (b) does not, rotate seeds faster and add more per cycle. Report the
   gap in the planning log.

This unifies seed search, Rewind and the summit sprint under one loop: the sprint is the ladder's
search step for the hardest seeds, Rewind is its death analysis, the heads are its learner. Start:
after the summit sprint's first stage; the archive's tree and checkpoint cache (ARCHIVE.md) make it
cheap. Gate: learned-seed count and held-out score, and the ordinary 512-seed gate.

## Cadence: faster and faster (added 2026-12-14, Henry)

Henry's expectation: progress speeds up as new methods land, and no compute goes into training an
unchanged design. Rules from now on:

1. **Short cycles.** A change is built in at most 1 day and gated within 4 hours (512 paired seeds, or the
   fight bench for combat). It passes (adopted as the default that day) or fails (written to the log,
   removed from the loop that day). No change stays "in testing" for a second day.
2. **No self-play on an unchanged design.** CPU goes only to: gates, search and label generation
   (Rewind Doctor, the summit sprint, seed search), data for new heads, and benchmarks. More v8
   self-play generations are stopped.
3. **An idea queue is never empty.** At least five untested ideas are ranked below. When one fails or
   passes, the next starts the same day, and the planning thread adds new ideas from research,
   top-player data and each failure's lesson.
4. **Plateau alarm: 24 hours.** If no change has passed a gate in 24 hours, the planning thread is woken
   and re-ranks the queue with a bigger, structurally different step.
5. **Each version must change something structural**, not a parameter: a new model, a new label source, a
   new search, or a new data source. A version that only retunes is rejected at planning.
6. **Speed metrics** kept in PLANNING_LOG: gates passed per day, score gained per week (so far: +0.22 from
   the elite rule on day 1), and days from idea to verdict.
7. **Training efficiency report (Henry, Dec 14).** After every training run, and in every version
   report, state: build time (first commit of the version to first training start), training
   wall-clock hours, CPU/GPU hours, score at the start and end, **score gain per training hour**, and
   the gain per hour of the last 25% of training. Kept as a table in STATUS.md ("Efficiency") and
   PLANNING_LOG.
8. **Turning-point rule (planning decides the training amount).** Each version gets a budget set at
   planning (the "ceiling guess" and a maximum of hours). Training stops, and the next version takes
   the compute, when either (a) the gain per hour over the last 25% of training (measured on
   512-seed gates every ~4 h) falls below **one third of the gain per hour of the first 25%**, or
   below the gain per day the next queued structural change is expected to deliver, whichever is
   higher; or (b) two consecutive gates show no gain (paired t < 1); or (c) the hour budget is
   spent. A model that is flat while a better design is available is stopped, never extended.
   Gate checks are the only thing that decide this, not a feeling.
9. **Pipelining.** Version N+1 is built and tested on a small slice of compute (fight bench, 512-seed
   gates, short smoke runs) *while N trains*. The moment N hits the turning point, N+1's full
   training starts with no idle gap, and N's best checkpoint stays as the champion until N+1 beats
   it at a gate. The planning thread therefore wakes for the N+1 plan when N reaches about 50% of
   its budget, not after it ends.
10. **Never throw away what was learned (Henry, Dec 14).** Improving the model must carry over
   everything the earlier versions know. (a) *Warm start:* a new component starts from the previous
   one's behaviour, by weight reuse where the shape allows, otherwise by distillation or behaviour
   cloning on the old model's logged decisions, and must tie the old model on its bench before any
   new idea is added (the v10 combat net must match the planner first; v11 must match v10). (b)
   *Data persists:* every game, decision log, label (Rewind causes, seed-search outcomes, summit
   cells, matchup data) stays in the archive in the versioned schema, and is relabelled by new
   labellers instead of regenerated; old data is never deleted for a format change, only
   converted. (c) *Hand-built rules carry over as teachers or checks:* the planner, the elite rule
   and PRINCIPLES.md checks stay as baselines and regression tests. (d) *The champion changes only
   at a gate:* a new version replaces the champion only after a 512-seed paired win, and the old
   champion's checkpoint, config and code tag are kept so any regression can be bisected.
11. **Pre-training audit gate (Henry, Dec 14).** Before any new version's long training starts,
   `simulator/audit.py` (spec: docs/specs/audit.md) scans recent logs, replays and the encounter
   lists for bugs: fights with no combat actions, zero-HP-loss boss rooms, untranslated names,
   encounters missing from the bench or matchup list, impossible jumps, stuck/error rates,
   per-encounter outliers against Spire Codex human rates, and determinism. A FAIL blocks
   training. The planning thread reviews the report and a sample of replays for each version, and
   every bug found by hand becomes a new automatic check. First task: run it on the current
   fixed-runner data (it should flag the 2.5% stuck-state games).

### Idea queue (ranked by expected gain per day of work)

| # | Idea | Why now | Build | Gate |
|---|---|---|---|---|
| 1 | **Summit sprint** (above): Go-Explore search for a first Act 3 boss kill | Henry's goal; also makes labels | 1 day | verified replay |
| 2 | **Gold-spending shop head**: buy and remove together, trained on same-seed labels | Humans spend ~260 gold per shop; we hold ~255 at Act 2 entry | 1 day | 512 seeds + gold at Act 2 entry |
| 3 | **Skip head** from seed-search labels (39 of 129 changed picks were skips) | +0.34 upper bound | 1 day | 512 seeds |
| 4 | **Rest head** (heal vs smith by HP and next fight): humans heal at 76-85% below half HP | Rewind labels in progress | 1 day | 512 seeds, Act 2 entry HP |
| 5 | **Per-encounter play style** from bench results | Act 2 hallway death 18% | 0.5 day | fight bench |
| 6 | **Engine-exact numbers for the planner** (damage, block after modifiers, HP lost if the turn ends) | AlphaDefect: -8 points without them | 1-2 days | fight bench |
| 7 | **Two-turn lookahead at bosses and elites** (planner depth 2) | Act 2 elite death 50% | 1 day | fight bench |
| 8 | **Potion saving** for hard fights (runs carry 2-3 unused potions) | Plain rule, cheap | 0.5 day | 512 seeds |
| 9 | **Content-table features** (card numbers and text) in the matchup and pick nets | Rare cards are guesses today | 1 day | held-out error, 512 seeds |
| 10 | **Learned combat network** (v10; behaviour cloning already training) | The main structural step | 3 days | fight bench |
| 11 | **Top-player cloning** for non-combat choices (v11 start) | 3.68 M runs; cohort via API | 2 days | 512 seeds |
| 13 | **Seed ladder** (above): replay the same seeds until won, learn from paired branches, distil, rotate | Henry's idea; unifies search and learning | 2 days after the summit stage 1 | learned seeds vs held-out seeds, 512 seeds |
| 14 | **BC anchor loss during PPO** (AscensionAI): keep a KL/CE term toward the BC net (planner) with an auto-tuned weight | Their PPO ended at the heuristic's level (floor 15.4 vs 15.8) and capping the anchor regressed; the anchor is the mechanism behind Cadence rule 10 | 0.5 day inside v11 | bench parity at every round |
| 15 | **Relabel macro heads when the combat player changes**: deck and shop values depend on how well the deck is played (CMcour: training one decision model against stale versions of the others) | v10 replaces the planner; every pick/shop/rest label (seed search, Rewind) was made with the old player | automatic: rerun labellers on stored seeds | 512 seeds after each combat swap |
| 16 | **Per-card deck count input and position-invariant item scoring** (AscensionAI: counts needed for deck building; Balatro: item tokens scored by an intent dot product) | Deck-building heads must see exactly which cards are in the deck; shop/pick slots must not matter | in v11 design | held-out pick agreement, ablation |
| 12 | **Reopen elites** with the path head once combat improves | Rule (a) helps only while combat is weak | 1 day | 512 seeds |

Adding unproven changes still happens one at a time. Items 2, 3 and 4 touch different decisions, so
they can be built in parallel and gated one after another within a day each.

## Summit sprint: a first Act 3 boss kill within about a week (added 2026-12-14, Henry)

Two different goals, planned separately:

| Goal | Meaning | Route | Time |
|---|---|---|---|
| **First verified Act 3 boss kill** | One seed, one recorded action list, replayed in a fresh runner, ends with the Act 3 boss dead | Search: go-with-the-winners over saved states, fight retries, the champion as the default player | **Target 3-7 days** (about 60% chance within 7 days; I will say after day 2 if the Act 2 boss stage shows no chance) |
| **Regularly beats Act 3** (a win rate you can quote) | The agent does it live on unseen seeds | v10/v11 | 6-10 weeks |

**What a sprint kill is and is not.** It is a real game won with legal moves, replayable and checked.
It is not the agent playing blind: the search tried many lines on the same seed and kept the one
that worked, so it uses knowledge of random outcomes that a live player does not have. It proves the
game can be beaten with this engine and deck-building, and it gives winning lines to learn from. The
win rate of the live agent is a separate number, and the sprint will not change it by itself.

### Method: Go-Explore on the real game

1. **Archive of states.** Every game writes a pre-room checkpoint (`write_continue_save`) at each
   room entry. Each checkpoint is a cell keyed by (act, floor, HP fraction bucket, deck-size bucket,
   relic count bucket), storing the full action list from the seed, and the best checkpoint per cell.
2. **Pick a cell to restart from.** Weights favour deep cells and cells with high HP (so Act 2 and 3
   boss cells), plus a bonus for cells not tried recently. One in four restarts goes to the deepest
   cell regardless.
3. **Explore from the cell.** Load the save, play on with the champion plus randomness: a policy
   variant from `fight_search.VARIANTS` (five play styles), different draw-pile shuffles, and with a
   small chance a different macro choice (rest vs smith, path, skip vs pick). Every room entered
   writes a new checkpoint; a cell is replaced when a run reaches it with more HP or a better deck.
4. **Boss and elite fights get many tries.** A fight cell is retried with 20-50 variant/shuffle
   combinations (the same rollout search `fight_search.py` and the bench already do), because
   one lost fight costs only seconds when the pre-fight save exists.
5. **Finish and verify (revised 2026-12-14 night, after the ROG found that whole games do not replay exactly).**
   Saved fights replay exactly; whole games do not (5 of 12 pairs differ even with the avoid list, and
   under heavy CPU load the runner skipped or cut short 2 of 107 boss visits). So a kill is verified in
   **hops**, on a quiet machine:
   - The line is a chain of hops, each from a saved pre-room checkpoint to the next one (room by room;
     hop = checkpoint + actions). Search (Rewind, Summit) works only from pre-room checkpoints and
     checks every hop on creation: replay it 3 times from its checkpoint, final state hash identical
     all 3 times, else the hop is discarded (never "2 of 3").
   - **Tier A, hop-verified kill:** a chain of hops from a start-of-game state to the Act 3 boss dead,
     every hop 3/3 identical, the boss fight hop replayed 5 times, the runner commit and load stamp
     recorded, no fight flagged "skipped" (boss/elite ending within 2 decisions raises), machine load
     under the cap. This is what the sprint reports.
   - **Tier B, continuous kill (the real goal):** the agent plays one uninterrupted game, no checkpoint
     splicing, to the Act 3 boss dead, and the game's own log shows it. A Tier A chain becomes a Tier B
     target: the learned/search policy is trained on the chain's boss fights and decisions until it
     reproduces a kill live. Report both, never mix them.
### Budget and order (without derailing v9)

- CPU split while the sprint runs: **60% sprint, 40% v9** (Rewind round 2, A/Bs). The GPU stays on the
  v10 behaviour-cloning job. Games at the full machine: ~4.3 per second; the sprint's expected cost is
  ~1M game-equivalents spread over the week, so it is likely to run mostly on reload speed: **the
  warm runner pool (optimization thread) is worth more to the sprint than anything else.**
- Stages (each has a decision point, so the sprint does not run blind):
  1. Day 1: build `simulator/summit.py` (archive, cell choice, restart, verification). Run on 32 seeds.
  2. Days 2-3: first **Act 2 boss kill**. Today's rate is 2 in 496 plain runs, so this stage shows
     whether search can lift a 0.4% event to routine. Stop rule: if no Act 2 boss kill after
     ~300k game-equivalents, the sprint is re-planned (e.g. a fight search over a bigger variant set,
     or a deck search first) rather than left running.
  3. Days 3-7: Act 3 floors and the Act 3 boss (the Doormaker may be removed in newer patches; use
     whatever boss the current build presents). Repeat on the seeds that reached furthest.
- Seeds: start from the 512 fixed gate seeds plus fresh ones, favouring seeds where plain play already
  reached the Act 2 boss.

### By-products that feed v9 to v11

- Every cell is a same-state branch, so the archive adds Rewind-style labels for free.
- Winning and near-winning lines are demonstrations for the v10 combat network and v11's macro
  warm start (the per-seed "learn from the winning decks" idea, at full depth).
- Cells at the Act 2 and Act 3 bosses are the practice states v10/v11 need (failure-driven restarts).

### Risks

- Reload cost: 0.9-5 s per load can make a boss cell cost minutes per 50 tries.
- Runner non-determinism makes a found line fail verification; mitigated by checking the line early
  (replay from the seed whenever a cell is first reached) and discarding the cells that do not replay.
- Search may find that the Act 2 boss is not beatable by this deck pool at all; the Act 2 stage tells us in two days.

## v9: Survive Act 2

### Evidence (live branch, 48 recent evaluation runs, plus STATUS fight report)

- HP lost per hallway fight doubles from Act 1 (7.0) to Act 2 (15.4). Act 2 elites cost 18.4.
- 18 of 47 deaths started the fatal fight at 15 HP or less, 17 of them in normal monster rooms.
  The agent walks into fights it cannot survive. That is a macro failure (path, rest, healing),
  not only a combat failure.
- Decks keep 8-9 of the 9 starting Strikes/Defends to the end, and reach 23-31 cards by Act 2.
  Human players remove Strikes at every chance (sources in PLANNING_LOG). The two runs that got
  deepest had removed 5-6 basics and had 11 upgrades.
- 192-seed tuning of single knobs is exhausted. The parts of the thinner-deck idea do nothing
  alone, which fits "the decisions are wrong in specific situations, not wrong on average".

### Component 1: Rewind Doctor (the new idea)

A run is deterministic given the seed and the action sequence (checked; small runner noise at
event card rewards). So for every death we can go back and ask what would have saved it.

1. For each losing run, list its macro decisions in the last N floors before death (default
   N = 12): path forks, rest site (rest/smith/other), shop purchases and removals, event
   options, card picks, potion purchases.
2. For each decision, replay the seed to that point with the same earlier actions, take each
   alternative (cap 4 per decision), and let the champion finish. Two replays per branch to
   average over runner noise.
3. Label each (state, option) with the branch outcome (acts cleared, floors, boss beaten).
   The earliest decision whose change turns the death into survival past the next boss is
   tagged as the "cause". Causes are counted by type (rest, path, removal, pick, shop, event).
4. Train the macro heads on these same-state, same-future comparisons (pairwise ranking loss),
   not on whole-run outcomes. These labels are causal and far less noisy than the value
   network's, and they concentrate on the decisions that actually lose runs.
5. The cause counts are a report in their own right: they tell the next planning round which
   macro decision type is costing the most runs.

Why it is new: `seed_search.py` branches card rewards only, greedily, from the start of the
run. HalfVulpes restarts training episodes at failure points but does not attribute causes.
Rewind Doctor branches every macro decision type, works backwards from deaths, and keeps the
attribution. It uses replays only for training labels; the agent never sees the future at
play time, so it stays valid for the advisor app.

### Component 2: HP budget

The matchup evaluator predicts HP lost per encounter. Use it to plan HP like money:
- Expected HP cost of each map path to the next rest/boss = sum over its rooms of the matchup
  model's predicted loss (by room type and act pool), with its spread.
- Rest-site rule: rest when projected HP at the next boss (or next elite) falls below a
  margin learned from Rewind Doctor labels; otherwise smith.
- Path choice: maximise projected deck gain subject to P(HP falls below 0 before the next
  rest) < threshold. This replaces the fixed `map_*` priorities.

### Component 3: Human prior for deck building (cheap, tested alone)

- Removal priority: Strike before Defend before curses-equivalent, every shop when affordable
  (gold reserve allowed for a key relic).
- Card prior: MetaBot pick lift per card (4,616 human Ironclad runs) as an input feature to the
  deck model, not as imitation. Doron Singer's results warn that imitating humans plays worse;
  a feature lets the model use it only where our data agrees.

### Order and gates (one change at a time)

| Step | Change | Gate |
|---|---|---|
| 0 | Bench A-vs-A sanity, thin-deck combo at 512 seeds | **bench exact (0 difference); thin-deck rejected (t 0.38)** |
| 1 | Strike-first removal rule alone | **lost: 2.07 -> 2.00 (512 seeds), dropped** |
| 1b | Henry's routing rule: avoid elites, prefer ? and shops; variants (a) all acts, (b) Act 2+ only | 512 seeds; also Act 1 boss clears and relics at the Act 1 boss |
| 2 | Rewind Doctor data run (no policy change): cause report | report only |
| 2a | Human profile: reference cohort done (docs/data/codex_profile_v0.113-0.114.json). Top-player cohort via the live API (`/api/runs/list?username=`, `/api/runs/shared/{hash}`, `/api/leaderboards/elo`), script `codex_top.py`; compare top vs average vs our agent | report only; each big gap becomes a candidate change. Known gap: we hoard gold (~255 at Act 2 entry) while humans spend ~260 per shop visit |
| 2b (moved up) | Pick/shop heads on same-seed labels (seed search +0.34 upper bound, mostly more skips) plus Rewind labels, pairwise ranking loss | 512 seeds |
| 3 | Rest-site head trained on Rewind labels | 512 seeds |
| 4 | Path head / HP budget | 512 seeds, plus HP at Act 2 floor 6 |
| 5 | (moved up to 2b) | |

Primary metrics: death chance per visit by act and room (Act 2 hallway: ours 16.2%, average human 2.6%, top player 0.14%), Act 2 boss beaten (count), HP entering Act 2 floors 4-8, score. Minimum,
average and maximum floor are reported every time.

### v9 budget (ROG: 14C/20T, RTX 4060, ~4.3 games/s with 48 workers)

| Item | Games | Time |
|---|---|---|
| Rewind Doctor: 1,000 deaths x ~10 decisions x ~3 options x 2 replays | ~60,000 | ~4 h |
| Second round after the first heads are in | ~60,000 | ~4 h |
| Matchup data (continuing) | 4,000 per cycle | ~15 min per cycle |
| Gates: 5 steps x 512 seeds x 2 arms | ~5,000 | ~20 min each |
| GPU fits (heads, matchup) | | < 10 min each |

Total v9 compute: about 1 day of the ROG. The rest of the 4-5 days is building. The loop keeps
the CPU busy with Rewind runs between gates so nothing idles.

### Infrastructure moved forward into v9 (decided 2026-12-14 15:30 UTC)

Infrastructure changes do not change what the agent decides, so they are gated by equivalence,
not by score, and they do not count as the "one unproven change" of a step.

1. **Warm runner pool with in-process fight reset (sts2-fastsim): adopt in v9 now.** Rewind
   Doctor, the bench and the gym are all limited by 0.9-5 s per reload. Equivalence gate before
   switching: (a) 200 saved fights replayed with the same actions and shuffles in a fresh runner
   and in the warm pool must give identical states at every step; (b) bench A-vs-A with the old
   runner as A and the warm pool as B must show no difference (death rate and HP lost within
   the A-vs-A interval). Behind a config flag so it can be switched off.
2. **Batched GPU inference server: not in v9's play path.** v9's networks (value ensemble,
   matchup model, rest/path heads) are small; numpy on the CPU costs far less than the game
   engine, so moving them to the GPU would not speed games up. The server becomes the play path
   in v10, when the combat network is large enough for batching to matter. Before then: measure
   its latency and throughput with a v10-sized network (e.g. 4-layer, width 256) and 48 clients.
3. **Use the idle GPU now for v10 pre-training.** Log every planner combat decision (state,
   legal actions, chosen action, planner scores) from all v9 games; train a v10 combat network by
   behaviour cloning of the planner on the GPU in the background. This costs no v9 gate time and
   gives v10 a network that already ties the planner on day one. Report its agreement with the
   planner on held-out decisions (target > 85% top-1) and run it on the bench as a side check.

### Stop rule

**Fixed-runner baseline (512 seeds):** old champion 1.899, Act 1 boss 63%, Act 2 boss 0/496, Act 2
hallway death 18.1%, Act 2 elite 50.6%; with the elite rule (adopted) 2.118, Act 1 boss 73%, Act 2
boss 2/496, Act 2 hallway death 18.7%.

Baselines before commit c53901e are inflated (Kaiser Crab and possibly other fights were
skipped by a runner bug, so Act 2 boss counts and Act 3 scores count fights never played). Every
v9 target is measured against the champion re-run on the fixed runner (512 seeds), recorded
here when it lands.

If after steps 1-4 the Act 2 boss count has not risen by at least 10 of 128 over that baseline,
or the Act 2 hallway death chance per visit has not fallen by a third, v9 stops, and the cause
report decides whether v10 (learned combat) starts early.

## What the ROG thread should build for v9

- `simulator/rewind.py`: list macro decisions in a finished run's trace; branch them; write
  `.data/rewind/labels.jsonl` (state snapshot, options, outcomes) and `cause_report.json`.
- A `strike_first_removal` param in `agent_v5.py` (off by default) for step 1.
- A rest head and a path head in the deck model fed by Rewind labels, each behind its own param.

## v11 network sizing on the RTX 4060 (planning estimate, 2026-12-14; backlog item 2)

Calculated, not measured. Assumptions: transformer with 4x feed-forward, parameters = 12 x layers x width^2,
64 tokens per state (hand up to 10, distinct-card tokens for piles with counts about 25, enemies up to 5,
relics, powers, potions, scalars), forward cost = 2 x params x tokens + attention, effective throughput
8 TFLOPs in fp16 (about 25% of the 4060's peak) or 3.5 TFLOPs in fp32, training = 3x a forward pass,
optimizer state 16 bytes per parameter, batch 512, fp16 activations.

| Size | Layers x width | Params | GFLOP per forward | Inference fp16 (decisions/s) | Inference fp32 | Training fp16 (samples/s) | VRAM, batch 512 |
|---|---|---|---|---|---|---|---|
| S | 4 x 128 | 0.8 M | 0.11 | 73,000 | 32,000 | 24,000 | 1.2 GB |
| M | 4 x 192 | 1.8 M | 0.24 | 33,000 | 15,000 | 11,000 | 1.7 GB |
| L | 4 x 256 | 3.1 M | 0.42 | 19,000 | 8,300 | 6,400 | 2.3 GB |
| AlphaDefect | 6 x 256 | 4.7 M | 0.63 | 12,700 | 5,600 | 4,200 | 3.5 GB |
| XL | 8 x 320 | 9.8 M | 1.30 | 6,200 | 2,700 | 2,000 | 5.9 GB |

What this says:
- **Demand.** We make about 4.3 games per second, roughly 1,300 combat-heavy decisions per second (110 M a day).
  Inference at sizes S to AlphaDefect (12,700 per second) covers it with 10x spare, so the GPU can serve the games and
  train at the same time; the games, not the GPU, are the limit.
- **Training budget.** AlphaDefect used 1.3-6.7 B decisions per character. At 4,200 samples per second and 4 PPO
  passes, the 4060 consumes about 90 M fresh decisions a day, about the rate we produce them. 1.3 B decisions is
  **about 2 weeks** for size AD and about 5 days for size M; 6.7 B is 2.5 months for AD. So start with **M or L
  (1.8-3.1 M)**, which a first version can finish in under a week, and grow to AD only if the late-gain rule
  (Cadence 8) says the small one has saturated. The ceiling-vs-size question is answered by a width sweep on
  behaviour cloning of the planner, which costs hours.
- **Two-pass encoder and future-readout head (AlphaDefect).** The second pass roughly doubles the forward cost
  (size AD becomes about 6,300 decisions per second, still above demand) and the readout head is small. Use
  the readout head from the start (cheap, extra supervised signal from the same games) and add the second pass
  only after a clean ablation on BC data.
- **VRAM** is not the limit up to AD; the batch size is. The CPU side (state encoding in Python) will cap
  throughput before the GPU does: measure encoding cost per state first, and encode in the game worker
  processes, not in the learner.

First measurement task for the ROG (1 hour, free GPU time): build random-weight networks of sizes S to XL,
measure forward and training samples per second and peak VRAM at batch 128/512 in fp16, and measure the
state-encoding cost per decision; overwrite this table with measured values. Then the width sweep on BC.


## Combat net (v10) next steps (decided 2026-12-14 night; behaviour cloning reached 87.4% top-1 vs the 85% target)
Agreement is not parity (Cadence rule 10), and it is a necessary check only. Order, one change at a time, on the idle GPU:
1. **Parity on the bench.** Play the net as the policy on `bench_set_v2` against the planner, same shuffles: death rate and HP
   lost per fight, overall and by encounter, within the A-vs-A interval. Also report where it disagrees and which fights it
   loses. Fail = fix data (hard fights weighted up), not the architecture.
2. **Feature ablation (PRINCIPLES C1):** train the same net with and without the draw/discard/exhaust counts, probability of each
   card next turn and reshuffle timing; compare held-out agreement, bench HP lost, and loss on fights with draw-dependent turns.
3. **Size sweep** (S, M, L from the sizing table) on BC: pick the smallest size within 1 point of the best.
4. **Improvement by paired labels (the real v10 step):** on hard encounters (Act 2 hallway, elites, bosses), for each decision try
   the net's top 3 actions with the same shuffles and finish with the net; label = HP difference; train the policy to prefer the
   better action (advantage-weighted), start from the BC net so it ties first. Rounds of about 3,000 labelled decisions per
   hour; gate each round on the bench, then 512 seeds.
5. **Use at play time** only after parity: first as a prior and leaf value inside the planner's search (net-guided planner), then alone.
Data filter: exclude fight-skipped, over-load and tainted games from all of these.

## Plateau response, 2026-12-14 night (24-hour alarm, Cadence rule 4)

Champion gen 60 is flat at 2.128 on the gate; about 62,000 self-play games of the same design did not beat it. By Cadence 8 that run is over
(late gain per hour = 0): the v7/v8 self-play loop stays **stopped** and its row in the STATUS efficiency table reads "stopped: flat for 18 h". The next
structural change is **v10: the learned combat player**, fed by every verified line we have. Order, with the compute each part uses:

| # | Work | Compute | Gate / output | Time |
|---|---|---|---|---|
| 1 | **Combat net parity** on `bench_set_v2`, split by seed into train fights and **held-out fights** (all numbers on held-out only) | CPU bench, GPU idle ok | HP lost and death rate within the A-vs-A interval of the planner; list the worst encounters | hours |
| 2 | **Paired-label rounds** on the hard fights (Act 2 hallway, elites, bosses): top-3 net actions, same shuffles, finish with the net, label = HP difference; advantage-weighted update, start from the BC net | CPU rollouts (most of the machine), GPU fit | each round: held-out bench, then 512 seeds when the bench moves | rounds of 3-4 h, first result today |
| 3 | **Use Summit and Rewind verified lines as labels:** (a) winning boss/elite hops are demonstrations (weighted BC for the net); (b) every lost attempt from the same pre-fight save is a paired negative, giving win-vs-loss labels from the **same state** on boss fights; (c) the decks that won the Act 2 boss are positives for the matchup and deck heads | no new compute; archive reads | boss-fight held-out loss and bench | with 2 |
| 4 | **Elite readiness replaces the avoid rule** (PRINCIPLES P3; top players take 2x the elites): take an elite when the matchup model's predicted death chance for this deck vs the elite is under a threshold T and HP is above a floor; sweep T in 5, 10, 15, 25% and HP floor 60/70% | CPU gate on a quiet slot, matchup model already fitted | 512 seeds vs rule (a): score, elite death, relics gained | 1 day |
| 5 | **Macro heads from checkpoint-based seed search** (gold-spending shop head, skip head, rest head; specs/macro_heads.md): labels from branches started at saved pre-reward checkpoints, not whole-game replays | CPU labels | each head alone at 512 seeds | 1 day each, after 2 has the machine's mornings |
| 6 | **Draw-pile modelling is part of v10 (Henry, Dec 14), not an optional ablation.** BC net v2 = current inputs + draw/discard/exhaust counts per card, exact `p_in_next_hand` per card (hypergeometric, with the reshuffle when the draw pile is shorter than the draw), `p_reshuffle_next_turn`, and a **next-turn potential** feature: sample K = 8 next hands from the real pile composition and average the planner's best-play value (a small simulation, about 10 ms). The same potential is the planner's leaf term for plays that spend or keep draw cards. Train v2 now (BC takes hours), run parity beside v1, and use v2 for the paired-label rounds if it matches parity (expected: it should beat v1 on turns whose best play depends on draws). Keep v1 as the ablation baseline; the size sweep follows | GPU only | held-out agreement, bench parity, and a draw-dependent subset (turns where a key card's p is between 20% and 80%) | parallel, GPU |

Cutover rule (one champion at a time): the net replaces the planner as the champion only after a 512-seed paired win at the gate on a quiet machine; until then it is a
bench-only candidate. New champion = new row in the efficiency table, and the old champion's checkpoint and code tag are kept (Cadence 10).

Compute split until the first cutover: GPU 100% on the net (steps 1, 6, fits of 2); CPU 70% on step 2 rollouts and Summit's boss-fight attempts (they feed step 3), 30% on gates
(steps 4 and 5, alternating) so the quiet-runner cap holds. The idle self-play share is gone, which is why the plateau does not return.

Speed thread: switch to the fast runner **only after** its equivalence gate (200 saved fights replayed with the same actions and shuffles, identical states at every step, and bench A-vs-A = 0
against the old runner). The warm pool for in-process fight reset is the first thing to switch because step 2 is mostly saved-fight rollouts, where exactness is checkable today.
MacBook: see the work list sent with this plan; it takes work that does not need exactness against the ROG, and any rollout work only after a 50-fight equivalence check against ROG results.

### Human-coverage additions to v10 (2026-12-14, Henry: "is that all a human considers?"; docs/specs/human_coverage.md)
The coverage audit found six gaps. Scheduled into v10 as inputs and heads on the same BC-then-paired-labels recipe, each its own ablation: (1) monster history and patterns (enemy
id embedding, last 4 moves seen, deterministic-cycle table, never the hidden roll), (2) deck-need features and the per-boss matchup (the deck's win condition), (3) potion inputs and
actions, (4) event option head from same-seed branches, (5) HP-fraction and risk inputs with the style selector, (6) boss id of the current act as a feature. v11: relic/deck attention,
learned multi-turn value head, risk-sensitive objective, run-level macro value. The first job: extract the enemy move tables from the assemblies (also audit check 11).

**Monster book (Henry, Dec 14; docs/specs/monster_book.md):** the model must know every monster's move table and transition rules (not the hidden roll), so it plans for the next 2-3 turns,
bosses first. Built from the assemblies, checked against our logs' observed intent sequences and the wiki/tutorials. First ROG job together with the enemy-table extraction; inputs go into the
net as ablations, the planner's enemy side uses the book's expected damage over the next 2-3 turns. Exact probabilities (at-least-one-of-a-set, next-turn best play) are computed, not estimated.

**Game book (Henry, Dec 14; docs/specs/game_book.md):** the monster book generalises to every game table (cards x upgraded, relics, potions, powers/statuses, events, rooms, ascension
rules), extracted from the assemblies, verified row by row against the live engine, cross-checked with the wiki, and fed to the nets as numeric row vectors plus id embeddings (v10), relic/power/card
attention (v11). One extraction job and one verification harness serve the monster book, engine-exact numbers (idea 6), audit check 11, and later the app.

### Parity result and the fix (2026-12-14 night; v1 net on bench_set_v2, 946 paired fights)
v1 (no pile features) **fails parity**: planner 18.93 HP lost per fight and 147 deaths (15.5%), net 24.87 HP and 224 deaths (23.7%), gap +5.94 HP (t 16.9, so the paired standard error is about 0.35);
worst encounters Slithering Strangler+Twig Slime M +19.8, Globe Head +14.9, The Obscura +13.6, Spiny Toad +12.3, Brute Raider +11.4. Reading: compounding errors, since the net saw only planner-visited states.
Planning review of the ROG's DAgger fix (planner and net play half each, planner labels, held-out excluded, then v2 with pile features and a re-run of parity): **approved with five changes**.
1. **Split held-out by game (seed), not by fight**, and stratify so every encounter has held-out fights; fights from one game share a deck and must not be on both sides.
2. **More than one DAgger round:** round 1 as planned (mixture 50/50), round 2 with the round-1 net only (mixture 25% planner), dedupe states, up to 3 rounds; stop when the held-out gap is under +1.0 HP with deaths within 2 points (the pass rule; the noise interval is about 0.7 HP).
3. **Loss weighting by regret:** weight each decision by the planner's score gap between its best and second-best action (near-ties are cheap, big gaps are costly), or train on the softmax of the planner's scores as soft targets; add the worst five encounters at 3x weight.
4. **Plan B in parallel (GPU is idle anyway): the residual reranker.** The net does not choose actions from scratch; it takes the planner's top-5 candidate plays with the planner's score as an input and outputs a score adjustment, initialised to zero. At initialisation it **equals the planner exactly (parity by construction)**, and the paired-label rounds improve it from there. This also fits Cadence rule 10 and the net-guided planner (step 5 in the combat-net plan). If parity is not reached after DAgger round 2 (gap over +1.5 HP), the reranker becomes the v10 path and pure imitation is dropped.
5. **Time box: 6 hours.** The imitation net's only value is as a base; the improvement comes from the paired-label rounds, so do not tune imitation further than needed.

**Ascension note (final target A10):** the monster and game books are A0 values. Before any A1+ work, extract per-ascension columns (HP, damage, move changes and the ascension that triggers each) and add `ascension` as an input; never reuse A0 numbers for A10. Doormaker is not in this build; Act 3 bosses are Aeonglass, Queen, Test Subject.

**Portability (Henry, Dec 14; docs/specs/portability.md):** v11 and later are designed so they can move to a Linux GPU cluster (Ohio Supercomputer Center, if access comes): config-driven runs, container recipe, game files mounted not bundled, a Linux-runner equivalence gate (50 saved fights identical to the ROG), actor/learner split through columnar shards, checkpoints and resume that fit batch walltimes. Nothing is ported now. The cluster would lift both game rate and training throughput 10-50x, which matters from v11.

### Paired-label budget with the fast runner (2026-12-14 night)
Fast runner passed bench A-vs-A (405 of 405 pairs identical; sts2-fastsim d933c23): about 20x rollout throughput without timeouts, 1.63x wall time under full load; saved fights only, whole games stay on the old runner.
Earlier estimate: about 2 s per rollout, 20 rollouts per labelled decision, 20 workers = about 3,000 labelled decisions per hour. Plan with a conservative **10x** (not 20x, since load and fit time eat part): about **30,000 labelled decisions per hour**.
Round design: 1 hour of labelling (about 30,000 decisions on the hard encounters, train/held-out split by game) + 20-30 minutes of GPU fit + 15 minutes of bench = about **2 hours per round, up to 8-10 rounds a day** (was 3-4 hours). Turning-point rule (Cadence 8) per round: stop a design when two rounds in a row give under 0.3 HP per fight on the held-out bench.
Spend it on breadth first: all five worst encounters from the parity report at 3x, then Act 2 hallways, elites, bosses. Keep the top-3 candidates at 8 rollouts each for the first rounds (low variance on large gaps), 16 for near-ties. Check each round's labels for the audit's quiet-runner condition; rollout results must carry the fast-runner stamp so datasets can be separated from old-runner data.

Residual reranker: full design in `docs/specs/reranker.md` (hook next to `agent_v5.q_blend`, top-5 planner candidates, zero-initialised bounded correction, paired-label listwise loss with an L2 pull to the planner, on-policy rounds). The ROG resumes with: (1) rerun the killed held-out parity of the v2 net, (2) build the reranker from the spec beside it, (3) start paired-label rounds with whichever has parity (the reranker has it by construction).

### SpireNet finding (2026-12-15; docs/RESEARCH_SPIRENET.md)
A public MIT project (YuuLuo/spirenet, StS2 build 0.114.0) released Ironclad weights at **87.6% win at A10** (19.4M-param entity transformer, about 15 B training samples, greedy, no search), plus the training code (async PPO, HL-Gauss value, kickstart distillation,
hard-case replay, exploration mixing) and a host that runs the real game headless. Consequences: (1) from-scratch training at that scale is infeasible on one RTX 4060; fine-tuning or distilling their weights is the realistic route to our A10 target (90%, 2.4 points above); (2) v12 search expectation drops to +0 to +3 points (their ExIt: +2.6 on one character, about 0 on another); (3) the advisor app can build on SpireAdvisor's in-game mod and server protocol instead of screen reading;
(4) v10 (planner + reranker) continues in parallel as the fallback and an independent signal. First steps: check our `sts2.dll` build against 0.114.0/0.115.0, run their weights on our game for 100 games at A0 and A10, replay-equivalence test of 20 of their winning games in our runner, ask the author about weight use. Decision rule: build matches and numbers reproduce within 3 points -> adopt as v11 base (their host, tokenizer, architecture) with kickstart and our hard-case archive.

**Route scorer (Henry, Dec 15; docs/specs/route_scorer.md):** v10 gate 4b after elite readiness (4a): enumerate routes to the next rest or boss, score each by matchup-model HP cost, room values and a risk term, replan at every fork; 512 seeds. Today's path choice is greedy by room type plus the elite-avoid rule; the full-map DP (`plan_path`) is off. Learned whole-route planning stays in v11.

**Build migration (Henry, Dec 15; docs/specs/build_migration.md):** target 0.115.0 (beta, Dec 11, last planned patch before the year-end break). Step 0 now: turn off Steam auto-update on both machines and pin a copy of the current build (version, dll SHA). Then, after the first paired-label round, install on the ROG then the Mac, rebuild the runner, re-run the fast-runner equivalence, determinism and audit, re-extract the books, rebuild bench_set_v2, re-baseline the champion at 512 seeds. Every artifact carries the dll SHA; builds are never mixed. SpireNet v2.1 needs a pinned 0.114.0.


## v11 to v13 roadmap (Henry, Dec 15: "v11 on OSC first, then v12, then distill and combine at v13"; docs/SUGGESTIONS.md)
**Recommendation: pull distillation forward into v11, keep search as v12, combine at v13.** Reason: the distillation is the cheapest way to a strong start (their 15 B samples are out of reach, their weights are not), and v12 search is the weakest bet (+0 to +3), so it should not sit before the strongest one. OSC training is worth starting on v11 only if the student exists; nothing needs OSC to begin the BC stage (a few hours on the RTX 4060).

### Can v13 beat the existing models? (honest, guesses marked)
- AlphaDefect (68% greedy, 73% with search, A10): likely yes (about 75% chance, guess) once v11 matches its teacher.
- SpireNet (87.6% A10 greedy): a distilled student normally lands at or a little under its teacher. To pass it we need something it lacks: search at hard fights (+0 to +3), our hard-case archive and failure-driven restarts on 0.115.0, the monster and game books as inputs, and far more compute than our one GPU. Chance of beating 87.6% at A10 by v13: about 25-35% (guess); of reaching 80%+: about 60%. Their stack is MIT, so our own advantage is mainly the combination, not the recipe. Weights have no stated licence: private use only; no publishing of distilled weights and no contact with the author without Henry's OK.
- The target of 90% is human-top level; the ceiling gap (87.6 to 90) is the part we should not promise.

### Build issue (the main technical risk)
SpireNet runs only on 0.114.0 (dll SHA ddceb879...); our target is 0.115.0 (build_migration.md). Teacher games are therefore played on a pinned 0.114.0 copy on the ROG. Distillation data (state, action probabilities, value) is re-encoded into our format: usable on 0.115.0 only where card, relic, power and monster rows match, which is checked by the build diff (no Ironclad changes were listed for 0.115.0, so most should carry). Student training and all self-play then run on 0.115.0. If the diff shows Ironclad-relevant changes, the student trains on 0.114.0 data only and we migrate later.

### Compute (planning estimates, not measurements)
- Teacher data: 100k decisions per 100 games of ~1,000 decisions; 20-50k teacher games (20-50M decisions) is enough for BC. ROG does ~110M decisions/day of our own play; teacher games cost more per decision (19.4M net, GPU), so about 1-2 days.
- Student size: AD (6x256, 4.7M, ~4.2k train samples/s on the 4060) for BC and early PPO; a SpireNet-sized 19M net needs ~4x more.
- RL stage: SpireNet used ~15 B samples (4x RTX 5090). Our ROG: ~110M decisions/day, so 15 B would take ~136 days. Fine-tuning from the distilled start should need 1-5% of that (150-750M, i.e. 1.5-7 days on the ROG, guess).
- OSC: the bottleneck is CPU actors running the game, not GPU. About 1,000 cores would be roughly 25-40x the ROG, so 15 B samples in about 4-6 days (very rough); GPUs: 4-8 for the learner. Request GPU-hours and CPU-core-hours, not a GPU count.

### What we need from OSC (Henry's part)
Account and project allocation; whether the Ascend partition is still available (a page said it was decommissioned: recheck); Slurm, Apptainer, 7-day maximum walltime (resumable checkpoints, rule 6 of portability.md); a place for the game files (his licensed copy mounted, never in the repo or image: check OSC's rules on game files) and outbound access for GitHub; CPU nodes for actors. A first-day plan is in `docs/specs/portability.md`; the Linux runner equivalence gate must pass before any run.

### Risks
1. SpireNet trial fails or does not reproduce (build, host refusal, numbers). 2. Build mismatch makes teacher data partly invalid. 3. Student stalls under the teacher. 4. OSC access late or restricted. 5. Search adds nothing. 6. Overfitting to their action distribution (fixed by hard-case replay and our own PPO). 7. Licence/ethics limits.

### Decision points
- **D1 (SpireNet trial on the ROG; 100 games A0 + 100 games A10, replay equivalence of 20 wins).** Reproduces within 3 points (A10 >= 84.6%) -> distillation plan above. 80-84%: still distil, but v11 also trains the independent BC+PPO branch and compares. Below 80%, or the host cannot run on our machine in two days: **fallback = v11 from our own BC (Codex top players + planner combat) then PPO**, SpireNet kept as a design reference (recipe items as ablations); the roadmap is v10 -> own v11 -> v12 -> v13 without the teacher.
- **D2 (after BC distillation, held-out A0 fights and 512 games):** student within 5 points of the teacher's win rate -> start PPO; else fix features (draw pile, books) first, up to two rounds.
- **D3 (OSC):** allocation granted and Linux gate passed -> move the RL stage there; not granted within two weeks -> continue on the ROG with the small student and the Mac as second worker.
- **D4 (v12):** search must give +2 points on the bench at equal wall time within one week, else dropped and the week goes to more PPO.
- **D5 (v13):** combine only components that each passed their gate; compare against the plain longer-trained v11 as a control.
Time-boxes and stopping rule follow Cadence rules 7-11 (efficiency report, turning-point rule).


**v11 prep in parallel with v10 (Henry, Dec 15; docs/specs/v11_prep.md):** packages A-E (teacher wrapper, student architecture, distillation trainer, OSC container and Slurm workflow, ROG/OSC dual-machine rule); first gate is D1 (SpireNet trial) and the Linux runner equivalence gate.

**OSC facts (Dec 15):** Pitzer, about $420, V100s, game files not copied; OSC is GPU-training-only for v11 (docs/specs/v11_prep.md, "Re-plan"); $420 covers distillation and a first RL stage, actors stay on ROG and Mac.

**Dec 15 03:20Z decisions:** reranker round 1 worse on held-out (+2.18 HP, 714 pairs) from noisy single-rollout labels; SpireNet 0.114.0 unobtainable. See PLANNING_LOG entry 24 and build_migration.md update. D1 now reads: reproduce on 0.115.0 weights or a verified host port; otherwise fallback (own BC then PPO).

**Model survey (Dec 15, Henry; docs/RESEARCH_MODELS.md):** AlphaDefect-Public is MIT with weights, seeds and records (Ironclad A10 67.9%/73.1% greedy/search on 0.113.1); StS-Apotheosis (StS1, A20 Heart 93.6/97.1) shows regret-augmented loss and a combat-exit term. SpireNet parked. v10 round 2 adds a regret term to the reranker loss; combat-exit term queued as an ablation.

**Overnight asks (Dec 15 04:48Z):** v10 full evaluation protocol `docs/specs/v10_full_eval.md`, v11 evaluation design `docs/specs/v11_eval.md`; morning report due 12:00Z in `docs/reports/`.

**v11 design notes (Dec 15):** `docs/specs/v11_design_notes.md` (AlphaDefect architecture, PPO settings, practice-from-saves weighting, BC-to-PPO transition with value warm-up and kickstarting KL, v12 search notes).

**Dec 15 06:50Z (PLANNING_LOG entry 25):** reranker stopped (round 2 -0.22 HP, bar -0.3); planner stays combat player; v11 starts macro-first (Codex BC) with a selective rollout-search experiment at play; combat net distillation shelved pending the full evaluation. Mac pool cleared to join evaluations.

**Rollout search spec (Dec 15):** `docs/specs/rollout_search.md` (trigger on planner gap, successive halving, 2 SE override, grade -0.5 HP on 700+ hard fights). Gate 4a arm 1 (T5, floor 40) came in at -0.125 vs avoid_elites (t -3.2): elite readiness thresholds so far do not beat avoiding elites; the human elites-at-all-HP finding is deck-driven, so a deck-aware readiness (matchup score) is the next arm if all arms miss.


## Plateau analysis and v11 roadmap, Dec 15 09:30Z (for the morning report)
### What the night showed
Three hypotheses, all of the form "learn or adjust a decision the planner already makes", all failed: learned combat net (parity failed twice), residual reranker (-0.22 HP vs bar -0.3, labels reliable at retest 0.77 but only 22% of decisions have a significant better action), elite readiness gate 4a (8 arms, none beat avoid_elites; fewer elites is monotonically better). Pattern: around the planner's own choices the signal is thin; the champion (v7 + elite avoid, 2.118/2.24 on ROG seed sets, Mac 1.970 unpaired, gap about 1.5 SE and not yet explained) is at a local optimum for that information. Time cost: about 9 h of ROG time on the reranker alone for no gain.
Where runs die (Mac 512 seeds, 492 valid): Act 1 boss death 22.4% per visit, Act 2 hallway 18%, Act 2 elite 46.9%, **Act 2 boss 93.6%**; 0 wins; 0.6% pass the Act 2 boss. Humans: elite death 0.4-1%, hallway 0.14-2.6%. A second leak: 20 games (3.9%) stop at a deterministic combat stall (17 at Decimillipede), so Act 2 elite numbers are biased and some games never reach the boss. The ceiling is **deck strength plus the hard fights**, not the planner's tie-breaks.
### Ideas to raise the ceiling (ranked by expected gain per day; each with its test)
1. **Fix the stall** (Decimillipede, Ceremonial Beast, Rocket): ROG finds the repeated unplayable action. Test: rerun the 20 seeds; error rate under 1%. Removes bias in every later row; maybe real score.
2. **Human-deck transplant test** (decisive diagnostic, cheap): rebuild the deck, relics and HP of top players at the Act 2 boss from Codex runs, load into our fight engine, play with the planner. If the planner beats the boss with human decks, the gap is deck building and macro (go all-in on the macro student); if it loses, the gap is play at bosses (go to rollout search and a boss-specific fight gym). One day; splits the roadmap.
3. **Macro student into the whole game, one decision type at a time**: card rewards first (v6 ablation showed card-only +0.139, rest sites hurt), with a trust margin (override only above confidence), 512 seeds each, then skips, shops, relics. Codex agreement (card reward 55%, rest 85%) is the sanity metric, whole-game score the gate.
4. **Skip and deck-size discipline**: humans skip 14.7/36.4/48.7% per act, upgrade about 3 per act; per-seed search headroom (+0.34) came from skipping. Sweep a skip threshold that rises with deck size and a smith-first rule at rests above 40% HP (Codex answer). Cheap, whole-game A/B.
5. **Elite value by branching, not thresholds**: from the map node before an elite, branch two continuations (fight vs avoid) with the champion playing on, label = final score; 512 branches. Measures the true value of an elite fight in context (relic, gold, card) and the deck-vs-elite matchup that 4a could not isolate. Rerun 4a only after search is enabled at elites.
6. **Rollout search at hard fights** (rollout_search.md): 22% of decisions, gain 0.5 HP per hard fight if the oracle is right; expensive but aimed where deaths concentrate (Act 2 elite and boss).
7. **Per-seed replay search (Henry's idea)**: play one seed many times with different macro choices and train on the winning decks (seed ladder): only worth it once 2 and 3 say the deck is the bottleneck; labels then come from branches (item 5), not from whole replays (they are not bit-repeatable).
8. **Student BC to PPO** (v11 core) waits on ideas 2 and 3: a combat student is shelved; the first student is macro.
### Roadmap (decision points)
- Now to 12:00Z: 4b graded; stall fixed; paired reconcile run; v10 full evaluation (part 0-8).
- Day 1: ideas 1, 2, 3 (card rewards). D-A: transplant test result picks the branch: macro-first (3, 4, 5, student BC/PPO) or boss-play-first (6, boss gym).
- Day 2-3: 4, 5, whole-game macro student per type; 0.115.0 migration at a clean boundary (after the first macro A/B).
- Day 4+: if macro gives at least +0.15 score over 2.12 on 512 seeds, start PPO with failure-driven restarts on the macro/deck decisions; else boss-play branch with search and a fight gym on Act 2 bosses (target: Act 2 boss death from 93.6% to 75%).
- Targets: Act 2 hallway death 18% to 8%, Act 2 elite 46.9% to 25%, Act 2 boss clear 0.6% to 10% within this phase; first Act 3 boss win as the next milestone.
- Stop rule: any idea that misses its grade after two tries is closed (as the reranker was); at most 9 h per idea.

**Transplant test grading rule (Dec 15 10:30Z):** `docs/specs/transplant_test.md` (arms HUM / OUR / STARTER, bootstrap over specs, thresholds: deck-limited if W_HUM >= 60% and gap to OUR >= 30 pts, play-limited if W_HUM <= 30%, mixed in between, harness-suspect rules). Gate 4b (route scorer, 3 arms, 512 seeds) was within noise and is not adopted.

**Roadmap branch D-A decided (Dec 15 11:30Z, PLANNING_LOG entry 28):** transplant = mixed (HUM 50.9% with upgrades, OUR 2.3%, deck gap 48.6 vs play gap 47); both tracks, cheapest first; new standing metric: planner win rate vs Act 2 boss with the decks a macro policy produces; hypothesis that avoid_elites starves relics (humans 19.7 relics, 30.9 cards, 5.5 upgrades, HP 73% at boss entry vs ours 28 cards, HP 66%).

**Elite policy v2 (Dec 15 11:35Z; docs/specs/elite_policy.md, entry 30):** Codex top players take 7.2 relics from elites (40% of their relics); ours avoid elites and hold 6.1 relics. Arms E0-E3 graded by Act 2 boss clear rate and the transplant OUR arm, score as a guard.

## When the planner is the ceiling (Dec 15 19:10Z; roadmap addition)
Evidence from today: macro imitation failed 6 ways (BC, lambda prior, DAgger, gold, relic order, smithing); boss search at 75-90% death moves progress not wins; elite search gives -1 to -5 death pts; Act 2 clear sits at 2.5-3%. The planner (one-turn search over a value net) is the fight ceiling.
What the outside work says (AlphaDefect abstract, arXiv 2611.31076; more detail needs the PDF, not fetched): greedy play (no search) wins 62-77% of A10 runs after 1.3-6.7 billion PPO decisions per character; test-time search adds only about +3 to +6 points; removing engine-computed consequences of public information costs 8.3 points; removing learned card/relic/enemy identities gives zero wins. So their fight strength comes from a learned policy/value at scale, with search as a small add-on, not the other way round.
Consequence for us: search on top of the planner has a bounded return (seen: 3-5 death pts at elites). The route past the planner is a learned combat policy+value trained by PPO (or expert iteration from search targets) at 1B+ decisions. The ROG makes about 110M decisions/day, so 1.3B is about 12 days of ROG alone; OSC would help only for the GPU learner, not for actors (game files stay off OSC). The v10 learned combat net failed parity twice, so the route must be: engine-computed consequences as inputs (damage after block, draw-pile odds, enemy intent outcomes), per-decision-type heads, privileged-info value head, then BC from the planner's own choices only as a warm start, PPO with restarts at boss and elite states.
Trigger to start (decision gate): elite/boss search and log rules all done and Act 2 clear still < 4%, or the two-turn lookahead fails its bench bar. Until then, finish the cheap levers. Cost estimate for the learned combat route: 3 days build, 12+ days of training before it can beat the planner (guess; the transplant and boss bench are the grading tools). Do not start without Henry's go, since it displaces the current ROG queue.

**PAUSED (Henry, Dec 15 19:35Z):** all training stopped. Resume from docs/PLANNING_RESUME.md (planning) and docs/RESUME.md (machines). Learned-combat go/no-go: docs/specs/learned_combat.md.
