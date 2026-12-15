# Play archive: requirements from the planning side

Engineering design: `sts2-fastsim/docs/ARCHIVE.md` (optimization thread). This file is the learning-side
requirement list. Where they differ, the engineering design wins, except that all action lists are kept
(they are tiny) and the tiers apply to derived tables only.

The maintainer (Dec 14): reorganize the "play archive" so much more play can be stored efficiently; think about
what is worth storing from how we learn from it; later the model should read the archive fast and learn
from it; and the archive should make simulation faster. The **optimization thread designs and builds**
the storage engine. This document says what the learners need from it, so the design fits. It is
aligned with `docs/PRO_DATA.md` (pro runs are the same kind of record).

## 1. One canonical record

A game is `(build, seed, action list)`. Everything else (states, features, labels) is derived and can
be rebuilt by replaying, so it is cache, never source. Run id = hash(build, seed, actions); duplicates
vanish. Actions are compact integers in the order the game presents options (option index; for
combat, card id + upgrade + target), as in `PRO_DATA.md`.

## 2. Per-seed trees, not lists of runs

Every line played on a seed shares its prefix with the others (champion, seed search, Rewind
branches, summit sprint, a pro run on the same seed). Store **one prefix tree per (build, seed)**:
edges are actions; nodes hold the outcome statistics of every line through them (visits, wins, best
floor, best HP at the next boss, deaths). Consequences:
- storage grows with the number of *different* decisions, not the number of games;
- a fork (two edges at a node) **is** a same-state comparison: label = difference of the subtree
  outcomes. Seed search, Rewind and the maintainer's replay-until-win loop all produce forks;
- a pro line is just another path in the tree, so we can branch from it ("play the pro's first 40
  floors, then our agent") for counterfactuals.

## 3. What is worth storing (by how the learners use it)

| Keep fully (actions and fork outcomes) | Why |
|---|---|
| Every winning line, and every line that reached a new deepest cell | positive demonstrations, summit sprint results |
| Every fork where subtree outcomes differ clearly | contrastive labels for pick/rest/shop/path heads |
| The last 12 floors of every death, with the options tried there | Rewind causes |
| Pro runs (wins, `reloads == 0`) | cloning |
| Fight starts with the outcomes of each variant and shuffle tried | combat advantage labels, the fight bench |

| Keep as a recipe only (policy hash + seed + outcome, ~50 bytes) | Why |
|---|---|
| Plain self-play games that were not used for a label | reproducible by rerunning, if the policy version and runner build are recorded and determinism has been verified |

| Drop | Why |
|---|---|
| Forks whose branches all ended within noise of each other | no signal; keep the count only |
| Games from runner versions with known bugs (before c53901e) | invalid outcomes |
| Per-turn state dumps | rebuildable from actions |

Tiers: hot (last 7 days, everything), warm (labels, wins, deaths' last floors), cold (recipes and
statistics). The optimization thread decides sizes after measuring bytes per game.

## 4. Fast reads for training

- Columnar shards (npz or parquet), memory-mapped, one table per decision kind (card reward, shop,
  rest, path, event, combat turn), sorted by build and feature version `feat_v`.
- Precomputed features for the live featurisers (`features.snapshot`, the combat encoder) and a
  pointer from each row back to its tree node, so a label can be re-derived.
- Sampling by priority (|advantage|, recency) without scanning everything; a row carries its weight,
  its source (`self`, `search`, `rewind`, `pro`), the player skill for pro rows, and the build.
- The training loop must be able to ask "give me all forks of kind X with advantage > t on builds
  >= B" in seconds.

## 5. Faster simulation from the archive

- **Checkpoint cache** keyed by (build, seed, prefix hash): content-addressed saves at fight starts
  and macro decisions, with eviction by use count. Starting a branch loads the nearest cached
  prefix instead of replaying from the start (today a load costs 0.9-5 s and a replay from the start
  ~10 s). Same-state duplicates (the same state reached by different action orders) share one
  checkpoint through a state hash (the Go-Explore cell key in the summit sprint).
- **Memoised outcomes**: a fight started from an identical checkpoint with an identical policy hash
  and shuffle seed never runs twice.
- **Warm runner pool** with in-process load (blocked on the exactness failure): the cache and the
  pool multiply each other.
- Every cached item is tagged with the build and the runner version, and invalidated with them.

## 6. Acceptance tests

1. Round trip: rebuild 1,000 stored runs from `(seed, actions)` in a fresh runner; 99% reproduce the same
   outcome (runner non-determinism measured and reported).
2. Size: bytes per stored game for each tier, and total for 1 M games.
3. Read speed: the query in section 4 returns in under 5 seconds on the Windows host's SSD.
4. Speed-up: the cache lowers the mean time of a Rewind branch and a summit-sprint restart by at least 3x.

## 7. Order of work for the optimization thread

(1) the tree and the record format, writing alongside the current files without replacing them;
(2) the checkpoint cache; (3) the columnar training shards; (4) the migration of the old records;
(5) pro-run ingestion through `codex_convert.py`. Items 1 and 2 serve the summit sprint and seed
ladder directly and come first.
