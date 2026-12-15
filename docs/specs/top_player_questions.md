# Top-player questions and first answers (backlog item 3)

Data: `docs/data/codex_top_ironclad_a10.json` (Windows host's `codex_top.py`): the 6 best A10 Ironclad players
(saenn, Buswangc, An, tall_strong_guy2014, D_1, SphyXius), **658 runs, 83.6% wins**, by act. Compared with the
all-player A0 cohort (1,307 runs, 23.8% wins) and our agent. Caveat: top players are A10, we are A0; A10
adds enemy strength and fewer rests, so effects below are lower bounds on what A0 allows.

## First answers (planning read, 2026-12-14)
| Question | All players A0 (act 1/2/3) | Top A10 (act 1/2/3) | Ours | What it suggests |
|---|---|---|---|---|
| Elites taken per act | 1.30 / 1.15 / 1.06 | **2.61 / 2.45 / 1.98** | avoid rule: near 0 in Act 1 | Top players take about **twice** the elites and almost never die in them (elite death 0.64 / 1.05 / 0.43%). Elites are for relics and card power; our avoid rule is a crutch for a weak deck and fight play, not the end state (PRINCIPLES P3) |
| Elite death per visit | 5.3 / 8.6 / 7.0% | 0.64 / 1.05 / 0.43% | Act 2: 50.6% | The gap is fight skill and deck, not map choice |
| Hallway death per visit | 0.86 / 2.78 / 1.6% | 0.06 / 0.26 / 0.04% | Act 2: 18% | 100x lower than ours in Act 2 |
| Boss death per visit | 16.7 / 25.2 / 33.8% | 3.9 / 2.7 / 2.2% | Act 1 27%, Act 2 ~99% | Top players enter bosses with margin |
| Skip rate of card rewards | 15.7 / 28.3 / 39.5% | 14.7 / 36.4 / **48.7%** | (to measure per act) | Skip more as the deck fills; Act 3 about half of rewards are skipped |
| Deck size at act end | 19.0 / 25.8 / 32.1 | 19.7 / 26.0 / 31.6 | about the same | Deck size is not the difference; card quality and use are |
| Removals per act | 0.5 / 1.56 / 0.9 | 0.46 / 1.52 / 1.06 | low | Same as average humans, so removal is not what separates top from average |
| Upgrades per act | n/a | 3.2 / 3.1 / 3.2 | (measure) | About 3 upgrades per act; they smith about as often as they heal |
| Rest: heal when HP below 50% | 76 / 83 / 85% | **48 / 57 / 79%** | (measure) | Top players **upgrade at low HP** in Acts 1-2, they have the HP margin from good fights; at 50-80% they almost never heal (3.5 / 9 / 36%) |
| Shops per act, gold per shop | n/a, 149 / 262 / 255 | 0.73 / 1.0 / 1.28 shops, 170 / 270 / 281 gold | hoard ~255 at Act 2 | They visit about one shop per act and spend what they have; removal per shop 0.24 / 0.47 / 0.45 |

Reading: the clearest separators between top and average are **(1) twice the elites with near-zero elite deaths,
(2) far fewer deaths in every room type, (3) upgrading instead of healing early, (4) skipping about half of Act 3
rewards**. Deck size and removals are the same as for average players. So the chain is: fight skill and
deck quality (cause) -> HP margin -> more elites, more upgrades, fewer heals (effect). Copying the effects
without the cause (e.g. forcing the agent to take elites or smith at low HP) would fail, which matches our own
finding that Strike-first removal lost. Use the numbers as **check targets** (PRINCIPLES section E), not as
rules.

## Questions still open (need the replays or the per-run records)
Order = expected size of effect x ease.
1. **Which cards, by act and deck state?** pick rate vs skip rate per card for top players; the 20 most picked
   and most skipped, compared with our value net's choices (agreement rate, by act). Effect: large if disagreement
   is concentrated in a few cards.
2. **Elite choice conditions:** when do they take an elite (HP, deck, relics, gold, floor, what the path offers)?
   Fit a small tree on the macro-summary `/api/runs/shared/{hash}` data (HP at the fork, deck profile); this is the
   elite-readiness label for P3. Effect: large (the avoid rule cost relics).
3. **Rest rule:** upgrade vs heal as a function of HP, floor distance to boss or elite, and potions; same tree method.
4. **Potions:** potions used per fight type, potions unused at death (replay level), when thrown at elites.
5. **Relic and event choices:** which boss relic, which event options (including the two replay-unsafe events), how often
   they skip events.
6. **Shop order:** removal vs card vs relic vs potion at a given gold; what they buy at <100 gold.
7. **Path shape:** share of "?" rooms, shops, rests, elites by position; first elite floor.
8. **Turn-level play** (replay level only): energy unspent per turn, cards held, block overkill, kill order;
   used for C1-C9 checks in PRINCIPLES.md.
9. **Variation among the top:** compare saenn (90%) with the weaker members of the cohort (Buswangc 71%): which of
   questions 1-7 separate them? That gives the ordering of importance.

## Method
- Macro questions 2, 3, 5, 6, 7 use `/api/runs/shared/{hash}` (the macro summary exists for most runs); questions 1,
  4, 8 need replays (`replay_level full`, partial for Ironclad).
- For each answer report: effect size, n, a 95% interval, and whether our agent differs (measured in the same format
  on our logs, so each comparison is like for like).
- Every answer becomes either a feature/label (e.g. elite readiness), a check (PRINCIPLES.md), or a rejected
  idea with the number that rejected it. No answer becomes a hard-coded rule without a 512-seed gate.


## Answers added 2026-12-14 night (Mac laptop thread, PR 42: `docs/data/codex_top_macro.json`, 658 runs)
- **Q3 rest rule, answered:** heal / smith by HP before the rest. Act 1: <40% HP heal 63.5%, 40-60% 14.9%, 60-80% 1.4%, 80%+ 1.6%. Act 2: 68 / 27 / 5 / 3%. Act 3: 83 / 61 / 31 / 7%.
  Rule of thumb: smith when HP is above 40% (Acts 1-2) or above 60% (Act 3), heal below 40% about two thirds of the time. This is **a target distribution for the rest head's check**, not a hard rule; the gate is 512 seeds.
  (The earlier table's "48% heal below half HP in Act 1" is the same data in a coarser bucket.)
- **Q2 elite choice, partly answered:** top players fight elites at every HP level (elite share of elite+hallway fights 52 / 51 / 23 / 36% in Act 1 by HP before the fight, no drop at low HP). So elite readiness is **not an HP rule**; it is driven by deck strength and relics. Caveat: the export has the path taken, not the options, so this is a share, not a choice probability. Consequence for plateau step 4: sweep readiness on matchup-predicted death chance, and make the HP floor weak or absent (test floor 0, 40, 60%).
- Still open: block density, cycle time (need card tables: the game book), Q1, Q4-9.
