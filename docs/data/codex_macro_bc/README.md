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
