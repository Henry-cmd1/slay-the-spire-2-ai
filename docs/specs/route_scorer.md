# Spec: route scorer for the map (v10 gate 4b)

The maintainer (Dec 15): how does the model decide the path now, and will the upgrades come in v11? Short answer for v10: yes, a cheap route scorer can be a v10 gate.

## How the path is chosen today (read from `agent_v5.py`, `turn_planner.py`)
- **Default (the champion):** greedy by room type at each fork: rest 8, treasure 6, shop 6 (only with at least 145 gold), monster 4, unknown 1, elite -4 (`map_*` params); ties random.
  On top of it, **elite-avoidance rule (a)** (the maintainer's rule, adopted): `elite_free_paths` looks along the whole remaining map and subtracts 6 for each elite on the best path, adds 1 per unknown and up to 1x per 100 gold for shops. No HP, no deck, no enemy knowledge.
- A full-map **dynamic program** exists (`plan_path`, param `path_planning`, off): it walks every route to the boss with fixed per-room HP losses (monster 0.09, elite 0.2, scaled up by act) and fixed gains; it did not pass a gate, so it is off. Its weakness: constants, not this deck's matchup against these monsters.
- Rest rule: heal below a fraction of HP (`heal_fraction`), smith otherwise; the boss rest uses a higher line.

## The route scorer (cheap, v10)
Replace constants by what we already have:
1. **Routes:** enumerate all paths from the current node to the **next rest, or the boss if no rest is reachable** (small: usually 2-12 routes, at most a few hundred nodes).
2. **Per-room cost from the matchup model** (`matchup.py`, death Brier 0.033): expected HP lost and death chance for *this deck, this HP, this act* against the hallway pool, the elite pool, and the boss. Unknown rooms: mixture measured from our logs (share monster / event / shop / treasure by act; event outcomes from the event head when it exists, until then the logged mean HP change and gold change; PRINCIPLES P6).
3. **Per-room value:** rest = heal 30% of max HP when HP is low, else the smith value; shop = expected purchases (gold, removal price, the shop head when it exists); elite = relic value + card quality (from logs), allowed when the readiness rule says the matchup death chance is under T; treasure and unknown from logs.
4. **Score of a route** = sum of values minus expected HP cost minus a **risk term**: `risk_weight * P(HP falls below the floor at any room)`, with the floor from the HP budget (v9 step 3) and the worst-case margin (PRINCIPLES P7); the final state HP margin at the next rest or boss enters with weight `boss_hp` (as in `plan_path`).
5. **Choice:** the first node of the best route; replan at every fork. A hard guard: never choose a route whose death chance (matchup model, compounded over rooms) exceeds D = 8% when a lower-risk route exists.
Cost: milliseconds per fork; no engine calls; the matchup model is already fitted (44,859 fights) and is refitted by the Windows host for new decks.

## Gates (one change at a time, quiet machine)
- **4a** (already in plan): elite readiness replaces rule (a): T in 5/10/15/25% and HP floor 0/40/60%, 512 paired seeds vs rule (a) (2.118).
- **4b** (this spec): route scorer on top of the winner of 4a, 512 paired seeds. Sweep `risk_weight` (0, 0.5, 1, 2) and D (5, 8, 12%). Metrics: score, HP at each boss entry, deaths per room type, Act 2 hallway death (18% now), relics from elites, gold unspent at Act 2 entry.
- Ablation in the same report: scorer with the matchup model replaced by the old constants (isolates what the model adds).
- Adopt if paired t > 2 on score or if HP at boss entry and Act 2 deaths improve without a score loss; otherwise log and keep 4a.
- Check against top players: elite share by HP (codex_top_macro.json) and rest distribution; flag a large mismatch, do not force.

## v11 (whole-route planning, learned)
A learned route value (a head on the transformer trained on same-seed branch outcomes and Rewind causal labels), looking beyond the next rest, with map-prediction of what each branch offers (the maintainer's earlier suggestion): the scorer's output is the label source and the baseline it must beat.
