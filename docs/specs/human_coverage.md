# Coverage audit: what a human weighs vs what our models see and learn

The maintainer (Dec 14): "is that all the things that a human player considers?" Answer: **no**. This maps each consideration (PRINCIPLES.md rules plus gaps found
in the guides) to the input and the training signal our models have, with status **Have** (in the current agent), **v10** (already in the v10 plan), **Add v10**
(new, cheap, scheduled now), **v11**, **Later**. Legality rule for inputs: only what a human can see or has learned (displayed intent, public move patterns,
piles' contents). Never the hidden next move of a random-move enemy, never draw order.

## Combat
| Consideration | Input today | Training signal | Status / schedule |
|---|---|---|---|
| Hand, energy, block, enemy HP, displayed intent damage | state | planner search | Have |
| Draw pile, discard, exhaust contents; next-hand odds; reshuffle timing | counts + p_in_next_hand | BC + paired labels | v10 (net v2) |
| **Multi-turn setup and timing** (play a power now, hold a card for a combo, scale before a burst, keep energy for next turn) | none beyond this turn; next_turn_potential gives one-turn lookahead | planner is one turn deep | **Add v10:** `next_turn_potential` (already planned) plus a 2-turn lookahead with chance nodes (idea 7, specs/v12_search.md layer 1). **v11:** learned value head over the fight (predicts remaining HP cost, turns to kill) trained on paired fight labels |
| **Full monster move cycles and phases** (a human knows each monster's pattern, phase changes at HP thresholds, summons, when a big hit is due) | displayed intent only; no move history; enemy id embedding absent in the planner | none | **Add v10:** (a) inputs: enemy id embedding, the last 4 moves *seen* this fight, turn number, HP percent, phase flags if the assemblies expose them; (b) for **deterministic cycles** (move order fixed by the assemblies), a table gives "turns until the next big hit" = information a human learns from the wiki, so it is allowed; for **random-move** enemies only the probability of each move, never the roll. Needs the move tables extraction (same job as audit check 11) |
| Block vs damage race, when to take damage (C4), overkill (C5) | features exist partly | planner weights | v10 labels from paired rounds; checks in PRINCIPLES |
| **Safe vs greedy lines by HP** (when low, take the line that cannot lose; when high, take variance for faster kills) | risk weights `risk`, `risk_low_hp` in the planner (five style variants) | hand tuned | **Add v10:** HP fraction and the fight's remaining cost as net inputs; style selector (specs/style_selector.md) chooses risk by encounter; **v11:** risk-sensitive objective: value = mean outcome minus a penalty tied to the death chance at the current HP |
| **Potion timing** (use before the lethal turn, keep for elites/bosses, use when overflowing) | potion list; params `potion_full`, `potion_low_hp` off | none | **Add v10:** potions as net inputs and actions with paired labels (use now vs later in same-shuffle rollouts); gate idea 8 |
| **Relic effects on card value** (e.g. energy relics change what is playable, block-keeping relics change block value) | relics as ids in the value net; the planner has some hand rules | value net learns weakly | v11: relic tokens in the entity transformer attend to cards; interim: engine-exact numbers (idea 6) already include relic modifiers in damage/block |
| Targeting order and kill order (kill the summoner, the buffer first, minions) | `minion_aware` rule | planner | Have (partial); v10 labels cover it |
| Exhaust and discard synergies, card cycling | counts | none | v10 (counts); v11 learned |

## Deck building
| Consideration | Input | Training | Status |
|---|---|---|---|
| Frontload, block density, scaling, cycle time (D1-D4) | deck profile (planned) | matchup head | v9/v10 features |
| **Deck win condition and what it needs for Act 3 and bosses** (e.g. "this deck wins by Strength scaling; it needs 2 more Strength sources and a block source for the Act 3 boss") | none explicit: the matchup head predicts death chance per encounter | seed search + matchup | **Add v10:** deck-need features (damage per turn over a 3-turn window, sustained block, scaling sources, AoE count, draw count) and a per-boss matchup target for each Act 3 boss, so the pick head can ask "does this card close the gap for the next boss"; **v11:** transformer over the deck tokens learns archetypes. Archetype labels from top-player final decks (question 1, 7 in top_player_questions.md) |
| What the *next* acts need (look ahead at the boss of this act, act 3 roster) | boss id is known at act start | matchup per boss | Add v10 as a feature: `boss_id` of the current act and its matchup score for the current deck |
| Card synergy pairs (combos) | none explicit | value net | v11 (attention over deck) |
| Upgrade choice (which card to smith) | rest head planned | Rewind labels | v9 |
| Remove vs skip vs pick, gold spending, shop order | shop head planned | seed-search labels | v9 (idea 2, 3) |

## Map, rest, events
| Consideration | Input | Training | Status |
|---|---|---|---|
| HP as a resource, boss-backward planning, worst-case margin (P1, P2, P7) | partial: HP budget | Rewind causal labels | v9 |
| Elite readiness (P3) | matchup head | one-day gate | v10 (plateau step 4) |
| **Event choices by deck** (e.g. take a curse for a relic only if the deck can absorb it, remove a card when the deck is thin, gamble when HP is high) | event id + option text; currently simple rules | none | **Add v10:** event option value head trained on same-seed branches (checkpoint at the event, play each option, finish with the champion), the same recipe as the macro heads; note two events are on the replay-unsafe list, use pre-event checkpoints. v11: fold into the macro heads |
| Rest vs smith, shop detours | rest head | outcomes | v9 |

## Meta
| Consideration | Status |
|---|---|
| Judge decisions not outcomes | Have (paired labels) |
| Recount lethal every turn | Have (planner) |
| Information/memory across a fight (what was already played, which enemy move came last) | Add v10 (move history input), Later: recurrent state |
| Run-level planning across acts (save potions for Act 3, keep gold for a shop) | v11 (macro value head over the whole run) |
| Learning from mistakes in one's own runs (review) | Rewind Doctor is this; Have in v9 |

## Schedule summary
- **v10 (cheap, now):** move history + enemy id embedding + deterministic-cycle table, deck-need features and per-boss matchup, boss id feature, potion inputs and actions, event option head, HP-fraction inputs, style selector. These are inputs and heads on the same recipe (BC then paired labels), so they cost days, not weeks. One change at a time at the gate: each is its own ablation on the bench or the 512-seed gate.
- **v11:** relic and deck attention (transformer), learned 2-turn+ value head, risk-sensitive objective, run-level macro value, combo awareness.
- **Later:** recurrent memory, explicit archetype planning, opponent modelling beyond intent.
- **Not allowed ever (not human information):** the hidden next move of random-move enemies, the draw order, the RNG state.
See also `docs/specs/monster_book.md` (monster knowledge and exact probabilities, the maintainer's follow-up). Extraction jobs that unblock the cheap items: enemy move tables from the assemblies (also audit check 11), which events/options exist (`events` list), potion effects.
