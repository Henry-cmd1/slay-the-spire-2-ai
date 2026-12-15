# Human decision principles and how the model must follow them

Written 2026-12-14 by the planning thread, from the maintainer's request: the model should play like a
human, knowing every rule a human considers, **before** it studies pro replays (the way a human
improves: learn the rules of thumb first, then watch experts).

Sources (read and merged, with my own critique): the Steam guide on consistency and
decision-making (Vile), the spireforge expert guide, Untapped's micro-combat and core-deckbuilding
pages, the glyphshuffle pathing article, plus our own measurements (docs/data/codex_profile_*.json
and PLANNING_LOG). Claims that our data contradicts are marked **checked**.

Each principle has: the rule, the model **feature** it needs, the **check** (a test that shows
the agent follows it), and the stage that builds it. "Check" means a behaviour measurement on
logged games or the fight bench, not a score gate; score gates only decide whether a rule stays.

## A. Combat (rule-level awareness inside a fight)

| # | Principle | Feature / label | Check | Stage |
|---|---|---|---|---|
| C1 | **Know what you can draw.** Cards in the draw pile are known (set, not order). Probability that card X is in next turn's hand = cards-of-X in draw pile / draw pile size scaled by hand size; when the pile is smaller than the draw, the discard pile reshuffles in. | `draw_pile_counts[card]`, `discard_counts[card]`, `exhaust_counts[card]`, `p_in_next_hand[card]`, `p_reshuffle_next_turn`, `turns_until_reshuffle`, `cards_seen_fraction` | Feature test: on 1,000 logged states, computed p matches a Monte-Carlo shuffle within 1%. Behaviour: the agent holds a flexible play (keeps energy or a block card) more often when the key card's p is high | v10 net input; v9 planner can use p in its leaf value |
| C2 | **Do not commit before draws are known.** Draw first, then spend energy; play draw cards early. | label: `drew_after_commit` regret in paired replay (play the draw card first) | Fraction of turns where a draw card was played after an irreversible spend; target near 0 | v10 BC check |
| C3 | **Plan the whole turn, recount lethal every turn.** | planner already searches orderings; add `lethal_this_turn`, `enemy_damage_next_turn` (from displayed intent only; never the move ID) | Missed-lethal rate on bench = 0 | v9 (planner) |
| C4 | **Block only with a closing plan; trade damage if blocking just bleeds you.** Compare turns-to-kill vs turns-to-die. | `turns_to_kill_est`, `turns_to_die_est`, `net_hp_per_turn` | Bench: HP lost per fight in fights where block was spent but the fight lasted long | v10 label |
| C5 | **Avoid overkill and break points.** Spread damage to avoid wasted overkill; hit thresholds (kill before an enemy acts). | `overkill`, `kills_enabled_this_turn` | Rate of overkill > 5 damage per turn | v10 |
| C6 | **Do not rely on one draw to finish the fight.** Prefer lines that win with probability ≥ x over lines needing a specific draw. | `p_win_line` (from C1 probabilities) | Compare lines chosen with risky vs safe alternatives on the bench | v10 |
| C7 | **Race ramping enemies; match your win condition to the fight length.** | `enemy_scaling_per_turn`, `my_scaling_per_turn` | Boss fights: deaths from enemy scaling vs from burst; list in report | v10 |
| C8 | **Use potions proactively** when overflow is likely or before a fight that threatens death, not at 5 HP. | `potion_slots_full`, `fight_risk` | Potions unused at death, per death (target 0 for attack/block potions) | v9 |
| C9 | **Accept chip damage before a boss; HP is spent on purpose.** | `hp_floor_target` for the fight | Mean HP at boss entry vs deaths | v9 HP budget |

Combat-net input spec (v10, **required in v10 net v2, the maintainer Dec 14**; plus `next_turn_potential`, the mean planner value over 8 sampled next hands): state tokens for hand cards, one
token per distinct card type in the draw, discard and exhaust piles (with counts), enemy tokens
with displayed intent, relics, powers, potions, and scalar features `draw_pile_size`,
`discard_size`, `turn`, `energy`, `p_reshuffle_next_turn`, plus per-card `p_in_next_hand`. Draw
order is **not** an input (the game hides it); only composition is, which is what a human knows.

## B. Deck building

| # | Principle | Feature / label | Check | Stage |
|---|---|---|---|---|
| D1 | **Consistency over raw power.** Ask what the deck does well, lacks, and what is coming. | `deck_profile`: frontload damage, block density, scaling, draw/energy count, AoE count | Profile at Act ends vs top-player profile (docs/data) | v9 matchup head |
| D2 | **Frontload first (Act 1), scale for bosses (Act 2/3).** | `frontload_score`, `scaling_score` by act | Deaths in Act 2 hallway vs `frontload_score` | v9 |
| D3 | **Block density about one third; keep a mix.** | `block_cards / deck_size` | Distribution at Act 2 entry | v9 |
| D4 | **Cycle time matters:** (deck size − draw effects) / cards drawn per turn (5). Small decks find key cards faster. | `cycle_turns`, `p_key_card_in_first_3_turns` | Correlation of cycle time with fight HP loss | v9 |
| D5 | **Skipping is a real choice; experts skip more.** Humans skip 16/28/40% by act. | `skip_value` head; compare skip rate | Our skip rate vs 16/28/40 | v9 (macro heads) |
| D6 | **Removal lowers cycle time**, but Strike-first removal lost in our test (2.07→2.00, starved purchases): **checked, do not hard-code**. Learn from the matchup head and shop head. | `removal_value` | Removals per act vs humans (0.5/1.56/0.9) | macro heads |
| D7 | **Upgrade density 33–50% of the deck by Act 2.** | `upgraded_fraction` | Distribution | v9 |
| D8 | **Pivot by mid Act 1** (commit to a plan once enough pieces exist); keep paths flexible before. | `synergy_score` | Qualitative: log pivots | v11 |
| D9 | **Spend gold.** Humans spend about 260 per shop visit; we hold about 255 at Act 2 entry (**checked**, a gap). | `gold`, `shop_visits_left` | Unspent gold at Act 2 entry (target < 100) | macro heads |

## C. Pathing and HP (macro)

| # | Principle | Feature / label | Check | Stage |
|---|---|---|---|---|
| P1 | **HP is a resource with a floor.** Decide how much each stretch of the map may cost. | `hp_budget_remaining` | Deaths that begin a fatal fight at ≤ 15 HP (18 of 47 now) | v9 step 3 |
| P2 | **Plan from the boss backward**: be at full HP and rested before each boss; a rest after each elite. | `rests_before_boss`, `hp_at_boss_entry` | Boss entry HP distribution | v9 |
| P3 | **Take elites only if you can name the answers** (frontload or block enough); the maintainer's current rule is avoid. | `elite_readiness` score from matchup head | Elite death rate (50.6% in Act 2) | rule now, learned later |
| P4 | **Rest heals about 30% max HP: rest when low (≈ 40–50% HP), upgrade when high (≈ 85%).** Humans heal at 76/38/6% when below 50/50–80/above 80% HP. | `rest_value` head | Rest action vs HP bucket against human table | macro heads |
| P5 | **Shop when gold ≥ removal price (75 +25 per use) and deck is clogged.** | `shop_value` | Shops visited per act | macro heads |
| P6 | **"?" rooms are uncertain, not recovery.** Do not count them as heals. | `unknown_room_outcomes` from our own logs | Measured outcomes per act (we can compute exactly) | v9 |
| P7 | **Worst-case HP margin per branch**: pick the path whose worst branch still leaves a margin. | `worst_case_hp_margin` along each path option | Compare chosen vs best path margin | v9 step 3 |
| P8 | **Replan at every fork**; five checks at a fork: HP, deck needs, gold, elite readiness, next rest. | all above at each decision | Logged | v9 |

## D. Meta-principles

| # | Principle | How we follow it |
|---|---|---|
| M1 | **Judge decisions, not outcomes; use expected value, plan for variance.** | Every gate is paired over 512 seeds; the Rewind Doctor labels decisions by branch replay, not by the run's result alone |
| M2 | **Fix the earliest decision that caused the loss** | Rewind Doctor (v9 step 2) |
| M3 | **Track resources** (HP, gold, potions, draw pile, energy) as explicit features | Features above |

## E. Sequencing (the maintainer, Dec 14)

Humans learn the rules of thumb first, then study experts. So the order is:

1. **Principles-awareness stage** (v9 and v10): the principles above become features, heads and
   labels, and each has a behaviour check (the "Check" column). A principle counts as
   *followed* when its check passes on 512 seeds of live games. The checks run in one report,
   `principles_report.py`, printed after every gate. This is also the debugging tool: a failed
   check names the rule the agent does not know.
2. **Pro-replay imitation** (v11 warm start, PRO_DATA.md): only after most checks pass. The
   pro data then teaches what the principles leave open (weights between rules, rare situations),
   and a pro-vs-agent comparison is made *per principle*, so differences are explained.
3. Pro replays used **before** that point are for measurement only (profiles, benchmarks), not
   for training.

## F. Critique of the sources

- Most guides state rules for the original game or for a human with unlimited thought; some numbers
  (rest heal 30%, removal price 75 +25) are StS2 specific and should be read from the engine, not
  hard-coded.
- "Always remove Strikes first" is popular advice that our own test rejected (starving purchases).
  Rules enter as **features and checks**, and only stay as a policy if they win a 512-seed gate.
- Guides disagree on elites (relic power vs risk). The measured answer is ours: avoiding them
  gave +0.22 on 512 seeds in Act 1/2 at the current deck strength; this should flip as the combat
  model improves (elite readiness, P3).
