# v11 next direction (Dec 15, 17:10Z): boss and elite combat first, PPO only as a later gate

## Why the plan changes
Every macro imitation route failed on our own measurements: human-pick BC (M1-M4, lambda prior at all weights), DAgger labels (split-half correlation 0.355, signal 29% of variance; the champion's own pick already beats alternatives by +0.058 readiness, se 0.015), gold saving, relic order, E1/E1h elites, smithing arms W1-W3. Macro is near a local optimum for the current fight player. The remaining measured gaps are in fights: Act 2 boss deaths 92-97% per visit, Kin Priest 68% death at the Act 1 boss, Act 2 elites 42-58% death, transplant gap 23 pts with equal decks (upgrade count matters more than choice).

## Decision
1. Do not start whole-game PPO on macro heads now. The same noise problem that killed DAgger (29% signal) applies to a 2.5% win-rate reward, and Windows host time is better spent where the signal is measured. Keep PPO as a gate after step 4 (below).
2. v11 = boss and elite fight strength. Three parts, in order:
   a. Boss rollout search at scale (already running): at boss and elite fights, search at decisions where top-1/top-2 gap is small, K 4-16 with common random numbers, planner as finisher. Grade on boss bench (>= 40 fights per boss, paired), pass if death rate falls >= 8 pts or HP lost falls >= 6 at equal wall time budget. Record cost per fight.
   b. Boss-specific rules from boss logs (Kin Priest audit, Knowledge Demon heal timing, Decimillipede, Entomancer, Infested Prism), each one a small rule found by log reading, as with Insatiable (+13 pts) and Kaiser Crab (+22 on HUM). Order by death mass: Kin Priest (Act 1 boss, every run passes it), then Act 2 elites, then Knowledge Demon.
   c. Fight value net for boss/elite states only (not the general combat net that failed parity twice): train on search outputs from (a) as targets (expert iteration), judged by the same boss bench. Gate: matches search at 1/5 of its time.
3. Upgrade lever: since upgrade count is worth ~12 pts per 5 on human decks and U3 (8 upgrades) gave +7.9 on our boss decks, test upgrade supply that does not cost fights: fewer rests skipped, Armaments/upgrade effects, Act 1 event upgrades, shop/ancient upgrade options. This is a count lever, not placement. One test arm (whole-game, 512 paired) after the boss rules are in.
4. Gate for PPO or distillation later: when boss bench death falls below 70% at Act 2 bosses and the champion's Act 2 clear is above 6%, rerun the macro question with a denser target (boss readiness plus Act clear) and with the better fight player. Until then macro is frozen at the champion.

## Grading and guards
Whole game 512 paired seeds each: score >= E0 -0.05, Act 1 clear within 3 pts. Boss bench: 40+ fights per boss, paired seeds, report death rate and HP lost with CI. Transplant OUR arm (82 boss entries, 20 shuffles) as the readiness-to-fight check. All numbers mark "unverified" until a second query agrees (entry 41 rule).

## Budget
Windows host: search at scale and Kin Priest audit are running; each boss rule about half a day; value net 1-2 days only if (a) passes. Mac: bench and whole-game confirmation seeds. Stop rule: if (a) and (b) together do not lift Act 2 clear above 4% on 512 paired seeds within 3 days, escalate to the expert-iteration net (c) as the main line and report to the maintainer that the Act 2 wall needs a stronger fight player rather than better macro.

## Honest expectation
Guess, not evidence: boss rules plus search could take Act 2 clear from 2.6% to 4-8%. Reaching the Act 3 boss reliably still needs a much stronger fight player, which is why 2c is the main line if 2a and 2b stall.
