# Spec: macro heads (shop, skip, rest) trained on same-state pairs

Queue ideas 2, 3 and 4 in `docs/PLAN.md`. Written ahead of time so the Windows host can build them without a
planning round. One design, three heads, three separate gates.

## Common design

- **Decision rows** come from the archive's fork tables when they exist, and until then from
  `seed_search.py` branches (card rewards) and `rewind.py` labels (all kinds). A row = decision state
  (the `features.snapshot` dict plus act, floor, HP fraction, gold, matchup `deck_score` of the
  upcoming encounters) + the option list + for each option the outcome of its branch.
- **Outcome of a branch** = `game_score` of the run after the option (same seed, champion plays on),
  averaged over 2 replays to damp runner noise. For the rest head also HP at the next boss.
- **Loss:** pairwise ranking over options of the same row: `-log sigmoid(s(a) - s(b))` weighted by
  `min(|outcome(a) - outcome(b)|, 1.5)`; pairs whose outcomes differ by under 0.1 are dropped (noise).
  Scores come from a small MLP (2 x 128) on the sparse features, trained on the GPU in under 5 minutes.
- **Use at play time:** the head overrides the champion's rule only when the head's score gap to the
  rule's choice is at least `trust_margin` (start 0.05, as `net_rest`/`trust_margin` do today); each
  head is behind its own param (`shop_head`, `skip_head`, `rest_head`), default 0.
- **Validation before any game test:** 20% of seeds held out; the head must pick the better branch
  more often than the champion's rule on held-out forks (report accuracy and the average outcome
  gain per decision).

## Head 1: shop head (idea 2, gold)

- Options: each buyable card/relic/potion, remove a card (each removable card), leave. Add a
  "spend-or-hold" feature: gold on hand and gold after.
- Why: humans spend ~260 gold per shop visit and remove ~1.6 cards in Act 2; our agent holds ~255 gold
  at Act 2 entry and keeps 8-9 of 9 basics. Strike-first removal lost because it starved buying, so
  this head must be allowed to **buy and remove in the same visit** (decide a sequence: after each
  purchase the state updates and the head is asked again).
- Gate: 512 paired seeds; report score, Act 2 entry means (HP, gold, deck size, basics held), Act 1 and 2
  hallway death per visit. Adopt if score t > 2 and gold at Act 2 entry is below 150.

## Head 2: skip head (idea 3)

- Options at a card reward: each card, skip. Features add deck size, count of the offered card
  already owned, act, and the matchup score change if the card is added.
- Why: seed search changed 129 picks and 39 of them were skips; the global `skip_margin` did nothing,
  so skipping depends on the situation. Average humans skip 15.7% / 28.3% / 39.5% of rewards in
  acts 1 / 2 / 3.
- Gate: 512 seeds; report skip rate per act (target moves toward the human 16 / 28 / 40%), score, and
  Act 2 entry deck size.

## Head 3: rest head (idea 4, heal vs smith vs other)

- Options: rest, smith (which card: best upgrade by the deck model), other relics' options. Features add
  HP fraction, HP lost expected in the next 2 fights (matchup), distance to the boss, potions.
- Why: humans heal 76-85% of the time below 50% HP and smith 91-94% above 80% HP. The old v6 network
  smithed too often and died, so label by branches, not by the value net, and include the HP-at-next-
  boss outcome.
- Gate: 512 seeds; report score, HP at Act 2 floor 6, and hallway death per visit in Act 2.

## Build order and timing

Head 1 first (largest measured gap), 1 day build + 4 hours gate; head 2 and 3 can be built in parallel
while head 1 is gated. Each is adopted or dropped the same day.

## Data needed from Rewind round 2

The Rewind cause report says which decision types matter most; build the heads in that order if it
differs. If Rewind finds fewer than 25% of deaths fixable by one macro decision, re-plan before building.
