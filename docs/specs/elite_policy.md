# Elite policy v2: fight elites for relics, graded by boss readiness (Dec 15)
Why: Codex top players (597 runs at the Act 2 boss) gain 17.96 relics, of which elites 7.17 (40%), ancients 3.40, treasure 3.2, shops 2.2, events 1.73; each clears 5.4-8.5 elites; relic count tracks elite count. Ours: 6.1 relics, about no elites. Gate 4a compared elite readiness arms by whole-game score (floors) against avoid_elites and found none better, but score does not see boss strength: at the Act 2 boss our decks win 2.3% against 50.9% for human decks. Our elite deaths per visit are lopsided: Act 1 7.7%, Act 2 46.9%.
## Arms (512 seeds each, fixed runner; same seeds across arms; paired)
- **E0** avoid_elites (current champion).
- **E1** fight every Act 1 elite, avoid Act 2 and 3 elites (relics early, cheapest deaths).
- **E2** E1 plus Act 2 elites only if HP >= 70% and the matchup model's predicted death for that elite <= 15% (the T15 arm of 4a on those fights).
- **E3** fight all elites when HP >= 60%, any act (human-like; expected to lose score; shows the ceiling of relic income).
## Metrics (all four reported; the first is the grade)
1. **Act 2 boss clear rate in whole games** (and boss entries reached).
2. **Transplant OUR arm:** win rate of the planner against the Act 2 bosses with the decks, relics, potions and HP this policy produces at boss entry (>= 85 entries, 20 shuffles; standing metric from entry 28).
3. Relics and potions at boss entry, by source (elite, treasure, shop, event, ancient).
4. Whole-game score and death per visit by act x room (does it stay at 7.7% in Act 1?).
## Grade
Adopt an arm if metric 1 rises (paired, 512 seeds) and score does not fall by more than 0.05; otherwise prefer the arm with higher metric 2 and rerun with more seeds. Stop rule: two misses close the arm. Cost: 4 arms x 512 games on the fast runner.
## Follow-ups if E1 or E2 wins
Choose elite fights by the deck-vs-elite matchup (learned from the branches in idea 5), rest-before-elite rule (rest sites), potions used in elite fights, and treasure/event/shop relic sources (+3.2, +1.73, +2.2 per run for humans).

## Grading sheet (fill when results land; one row per arm, paired against E0 on the same seeds)
| arm | seeds valid | Act 1 clear (guard: not below E0 - 5 pts) | Act 2 boss clear (grade) | paired diff vs E0 (se) | relics at boss (by source) | transplant OUR win % (n entries) | score (guard >= E0 - 0.05) |
Rules: paired difference = mean over seeds of (arm - E0) for Act 2 boss clear (0/1) with a paired bootstrap 95% CI; adopt only if CI above 0 or point estimate >= +3 points with transplant OUR also up; note gate 4a's Act 1 clear drop (402 to 357 of 500) for elite-fighting arms: Act 1 clear is a real cost to watch, and E1 is designed to test whether Act 1 elites cost that much at all. Errored pairs are listed, not silently dropped.
