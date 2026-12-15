# Monster book and exact memory (the maintainer, Dec 14)

Part of the larger game book (docs/specs/game_book.md): same extraction job, same verification harness.

The maintainer: the model should see everything a human can see, and use what a machine does better: it **remembers everything**. (1) It knows exactly what is
in the deck and the exact probability of each card next turn, where a human has a vague feeling. (2) It knows every monster: first attack, the next
one, the effect, so it plans ahead, **especially for bosses**. Look up the wiki and tutorials to make sure it "knows" them.

## Legality
Allowed: anything a human can know from the screen, from memory, or from the wiki: displayed intent, each monster's move pattern and phase rules,
the effects of each move, exact pile contents. Not allowed: the outcome of a random choice the game has not revealed (the roll), draw order, RNG state.
In the game the next move is shown as an intent; so the **move after the displayed one**, and the next few, follow the monster's pattern, which is public.

## Part A: the monster book (`docs/data/monster_book.json`)
One entry per monster id (all in `docs/data/encounters.json`: Act 1 Overgrowth, Underdocks, Act 2 Hive, Act 3 Glory, elites, bosses, event fights):
- HP by ascension, starting move, **move table**: for each move id, effect (damage, hits, block, buffs/debuffs with amounts, summons, status cards added), and
  the **transition rule** to the next move: fixed cycle, "cannot repeat twice", weighted choice with probabilities, conditional on HP threshold or on the
  player's action (e.g. "if the player has Block", phase two below 50% HP), first-turn rule.
- Phase and threshold events (split, enrage at turn N, summon at turn M), minions and what happens when the leader dies.
- Fields for the planner: `damage_next_k_turns` (expected and worst case, with the displayed intent as turn 1), `status_added`, `buff_timeline`.
Sources, in order of authority:
1. **The game assemblies** (extract move tables and transition code with the same tool that lists encounters; this is exact and also unblocks audit check 11).
2. **Our own logs** (empirical check): from thousands of fights, the observed sequence of displayed intents per monster gives a measured transition table with
   counts; every cell of Part A must match it (deterministic cycles 100%, random moves within sampling error). Mismatch = a wrong extraction or a game rule we mis-read.
3. **Wiki and tutorials** (cross-check and the human-readable notes): the Slay the Spire 2 community sources found (mobalytics.gg encounter pages, bloxodes.com wiki,
   metabot.gg encounter pages, untapped.gg elite and boss guides) and the Slay the Spire wiki for patterns carried over from the first game. Differences between the wiki
   and the assemblies are listed in `docs/data/monster_book_diff.md`; the assemblies and logs win. The Windows host thread (or the Mac laptop thread, as it needs no runner) can pull the
   pages in a browser; the planning thread reads them for the review.
Acceptance tests: (a) every monster in encounters.json has an entry; (b) the book predicts the next displayed intent from the previous intents with 100% accuracy for
fixed-cycle monsters and the right distribution for weighted ones, on held-out fights; (c) bosses reviewed by hand against the wiki.

## Part B: how the models use it
- **Net inputs per enemy:** enemy id embedding, current move id, **the next K = 3 moves** with their probabilities (one-hot if fixed), their damage and effects, turns until the
  next big hit, phase flags, turn count, HP fraction. Enemy history (last 4 moves seen) stays as a fallback and as a consistency check.
- **Planner:** replace `incoming_damage(enemy)` (current intent only) by the book's expected damage over the next 2-3 turns, and block planning ("block now vs next turn"),
  which also gives idea 6 (engine-exact numbers) its enemy side. **Bosses first:** a boss planning table (burst turns, scaling per turn, summon timing) feeds the planner and the
  fight bench; each Act 1/2/3 boss gets a hand review.
- **Deck-vs-boss matchup:** the matchup head uses the boss's move timeline (damage per turn curve), not just the id. This gives the "deck win condition" in specs/human_coverage.md a number.

## Part C: exact memory (the maintainer's point 1)
Compute, never estimate, from the real pile contents (a machine does this exactly): `p_in_next_hand[card]` (hypergeometric, with the reshuffle), the probability that
the next hand contains **at least one** of a set (e.g. any block card; any card that can kill), the probability of each total energy-cost curve, the exact expected damage and
block of next turn's best play (via the 8-hand sample now, 32 later), and turns until the key card is expected. Also the exact deck composition at all times (counts per card,
upgraded flags), already in the net v2 inputs. Check: Monte-Carlo agreement within 1% on 1,000 logged states.

## Order and gates
1. Extract the move tables from the assemblies and build the book (Windows host, 0.5-1 day; first job anyway).
2. Verify against logs and the wiki (`monster_book_diff.md`), bosses reviewed by planning.
3. Add the Part B inputs to net v2/v3 and the planner's enemy side; each is an ablation on held-out fights (bench), then 512 seeds. Boss fights first, since the book matters most
   there: measure HP lost and death rate on the boss subset of bench_set_v2.
4. Matchup head retrained with the boss timelines.
Stop rule: any input with no held-out gain after two rounds is dropped and logged. Keep the book anyway for the audit and the app (the advisor needs it for the screen reader).


## First cross-check result (Mac laptop thread, PR 43: `docs/data/monster_book_diff.md`, `monster_wiki.json`, bosses only)
Most boss rows match. To resolve against logs and the engine: Vantom Dismember 26 vs 27, Soul Fysh Scream 13 vs 11, Waterfall Giant HP 240 vs 250, Kaiser Crab HP (the book equals the wiki's A8+ values: check which ascension the book extracted),
Torch Head Amalgam first move (book 26 damage, wiki 14-18). **Important: Doormaker + Door (Act 3 boss, HP 489 + 155) is missing from the book and from `encounters.json`**; Aeonglass is in the book but not on the wiki page. Check whether
the true Act 3 boss pool is complete in `encounters.json`, the bench saves and the audit's coverage check (the earlier audit saw only 1 of 3 Act 3 bosses in the bench; this may be the reason). The wiki may be a different build: logs and the engine decide.


## Resolution of the cross-check (Windows host, 2026-12-14 night) and ascension values
The book is **A0**; every conflict was an ascension or build difference, not a bug: Vantom Dismember 26 at A0 and 30 at A5+ (the wiki's 27 / 30 is a different build for the base), Soul Fysh Scream 13 at A0 and 15 at higher ascensions,
Waterfall Giant HP 240 at A0 and 250 at A8+, Torch Head Amalgam does open with 26. **Doormaker and Door are not in this build**; the Act 3 boss pool is Aeonglass, Queen and Test Subject, matching `encounters.json`. Kaiser Crab is a two-part class set
(Crusher and Rocket) and is covered in the log check. **For the A10 target (final goal):** the book must carry per-ascension values (HP, damage, and ascension-gated move changes such as the A5+ Dismember and the A8+ HP rises) as a
second column for each field, with the ascension that triggers each change, extracted from the assemblies the same way, and a model input `ascension`. Until then all numbers are A0 and the A10 work must not reuse them. Added to the game book's "ascension rules" table.
