# Pro-play dataset: design

The maintainer's request (Dec 14): convert the best players' winning runs into something the model can study,
store them efficiently outside the main repo, and keep the set growing. Today the model only learns
from its own random trying. This document specifies the format, the converter, the storage and the
growth plan. The converter (`simulator/codex_convert.py`) and the sync job (`simulator/codex_sync.py`)
are built on the Windows host, which can reach spire-codex.com. Facts below were read from the site's live API
on 2026-12-14.

## 1. What Spire Codex actually has

| Source | Endpoint | What it holds | Limit |
|---|---|---|---|
| Run list | `GET /api/runs/list?username=&character=&ascension=&game_mode=&winrate_min=&has_replay=&page=&limit=` | one row per run: win, ascension, mode, build, floors, deck size, `run_hash`, `player_token`, submitted time | 60 requests/min with a free key |
| Run summary | `GET /api/runs/shared/{run_hash}` | seed, build, `map_point_history`: per room the card choices (picked or not), rest choice, shop buys, event and ancient options, relic and potion choices, HP/gold/damage per room, final deck | macro decisions only, **no per-turn card plays** |
| Replay | `GET /api/runs/{run_hash}/replay` (gzip NDJSON, 0.1-0.5 MB per run) | action-level event stream: header (seed, build, `reloads`, mods), map graph, every `decision` with all options and the chosen `outcome`, `combat_start` with RNG stream counters and `draw_order`, every `play` (card, upgrade, target, cost paid), enemy `intent`/`move`/`hit`/`power`/`block`, shop, rest, upgrades, `resume`/`remap` after save reloads | only runs uploaded by the Codex mod (replay version 9, mod v1.5.0, builds around v0.115) |
| Leaderboard | `GET /api/leaderboards/elo?limit=100&min_runs=50` | top players with win rate and per-character record | |
| Bulk export | `/exports/runs-<build>.jsonl.gz` | summary-level runs; **`player_token` is null in the files**, so use the live API for player filtering | 12.8 GB total |

What this means:
- **Macro decisions (card picks and skips, shops, rest sites, events, relic choices, path) are
  available at scale** for any player via run summaries. Top players have hundreds of runs each
  (saenn: 146 standard A10 Ironclad runs).
- **Combat plays exist only in replays**, and replays exist for a minority of runs. The site's
  counts for replays by character and player are flagged as lower bounds and looked inconsistent
  when I probed them (Ironclad replays: "at least 2"; NPC 161 and one other top-20 player ~164;
  saenn, YukiSky and COLD RAIN: 0). So the first job of the Windows host is to **count Ironclad replays per
  player properly by paging the list endpoint**; combat cloning on Ironclad may be thin, and the
  macro dataset is the dependable part.
- The replay header carries `reloads` (number of save reloads) and logs `resume`/`remap` events when
  a run was reloaded. That gives a clean "no save/load" flag (probably what "NOSL" meant); top
  records of 100% may include reloaded runs. Keep `reloads` in the dataset and use `reloads == 0`
  for the honest subset.

## 2. Is replay-verification in our runner possible?

In principle yes, because a replay gives the seed, the build, every decision's chosen option index
and every card played with target. Conditions:
1. **Same game build.** Replays are tied to a build id (e.g. v0.115.0+5b7e59a8). Our runner uses the
   installed Steam build. The converter must read our build id and only try runs of that build
   (other builds have different card numbers and enemy moves). If our build is old, the dataset is
   still useful for macro decisions, but exact verification is limited to matching builds.
2. **No mods affecting gameplay** (`mods[].affects_gameplay` all false) and `game_mode == standard`.
3. **Mapping actions:** decisions use `option_index` in the order the game presents, which our runner
   shares (same assemblies). For plays, pick the card in our hand with the same id and upgrade
   level (identical copies are equivalent), then the logged target.
4. **Check as you go:** after each room compare HP, gold and deck size with the replay's `hp`,
   `gold` and `deck` events. First mismatch = `verified: false`, with the floor recorded.

If it verifies, every decision comes with the exact state our own agent would see
(`state` JSON from our runner), so no translation between schemas is needed and labels are exact.
Test before building anything big: take 20 replays of our build and report the verified fraction.
The earlier finding that the runner is not fully deterministic at some event card rewards means
some runs will fail verification; those fall back to summary-level labels.

## 3. Format (schema v1)

Alignment with the play archive (`docs/ARCHIVE.md`): the canonical pro record is the action list
`(build, seed, actions)`, so a pro run is one more path in the per-seed prefix tree. The `macro` and
`combat` blocks below are a **readable view** that the converter writes next to the actions, so the
cloning code can read decisions with their options without replaying; if the archive and the view
disagree, the actions win. When the archive format exists, `codex_convert.py` writes the actions in
its encoding and the view is regenerated from them.


One line per run, JSON, compressed in shards (`*.jsonl.zst`). Small: actions, not states.

```
{"v": 1, "run": "<run_hash>", "tok": "<player_token or sha256(username)[:16]>",
 "seed": "5PWUUA9XF27S", "build": "v0.115.0", "char": "IRONCLAD", "asc": 10,
 "mode": "standard", "win": true, "reloads": 0, "src": "replay" | "summary",
 "replay_level": "full" | "macro" | "none", "build_label": "v0.115.0+5b7e59a8",
 "verified": null | true | false, "diverged_at_floor": null | 23,
 "skill": 0.90,                       # the player's A10 win rate at ingest time
 "macro": [                           # one entry per non-combat decision, in order
   {"k": "card_reward", "floor": 6, "act": 1,
    "ctx": {"hp": 57, "mhp": 80, "gold": 109, "deck": [["STRIKE_IRONCLAD",0], ...],
            "relics": ["BURNING_BLOOD"], "pots": ["ATTACK_POTION"]},
    "opts": ["BLUDGEON", "TAUNT", "SKIP"], "pick": 0},
   {"k": "map", ..., "opts": [{"coord": "3,4", "kind": "monster"}, ...], "pick": 1},
   {"k": "rest", ..., "opts": ["rest", "smith"], "pick": 1}, ...],
 "combat": [                          # only for src == replay
   {"floor": 2, "enc": "SHRINKER_BEETLE_WEAK", "turns": [
      {"n": 1, "hand": ["STRIKE_IRONCLAD", ...], "enemies": [{"id": "...", "hp": 22, "intent": ["debuffstrong"]}],
       "plays": [["STRIKE_IRONCLAD", 0, "SHRINKER_BEETLE"], ...], "hp_lost": 5}], "result": "victory"}]}
```
Decision kinds: `ancient`, `event`, `map`, `card_reward`, `skip`, `shop_buy`, `shop_remove`, `rest`,
`upgrade_pick`, `remove_pick`, `potion_use`, `boss_relic`. Card, relic and potion ids are the game ids **with** their category prefix (`CARD.STRIKE_IRONCLAD`,
`RELIC.BURNING_BLOOD`), the same as the play archive; the replay files omit the prefix and the converter adds it. Size: summary runs ~3 KB, replay runs ~25 KB per run after zstd (a few
thousand pro runs fit in well under 100 MB). If `verified` is true, a second file type holds
the exact states:

`states-<shard>.npz`: feature tensors regenerated from the replay-verification run with the
**same featuriser as the live agent** (`features.snapshot` and the combat encoder), versioned by
`feat_v`. These are caches, rebuilt from the action files, so they are not the source of truth.

## 4. Where to store it

| Option | Verdict |
|---|---|
| Main repo | No: bloats the code repo. Only the schema, a loader, a manifest and a 50-run sample go there (`data/pro_sample.jsonl`). |
| **New repo `spire-pro-data` + GitHub Releases** | **Chosen.** The repo holds `SCHEMA.md`, `manifest.json` (shards, sha256, counts, build ids, cursors) and the converter version. Shards are attached to releases named `data-YYYYMMDD` (assets up to 2 GB each, no bandwidth quota like LFS). Public repo, since the source is public and the site says its data is free and open; store only `player_token` or a hash, not usernames. Credit Spire Codex in the README. |
| Git LFS | No: free accounts get 1 GB storage and 1 GB bandwidth per month; one full export would use it up. |
| Google Drive | Working cache on the Windows host (`SpireAI/pro-data/`), not the source of truth. |

The training code reads from a local cache directory and downloads missing shards by manifest, so
a fresh machine needs one command (`python simulator/codex_sync.py --pull`).

## 5. Keeping it growing

`codex_sync.py` (run daily on the Windows host, takes minutes):
1. Fetch the top 100 from `/api/leaderboards/elo` (min 50 runs). Cohort = players with A10 win
   rate >= 70% (recomputed each run; players enter and leave).
2. For each cohort player, list runs newer than the stored cursor (`submitted_at`), all characters
   (Ironclad first for our training, the rest stored for later; the maintainer may play others).
3. Skip run hashes already stored. Fetch the summary; fetch the replay when `has_replay`.
4. Convert, verify against our build when possible, append to the open shard `data-YYYY-MM`.
5. Monthly (or at 1 GB) close the shard, upload as a release asset, update `manifest.json`.
6. Also keep a **wide set** for the value net: all Ironclad A5-10 wins by anyone, weighted by player
   skill, so the dataset is not limited to 100 players.

Volume: top players add roughly 100-300 runs a week among them; at 3,600 requests per hour the
sync is never the bottleneck.

## 6. How the model uses it

| Version | Use |
|---|---|
| v9 | Profile and priors only (step 2a): pick/skip/removal/shop/rest statistics of top players vs ours; skill-weighted card priors as pick-head features. |
| v10 | If enough Ironclad replays verify: the combat network is first cloned from verified top-player turns (state from our runner, action = their play), then from the planner. Else clone the planner only. |
| v11 | Behaviour cloning of macro decisions (all kinds above) as the warm start, weighted by `skill` and `reloads == 0`, then RL. |
| Any time | Held-out check: how often does our agent choose what the top players chose in the same state? A single number to track alongside the score. |

Cautions: imitation of average players made earlier bots worse (Doron Singer); top players' macro
choices depend on playing well afterwards (smithing 76% of rests because their HP stays high);
combat imitation needs verified states or it learns from a different game build.

## 7. First tasks for the Windows host (in order, each under a day)

1. Count replays per player and character by paging `/api/runs/list?has_replay=true` (the totals
   shown are lower bounds). Report Ironclad replays for the top 100 and overall.
2. Read our build id and list which Codex builds match it. Report the number of matching runs.
3. `codex_convert.py` for summary runs (macro), tested on saenn's 146 runs. Verify the shard
   size and that `pick` agrees with `card_choices.was_picked`.
4. Replay-verify 20 replays of our build; report the verified fraction and the first-divergence
   reasons.
5. Create `spire-pro-data` repo, first release, `codex_sync.py --pull/--push`.

## 8. Answers to the archive design's five questions (sts2-fastsim/docs/ARCHIVE.md)

1. **Seeds and action lists?** Pro **replays** carry the seed and every decision's chosen option index
   and every card play (card id, upgrade, target): full. Pro **summaries** carry the seed and every
   non-combat decision with its options, but no combat plays. So three levels: `replay_level =
   full`, `macro` (decision rows with a seed, not replayable end to end) and `none`. Combat plays are
   symbolic (card id, upgrade, target id), so a full pro trace is stored as a **symbolic action
   stream** and resolved to option indices by replaying in our runner of the same build; the trace is
   marked `resolved: false` until then.
2. **Scope.** Mostly Ironclad, Ascension 10 standard, but store every character and ascension; the
   columns are generic. Note the mismatch: our agent trains at A0 while pro data is mostly A10 (different
   enemy numbers), so cloning macro choices from A10 transfers with a risk, and `ascension` is always a column.
3. **Build.** Codex runs span builds v0.109 to v0.115 and are labelled with version strings like
   `v0.115.0+5b7e59a8`, not dll hashes. Store `build_label` next to the dll sha prefix, and record our
   own label from the game files. Pro traces with a different build are `replayable = false`.
4. **Ids.** Game ids with category prefix (`CARD.STRIKE_IRONCLAD`), as the archive does; the replay
   stream omits the prefix and the converter adds it.
5. **Outcome.** Pros have win/loss, floors reached, killed-by and run time, not `game_score`. The
   converter derives `score = floors/17 + acts_cleared + 3*win` from them (flag `score_derived`).
   Extra pro fields to keep as tags: `no_reload` (`reloads == 0`), the player's skill (A10 win rate)
   in a side table, and `source = pro`.

Other points for the archive: add a `forks` table (parent trace and step, two child traces, outcome
difference) because contrastive labels are what the heads train on; keep **all** action lists (they are
tiny) and apply the tiers only to derived tables, which supersedes the "recipe only" tier in
`docs/ARCHIVE.md`; mark every game from a runner before commit c53901e as invalid.
