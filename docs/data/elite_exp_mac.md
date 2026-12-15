# Elite experiment on the Mac (arms E0, E1, E3; seeds MEX0000-0511, paired)
Runner 6bcc0acfe16b, dll 0dba5816, net 3c133258bb89, override d86730ab24a2b73b, champion.json 3a26d93991e8a0a6, agent_v6 dcc7466a595728b1 (sandpit_floor default 5 is in agent_v5 DEFAULT params, so it is in the policy). Data: mac-results `elite_exp/`. E2 not run (needs the matchup model).
| arm | valid / err | mean score (se) | Act 1 cleared | Act 2 boss entries | Act 2 cleared | elite visits | death per visit: A1 elite / A2 elite / A1 boss / A2 boss |
|---|---|---|---|---|---|---|---|
| E0 avoid (champion) | 511 / 1 | **2.206** (0.036) | 75.3% | 90 | 7 | 55 | 2.9% / 40.0% / 18.1% / 92.2% |
| E1 fight A1 elites | 509 / 3 | 2.053 (0.042) | 65.0% | 102 | 14 | 381 | 5.2% / 26.7% / 24.8% / 86.3% |
| E3 fight all at HP>=60% | 512 / 0 | 1.947 (0.037) | 64.3% | 55 | 5 | 468 | 5.7% / 43.4% / 25.9% / 90.9% |
Paired vs E0: **E1 -0.147 (se 0.043)**, 508 pairs, 161 identical; **E3 -0.260 (se 0.043)**, 511 pairs, 99 identical.
Reading: E1 lowers score and Act 1 clear (the Act 1 boss kills 24.8% vs 18.1%, entering the boss weaker despite relics?) but **more games reach the Act 2 boss (102 vs 90) and twice as many clear it (14 vs 7)**; by the spec's grade (metric 1 up, score may fall at most 0.05) E1 fails the score condition (-0.147). E3 is worse on every count. (Act 2 boss entries from visits; clear counts are small, se roughly 3.)
