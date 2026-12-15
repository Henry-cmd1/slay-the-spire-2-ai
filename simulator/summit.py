"""Summit sprint (docs/PLAN.md): Go-Explore search for a first verified Act 3 boss kill.

An archive of game states ("cells") is grown by restarting from saved pre-room checkpoints and
exploring with the champion plus randomness (a play variant, draw-pile shuffles, occasional
different macro choices). A cell is (act, floor, HP bucket, deck-size bucket, relic bucket);
it keeps the best checkpoint (highest HP). Restarts favour deep, healthy, rarely tried cells;
one restart in four goes to the deepest cell. Boss and elite cells get many tries.

A checkpoint is a save written by the game itself at a map decision. A line (the chain from
the seed to a kill) is: the seed's opening actions, then for each hop a save plus the actions
played from it. Loading a save is deterministic, so a line is verified by replaying every hop
in a fresh runner (three times, at least two must agree) and checking the hop's end state
(act, floor, HP, gold, deck size) against the record. This is a real game won with legal moves,
found by search over random outcomes: it is not the live agent's win rate (docs/PLAN.md).

    python simulator/summit.py --workers 20 --seeds 32        # resumes from .data/summit
Stop with .data/summit/STOP. Progress: .data/summit/stats.jsonl, milestones.json.
"""
import argparse
import json
import math
import os
import pathlib
import random
import time
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED

from engine import Engine
from full_run import RUNNER_STAMP, load_stamp

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / ".data" / "summit"
SAVES = DATA / "saves"
STOP = DATA / "STOP"
FIGHTS = ("Monster", "Elite", "Boss")


# ---------------------------------------------------------------- worker side

def cell_key(summary):
    return (summary["act"], summary["floor"], int(5 * summary["hp"] / max(1, summary["max_hp"])),
            summary["deck"] // 4, min(summary["relics"], 12) // 2)


def summarize(state):
    context = state.get("context") or {}
    player = state.get("player") or {}
    return {"act": context.get("act", 1), "floor": context.get("floor", 0), "hp": player.get("hp", 0),
            "max_hp": player.get("max_hp", 80), "gold": player.get("gold", 0),
            "deck": len(player.get("deck") or []), "relics": len(player.get("relics") or []),
            "next": [c.get("type") for c in state.get("choices") or []]}


def explore(job):
    """Play from a save (or a seed) with the champion and randomness; checkpoint every map decision."""
    import ab_test
    import agent_v6
    import rewind
    from fight_search import AFTER_FIGHT, VARIANTS  # noqa: F401
    from gym import shuffled_ids

    started = time.time()
    check = job.get("verify")
    if check:  # hop check (docs/PLAN.md): replay the hop that made this save; keep it only if every replay agrees
        agree = 0
        for _ in range(check["reps"]):
            got = replay_chain([(check["parent"], check["actions"], check["expected"])])
            e, g = check["expected"], (got[0] if got else None)
            agree += bool(g and all(g[k] == e[k] for k in ("act", "floor", "hp", "gold", "deck")))
        if agree < check["reps"]:
            return {"checkpoints": [], "actions": [], "source": job.get("save"), "end": None, "job": job,
                    "error": f"unverified hop {agree}/{check['reps']}", "unverified": job["save"],
                    "seconds": round(time.time() - started, 1)}
    rng = random.Random(job["rng"])
    params, learned = ab_test._state["policy"]
    agent = agent_v6.Agent({**params, **VARIANTS[job["variant"]], "replay_safe": 1}, learned, 0.0, net=ab_test._state["net"])
    engine = Engine()
    result = {"checkpoints": [], "actions": [], "source": None, "end": None, "error": None, "job": job,
              "verified": job.get("save") if check else None}
    source = job.get("save")
    actions = []  # every request of this job: a checkpoint is replayed from the job's source, never from
    # an earlier checkpoint of the same job (the live game continuing after a save differs from a reload)
    try:
        if source:
            state = engine.send({"cmd": "load_save", "path": str(SAVES / source)})
        else:
            start = {"cmd": "start_run", "character": "Ironclad", "ascension": 0, "seed": job["seed"]}
            actions.append(start)
            state = engine.send(start)
        rooms, fought, shuffled, plays = 0, False, False, 0
        for _ in range(4000):
            decision = state.get("decision")
            if state.get("type") == "error":
                result["error"] = state.get("message", "error")[:120]
                break
            if decision == "game_over":
                result["end"] = {"victory": bool(state.get("victory")), **summarize(state)}
                break
            if decision == "map_select" and state.get("choices"):
                full = engine.send({"cmd": "get_map"})
                if full.get("type") == "map":
                    state = {**state, "map": full}
                if rooms > 0 or not source:  # a checkpoint at the loaded save would duplicate it
                    name = f"{job['id']}_{len(result['checkpoints'])}.json"
                    ok = engine.send({"cmd": "write_continue_save", "path": str(SAVES / name)})
                    if ok.get("success"):
                        result["checkpoints"].append({"id": name, "upto": len(actions),
                                                      "summary": summarize(state)})
                rooms += 1
                fought = shuffled = False
                plays = 0
                if rooms > job["max_rooms"]:
                    break
            request = agent.decide(state, rng)
            kind = rewind.kind_of(state)
            if kind and rng.random() < job["macro_p"]:
                alternatives = rewind.alternatives(kind, state, request, rng, 3)
                if alternatives:
                    request = agent_v6.replay_safe_event(state, rng.choice(alternatives)) if kind == "event_choice" else rng.choice(alternatives)
                    rewind.after_forced(agent, request)
            if decision == "combat_play":
                fought = True
                plays += 1
                if not shuffled:
                    shuffled = True
                    order = {"cmd": "set_draw_order", "cards": shuffled_ids(state, rng)}
                    actions.append(order)
                    engine.send(order)
                    state = engine.send({"cmd": "get_state"})
                    request = agent.decide(state, rng)
            elif (decision == "card_reward" and not state.get("from_event")
                  and (state.get("context") or {}).get("room_type") in FIGHTS
                  and (not fought or (plays < 3 and (state.get("context") or {}).get("room_type") != "Monster"))):
                result["error"] = "fight skipped"
                break
            actions.append(request)
            state = engine.send(request)
        result["actions"] = actions
        result["source"] = source
    except (RuntimeError, OSError, KeyError, ValueError, TypeError, IndexError) as error:
        result["error"] = f"{type(error).__name__}: {error}"[:120]
    finally:
        engine.close()
    result["seconds"] = round(time.time() - started, 1)
    return result


def replay_chain(chain):
    """Replay a line; each hop is (parent save or None, actions, expected summary or None for the end).
    Returns the list of hop outcomes: end-state summaries (and victory flag for the last hop)."""
    outcomes = []
    for parent, actions, _ in chain:
        engine = Engine()
        try:
            state = engine.send({"cmd": "load_save", "path": str(SAVES / parent)}) if parent else None
            for request in actions:
                state = engine.send(request)
                if state.get("type") == "error":
                    break
            if state is None or state.get("type") == "error":
                outcomes.append(None)
                break
            summary = summarize(state)
            summary["over"] = state.get("decision") == "game_over"
            summary["victory"] = bool(state.get("victory"))
            outcomes.append(summary)
        except (RuntimeError, OSError, KeyError, ValueError, TypeError):
            outcomes.append(None)
            break
        finally:
            engine.close()
    return outcomes


# ---------------------------------------------------------------- orchestrator

class Archive:
    def __init__(self):
        self.nodes = {}        # id -> {"parent", "actions", "summary"}
        self.cells = {}        # key string -> node id
        self.tries = {}        # key string -> count
        self.last = {}         # key string -> time of last restart
        self.rooted = 0
        self.counters = {"jobs": 0, "errors": 0, "checkpoints": 0, "kept": 0, "deaths": 0}
        self.milestones = {}
        self.pins = []         # node ids kept forever (verified lines)
        self.file = DATA / "archive.json"

    def load(self):
        if self.file.exists():
            data = json.loads(self.file.read_text(encoding="utf-8"))
            self.__dict__.update({k: data[k] for k in ("nodes", "cells", "tries", "rooted", "counters", "milestones", "pins")
                                   if k in data})
        return self

    def save(self):
        data = {k: getattr(self, k) for k in ("nodes", "cells", "tries", "rooted", "counters", "milestones", "pins")}
        temporary = self.file.with_suffix(".tmp")
        temporary.write_text(json.dumps(data), encoding="utf-8")
        temporary.replace(self.file)

    # --- cell choice
    def pick(self, rng):
        keys = list(self.cells)
        nodes = [self.nodes[self.cells[k]]["summary"] for k in keys]
        depth = [(s["act"] - 1) * 17 + s["floor"] for s in nodes]
        if rng.random() < 0.25:
            top = max(range(len(keys)), key=lambda i: (depth[i], nodes[i]["hp"]))
            return keys[top], nodes[top]
        now = time.time()
        weights = []
        for i, k in enumerate(keys):
            hp_frac = nodes[i]["hp"] / max(1, nodes[i]["max_hp"])
            fresh = 1.0 + 3.0 / (1 + self.tries.get(k, 0)) + min(2.0, (now - self.last.get(k, 0)) / 600)
            weights.append(math.exp(depth[i] / 5.0) * (0.3 + hp_frac) * fresh)
        i = rng.choices(range(len(keys)), weights)[0]
        return keys[i], nodes[i]

    def job(self, rng, seeds, counter):
        counter[0] += 1
        job = {"id": f"j{int(time.time())}_{counter[0]}", "rng": rng.randrange(10**9),
               "variant": rng.choice([0, 0, 1, 2, 3, 4]), "macro_p": rng.choice([0.0, 0.1, 0.25]),
               "max_rooms": rng.randint(1, 6)}
        if not self.cells or (self.rooted < seeds and rng.random() < 0.4):
            job.update(seed=f"SUM{self.rooted:04d}", save=None, max_rooms=6, macro_p=0.0, variant=0)
            self.rooted += 1
            return job
        key, node = self.pick(rng)
        self.tries[key] = self.tries.get(key, 0) + 1
        self.last[key] = time.time()
        fight_next = any(t in ("Boss", "Elite") for t in node["next"])
        if fight_next:
            job["max_rooms"] = rng.randint(1, 2)  # many tries at this fight, shuffled and varied
            job["macro_p"] = 0.0
        node_id = self.cells[key]
        job.update(save=node_id, seed=None, cell=key)
        record = self.nodes[node_id]
        if not record.get("verified"):
            boss_hop = record["summary"]["floor"] >= 15
            job["verify"] = {"parent": record["parent"], "actions": record["actions"],
                             "expected": record["summary"], "reps": 5 if boss_hop else 3}
        return job

    # --- integrate results
    def integrate(self, res):
        self.counters["jobs"] += 1
        if res.get("verified") and res["verified"] in self.nodes:
            self.nodes[res["verified"]]["verified"] = True
            self.counters["hops_verified"] = self.counters.get("hops_verified", 0) + 1
        bad = res.get("unverified")
        if bad:
            self.counters["hops_rejected"] = self.counters.get("hops_rejected", 0) + 1
            for key, node_id in list(self.cells.items()):
                if node_id == bad:
                    del self.cells[key]  # the cell is empty again; a later checkpoint can fill it
            return None
        if res["error"]:
            self.counters["errors"] += 1
            kind = "err: " + res["error"][:40].replace(str(SAVES), "")
            self.counters[kind] = self.counters.get(kind, 0) + 1
        for cp in res["checkpoints"]:
            self.counters["checkpoints"] += 1
            if res["source"] and res["source"] not in self.nodes:
                continue  # its source was cleaned up while this job ran
            self.nodes[cp["id"]] = {"parent": res["source"], "actions": res["actions"][:cp["upto"]],
                                    "summary": cp["summary"], "born": time.time()}
            key = json.dumps(cell_key(cp["summary"]))
            old = self.cells.get(key)
            if old is None or cp["summary"]["hp"] > self.nodes[old]["summary"]["hp"]:
                self.cells[key] = cp["id"]
                self.counters["kept"] += 1
        end = res["end"]
        if end and not end["victory"]:
            self.counters["deaths"] += 1
        return end

    def chain_of(self, node_id):
        """Hops from the seed to a node, oldest first: (save to load or None, actions, end summary)."""
        hops = []
        while node_id:
            node = self.nodes[node_id]
            hops.append((node["parent"], node["actions"], node["summary"]))
            node_id = node["parent"]
        hops.reverse()
        return hops

    def collect_garbage(self, active=()):
        keep = set()
        cutoff = time.time() - 900  # recent nodes and sources of running jobs stay
        recent = [n for n, v in self.nodes.items() if v.get("born", 0) > cutoff]
        for node_id in list(self.cells.values()) + list(self.pins) + recent + [a for a in active if a]:
            while node_id and node_id not in keep and node_id in self.nodes:
                keep.add(node_id)
                node_id = self.nodes[node_id]["parent"]
        for node_id in list(self.nodes):
            if node_id not in keep:
                del self.nodes[node_id]
        for path in SAVES.glob("*.json"):
            if path.name not in keep:
                try:
                    path.unlink()
                except OSError:
                    pass


def depth_stats(archive):
    by_act, best = {}, (0, 0)
    for node_id in archive.cells.values():
        s = archive.nodes[node_id]["summary"]
        by_act[s["act"]] = by_act.get(s["act"], 0) + 1
        best = max(best, (s["act"], s["floor"]))
    return {"cells": len(archive.cells), "by_act": by_act, "deepest": best}


def verify(executor, archive, node_id, final, label, log):
    """Replay the line (the node's ancestors, then optionally `final` = (actions, expected end)) three
    times in fresh runners; true if at least two replays reproduce every recorded hop."""
    chain = archive.chain_of(node_id)
    if final:
        chain.append((node_id, final[0], final[1]))
    futures = [executor.submit(replay_chain, chain) for _ in range(3)]
    agree = 0
    for future in futures:
        outcomes = future.result()
        good = len(outcomes) == len(chain) and all(o is not None for o in outcomes)
        if good:
            for (_, _, expected), got in zip(chain, outcomes):
                if "victory" in expected:  # final hop: the game outcome
                    good &= got["over"] and got["victory"] == expected["victory"]
                else:
                    good &= all(got[k] == expected[k] for k in ("act", "floor", "hp", "gold", "deck"))
        agree += bool(good)
    log(f"verify {label}: {agree}/3 replays agree over {len(chain)} hops")
    return agree >= 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=20)
    parser.add_argument("--seeds", type=int, default=32)
    parser.add_argument("--hours", type=float, default=0.0, help="0 = until STOP")
    args = parser.parse_args()
    import ab_test
    import train_v6
    SAVES.mkdir(parents=True, exist_ok=True)
    archive = Archive().load()
    rng = random.Random()
    counter = [0]
    stats_path = DATA / "stats.jsonl"
    started = time.time()
    last_stats = last_save = last_gc = time.time()
    last_verify = 0.0
    champion = train_v6.DIRECTORY / "champion_net.json"

    def log(message):
        with (DATA / "summit.log").open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")

    with ProcessPoolExecutor(args.workers, initializer=ab_test.init,
                             initargs=(train_v6.base_policy(), str(champion) if champion.exists() else None)) as ex:
        pending = {}
        log(f"start: {len(archive.cells)} cells, {archive.rooted} seeds rooted")
        while not STOP.exists() and (not args.hours or time.time() - started < args.hours * 3600):
            while len(pending) < args.workers * 2:
                job = archive.job(rng, args.seeds, counter)
                pending[ex.submit(explore, job)] = job
            done, _ = wait(list(pending), return_when=FIRST_COMPLETED)
            for future in done:
                job = pending.pop(future)
                try:
                    res = future.result()
                except Exception as error:  # a worker died; the archive is unaffected
                    archive.counters["errors"] += 1
                    log(f"worker error {error!r}")
                    continue
                end = archive.integrate(res)
                for cp in res["checkpoints"]:
                    s = cp["summary"]
                    if (s["act"] >= 3 and "act2_boss" not in archive.milestones and cp["id"] in archive.nodes
                            and time.time() - last_verify > 900):
                        last_verify = time.time()
                        if verify(ex, archive, cp["id"], None, f"act2_boss via {cp['id']}", log):
                            archive.milestones["act2_boss"] = {"job": job["id"], "at": time.strftime("%F %T"),
                                                               "node": cp["id"], "load": load_stamp(),
                                                               "runner_stamp": RUNNER_STAMP}
                            archive.pins.append(cp["id"])
                            log("MILESTONE: first verified Act 2 boss kill")
                if end and end["victory"] and (not res["source"] or res["source"] in archive.nodes):
                    final = (res["actions"], {"victory": True})
                    if verify(ex, archive, res["source"], final, f"victory {job['id']}", log):
                        name = f"victory_{len(archive.milestones)}"
                        archive.milestones[name] = {"job": job["id"], "at": time.strftime("%F %T"),
                                                    "node": res["source"], "tier": "A (hop-verified chain)",
                                                    "load": load_stamp(), "runner_stamp": RUNNER_STAMP}
                        if res["source"]:
                            archive.pins.append(res["source"])
                        hops = archive.chain_of(res["source"]) if res["source"] else []
                        hops.append((res["source"], res["actions"], {"victory": True}))
                        (DATA / f"{name}.json").write_text(json.dumps(hops), encoding="utf-8")
                        log(f"MILESTONE: verified Act 3 boss kill ({name})")
            if time.time() - last_gc > 20:
                archive.collect_garbage([j.get("save") for j in pending.values()])
                last_gc = time.time()
            if time.time() - last_stats > 60:
                row = {"t": time.strftime("%F %T"), **depth_stats(archive), **archive.counters,
                       "milestones": list(archive.milestones)}
                with stats_path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row) + "\n")
                last_stats = time.time()
            if time.time() - last_save > 120:
                archive.save()
                (DATA / "milestones.json").write_text(json.dumps(archive.milestones, indent=1), encoding="utf-8")
                last_save = time.time()
        archive.save()
        (DATA / "milestones.json").write_text(json.dumps(archive.milestones, indent=1), encoding="utf-8")
        for future in pending:
            future.cancel()


if __name__ == "__main__":
    main()
