# v12 design: search at elites and bosses (backlog item 6)

Written by planning 2026-12-14. Goal: Act 3 boss 50%+ at A0 (roadmap row v12). Search is a **teacher and a boost**, not the
base policy; the v11 net must stand alone, because the advisor app cannot clone the game engine (see "App" below).

## What is hidden and what we may use
- Hidden: draw-pile **order**, the enemy's random move choices, random card effects. Known: pile composition (PRINCIPLES C1),
  displayed intent, relics, potions.
- **Never use** the enemy's next-move ID before it is displayed (HalfVulpes sees it; a human does not).
- So the search is over **determinizations**: sample a shuffle of the known draw-pile composition and a fresh enemy RNG seed, play on.

## Two layers (cheapest first; each is its own gated step)
### Layer 1: chance-node lookahead inside the planner (no engine cloning)
This is idea 7 (two-turn lookahead) done with the engine-exact numbers (idea 6): for the best few plays this turn, average the
leaf value over K = 16 sampled next hands drawn from the real draw-pile composition (hypergeometric, with reshuffle when the pile
is short) and the displayed enemy intents. Leaf = v10/v11 value head (or the planner's `fight_outcome` until then). Cost: milliseconds,
runs at every decision, no runner needed. Gate: fight bench at elites and bosses, paired shuffles; target -1.5 HP lost per fight, elite death -3 points.

### Layer 2: engine rollouts at the hard fights (needs cloning)
At a decision in an elite, boss or any fight whose predicted death chance is above 5%:
1. Take the top 3 candidate actions from the net (never more).
2. For each, run N = 32 rollouts in the engine from the saved state: first action fixed, shuffle seed and enemy RNG sampled **independently
   of the real game's seeds** (the bench must use different seeds from the search, or the search sees the future; test this with a
   control that gives the search the true seeds and check that it looks much better than the real result), rest of the fight played by the
   order-blind net (not the planner and not a policy that sees order).
3. Choose the action with the best mean outcome (HP lost, death = -40, as in `fight_search.py`). Use one shared action choice across
   determinizations, not the best action per determinization (that is "strategy fusion", which makes search over-optimistic).
4. Time cap per decision (about 4 s on the full machine); fall back to the net's choice when out of time.
Cost estimate: one engine decision is about 16 ms of one core (48 workers, 4.3 games/s, about 700 decisions per game); a rollout of 75
decisions is about 1.2 s; 20 cores give about 17 rollouts/s, so 96 rollouts per decision is about 6 s and a 60-decision boss fight about
6 minutes of the whole machine. Affordable for evaluation at bosses and for **teacher labels** (about 600 labelled decisions per hour), not for
every game. Cloning needs the warm in-process fight reset (optimization thread; reload 0.9-5 s is 100x too slow).

## Use as a teacher (the main value)
Search outputs (action values per decision at hard fights) become training targets for the v11 net (advantage-weighted policy and value
head), like AlphaZero without tree reuse. This keeps Cadence rule 10: the net absorbs what the search found, and the search can be
dropped at play time with a measurable loss. Store every search result in the archive (state, candidates, values, N, seeds) so
relabelling is possible.

## Gates and stop rules
1. Layer 1 passes the bench as above, then a 512-seed gate (score and Act 2/3 boss counts, quiet machine).
2. Layer 2: bench on bosses and elites, search vs the same net without search, paired shuffles, search seeds independent; target -3 HP lost and
   elite/boss death -20% relative. If under -1 HP at 4x the cost, drop Layer 2 as a play-time tool and keep it only as a teacher.
3. Teacher distillation: the distilled net must recover at least half of the search gain on held-out boss fights.
4. Leak test (above) is mandatory before any number is reported.

## App
The advisor reads the screen and cannot clone the engine, so play-time search will be Layer 1 (own model) at most. The v11/v12 net alone
is the app's policy; Layer 2 matters because it makes the net stronger.

## Order and prerequisites
v10 net with parity -> Layer 1 (1-2 days) -> warm pool clone (optimization) -> Layer 2 at bosses (2 days) -> teacher distillation (v11/v12).
