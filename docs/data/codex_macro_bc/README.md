# Codex macro BC shards (top-player Ironclad A10 cohort; 658 runs, game builds 0.109-0.115 mixed)
Files: `card_reward|rest|shop|relic_choice|event|ancient.jsonl.gz`, one JSON row per decision. Built by `simulator/codex_macro_bc.py` from the cache `~/spire-codex/top` (made by `codex_top.py`).
Common fields: `run`, `split` (`heldout` when crc32(run) % 10 == 0, the rule of `student_bc.held_out`; never train on it), `act`, `floor` (global index), `room`, `hp` (at decision time), `max_hp`, `gold`,
`deck` [[card id, count, upgraded count]] rebuilt from the run log (starter deck + gains - removals + upgrades; approximate: transforms and enchants are not tracked), `relics` (owned before the decision), `win` (run outcome).
Per type: `card_reward` options[], choice (index, -1 = skip); `rest` choice[] (e.g. ["SMITH"], ["HEAL"]); `shop` offered_cards/relics/potions + bought{cards,relics,potions,colorless,removed};
`relic_choice` options[], choice; `ancient` options[] (relic keys), choice; `event` event id, choice[] (option title keys).
Not included (not in the export): map options at forks, so no path decisions; no draw order; no per-turn combat. Combat comes from planner labels, not from Codex.

## Order leak fixed (2026-12-15)
The raw export lists the **picked option first** (relic_choices: index 0 in 100% of rows; card_choices: index 0 in 68%, skipped screens aside), so the screen order is lost. Every `options` / `offered_*` list is
now **shuffled with a fixed per-row seed** (crc32 of run|floor|type) and `choice` indexes the shuffled list. Skips are `choice = -1` (not a position). Chosen index after the fix, card_reward: 0 / 1 / 2 =
2948 / 3074 / 2920 (uniform over 3 options), relic_choice: mostly single-option rows (forced pickups, 7,247 of 7,756), ancient: 585 / 663 / 611.
Alternatives are unknown for `rest` (choice = what was done; HEAL/SMITH offered set not exported) and `event` (the chosen option titles only, no offered list): these are action labels, not choice-among-options rows.
`card_choices` can hold several reward screens or more than 3 cards (n options up to 25): treat rows with more than 3 options as multi-screen.

## Fields added 2026-12-15 (second version, same rows, same shuffle and held-out rule)
`ascension` (all 10), `build` (game build of the run, 0.106-0.115 mixed: filter or embed), `acts` (act names, e.g. OVERGROWTH/UNDERDOCKS, HIVE, GLORY), `modifiers`, `potion_slots`,
`potions` (potions held at the decision, rebuilt from picks, purchases, uses and discards; approximate), `floor_in_act`, `elites_act` / `fights_act` / `rests_act` / `shops_act` / `unknowns_act`
(rooms already visited in this act, no future information), `hp_lost_last_fight`, `boss_relic` (relic choice in a boss room; skips are `choice = -1`). Gold and hp are at decision time; deck triples carry the upgraded count.
Still not in the export: map options at forks, the offered set for rest sites and events, reward screen order.
