# Planning log

Running log of the planning thread: research, thoughts, plans and reflections, newest first.
The current plan is `docs/PLAN.md`. Each entry ends with the checks that will show whether
the decision was right, so later entries can grade earlier ones.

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
