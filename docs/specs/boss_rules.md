# Act 2 boss rules the planner must model (Dec 15; sources: monster_book.json, community guides read Dec 15; verify against the dll)
Finding: `simulator/` has no Sandpit or Frantic Escape logic (grep finds Sandpit only in audit.py). The Insatiable is where even human decks win only 22.6% (our decks 0.5%). The planner optimises HP lost over a few turns and has no concept of a death clock.
## The Insatiable (321 HP; Act 2 boss)
- Starts the fight by applying **4 Sand Pit**; it drops by 1 each turn; **at 0 the player dies instantly** (the audit treats it as a real death). Frantic Escape cards (6 added to the deck by Liquify Ground) raise Sand Pit by 1 when played, at an energy cost (read the cost from the dll).
- Moves (book): Liquify Ground (buff, 6 status cards), Thrash 8x2, Lunging Bite 28, Salivate (+2 Strength, permanent), Thrash 8x2, Thrash 8x2, ... Strength grows every cycle, so stalling loses to damage and to the clock.
- Consequence: this is a **race**: deal 321 damage within (4 + Frantic Escapes played) turns while surviving. A planner that minimises HP lost per turn will block and wait, and die to the timer.
- Needed (spec for the Windows host): (1) features in the state: sandpit counter, Frantic Escapes in hand/draw/discard, boss HP, required damage per remaining turn; (2) planner objective at this boss: terminal loss when the counter would hit 0, value of a Frantic Escape = one extra turn of damage minus its energy cost; choose between damage and extension by a lookahead over the remaining counter; (3) a deck-building implication: burst and energy decks; scaling decks lose.
- Test: log of planner fights at The Insatiable on the HUM specs: counter at death, Frantic Escapes played, turns used, damage dealt per turn. If most deaths are timer deaths, the fix is the clock model, not a search.
## Kaiser Crab (Crusher left, Rocket right)
- Split boss; you face the claw you attacked last; **attacks from behind deal +50%**. Rocket has an off turn (sleeps) when Crusher gains Block. **Kill Rocket first** (less HP). When one claw dies the other gains **99 Block and 5 Strength for one turn**: turtle that turn, do not spend damage into the block.
- Planner questions: target choice (Rocket first), facing (the 50% from behind rule), the one-turn block window after the first kill; check the logs for wasted attacks into 99 Block.
## Knowledge Demon (379 HP; book moves)
Curse of Knowledge (debuff, 3 cycles), Slap 17, Overwhelming 8x3, Ponder 11 + heal + Strength 2: a scaling boss with a heal; kill-speed matters. Human decks win 71.7% with the current planner, so no special fix first.
## Where this goes
Add rows to the monster book (`boss_rules` field), make the game-book harness verify Sand Pit start value and Frantic Escape cost from the dll, and add the three bosses' special rules to PRINCIPLES.md (clocks and one-turn windows).
## Potions (humans 1.78 at the boss, planner 0 in the transplant)
Human potion use is part of boss strength: the transplant OUR arm now includes potions; add potion decisions to the boss fight logs (drink before the first lethal turn, burst potions on the Insatiable race).
