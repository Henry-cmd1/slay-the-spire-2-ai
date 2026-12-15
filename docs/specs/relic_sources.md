# Non-combat relic sources: shops, chests, ancients (Dec 15 13:40Z; from the Windows host relic table and the Codex table)
Gap at the Act 2 boss (relics by source, humans vs ours): non-combat relics about 12 vs 5.1. Humans (docs/data/codex_relic_sources.md, per run): ancient 3.40, treasure 2.87 (+0.34 unknown->treasure), shop 2.10 (+0.12), events 1.73; visits per run: ancient 2.97, treasure 2.98, shop 2.99, event 5.71, elite 7.07. Ours (Windows host): treasure+ancient 2.67, events 1.95, shops 0.43. So: shops short by 1.7, treasure+ancient short by about 4, events fine.
## What the code does today (simulator/agent_v5.py `shop`)
Order: card removal (if gold >= removal price and a removable card exists) -> cards with pick value above max(shop_card_bar 5.0, pick bar) -> **relic last** (`relic_reserve` 0, best RELIC_PRIOR then cheapest) -> potions. Path: shops are visited only with gold >= `shop_gold` (145); the map priority gives Shop 6 if gold is enough. Relics are bought only if gold remains after removal and cards.
## Hypotheses (each measured before changing code)
1. **Shop order and gold:** the card and removal purchases drain the gold before the relic comes up (relic prices are higher than cards). Measure per shop visit: gold at entry, what was bought in order, relic prices offered, relics affordable but not bought.
2. **Shop visits:** humans visit 2.99 shops per run; measure ours (we may route around shops, or arrive with too little gold).
3. **Ancient choices (about 3.4 relics per human run, 1.29 in Act 1 and 1.11 in Act 2):** ancient rooms offer several options; we may pick non-relic options. Log options offered and chosen per ancient visit.
4. **Treasure rooms:** humans visit 2.98 per run at 0.96 relics per visit; ours: visits per run and relics per visit (key/lock mechanics, skipped chests).
5. **Room-visit table:** visits per run by room type (monster, elite, rest, shop, treasure, event, ancient) through the Act 2 boss, humans vs ours: tells whether the route (not the room logic) is the gap.
## Experiments (one at a time, 512 paired seeds, fixed runner, grade below)
- R1: shop order: relic before cards when affordable and RELIC_PRIOR >= 4.5; keep removal first once per visit; `relic_reserve` sweep 0/50.
- R2: gold-saving: path_gain_shop and `shop_gold` raised to the cheapest relic price seen (about 150-200), skip card purchases below pick value 7 while gold is under a relic's price.
- R3: ancient options: prefer relic options unless the alternative beats a measured value; use the Codex choice distribution as the prior.
- R4: chest and event rules only if the measurements show losses.
## Grade
Relics by source at Act 2 boss entry (non-combat total 5.1 to at least 8), the transplant OUR arm win rate (13.3% now with the sandpit rule), whole-game Act 2 boss clear (1.38%), guard: score not below baseline minus 0.05 and Act 1 clear not below minus 3 points. Two misses close an arm; at most 6 h each. These relics cost no HP, unlike elites; the E1h arm waits for their results.
