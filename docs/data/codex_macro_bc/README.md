# Codex macro BC shards (top-player Ironclad A10 cohort; 658 runs, game builds 0.109-0.115 mixed)
Files: `card_reward|rest|shop|relic_choice|event|ancient.jsonl.gz`, one JSON row per decision. Built by `simulator/codex_macro_bc.py` from the cache `~/spire-codex/top` (made by `codex_top.py`).
Common fields: `run`, `split` (`heldout` when crc32(run) % 10 == 0, the rule of `student_bc.held_out`; never train on it), `act`, `floor` (global index), `room`, `hp` (at decision time), `max_hp`, `gold`,
`deck` [[card id, count, upgraded count]] rebuilt from the run log (starter deck + gains - removals + upgrades; approximate: transforms and enchants are not tracked), `relics` (owned before the decision), `win` (run outcome).
Per type: `card_reward` options[], choice (index, -1 = skip); `rest` choice[] (e.g. ["SMITH"], ["HEAL"]); `shop` offered_cards/relics/potions + bought{cards,relics,potions,colorless,removed};
`relic_choice` options[], choice; `ancient` options[] (relic keys), choice; `event` event id, choice[] (option title keys).
Not included (not in the export): map options at forks, so no path decisions; no draw order; no per-turn combat. Combat comes from planner labels, not from Codex.
