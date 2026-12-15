"""Rollout search over whole fights using save replays (v7 experiment).

At the start of a chosen fight (bosses by default) the live game writes a pre-room
checkpoint. Fresh runners load it and play the fight once per (policy variant, draw-pile
shuffle); the variant with the best mean result plays the real fight, which continues
from a runner that loaded the same checkpoint (full_run.practice swaps the process).

The draw pile is shuffled in every rollout, so the search does not see the real draw
order. Enemy randomness comes from the checkpoint and is shared with the real fight.
"""
import random

from engine import Engine

VARIANTS = [
    {},
    {"risk": 0.7, "risk_low_hp": 1.2},
    {"risk": 1.7, "risk_low_hp": 2.6},
    {"future_weight": 2.6},
    {"kill_bonus": 12.0},
]
DEATH = -40
# Decisions that mean the fight is over (card choices from potions or cards happen inside it).
AFTER_FIGHT = {"card_reward", "map_select", "game_over", "rewards", "event_choice", "rest_site", "shop",
               "treasure", "boss_reward"}


def enter_fight(engine, save_path, agent, rng):
    """Load the checkpoint in `engine` and play up to the first combat decision."""
    state = engine.send({"cmd": "load_save", "path": str(save_path)})
    if state.get("type") == "error":
        raise RuntimeError(state.get("message"))
    if state.get("decision") == "map_select" and state.get("choices"):
        node = state["choices"][0]
        state = engine.send({"cmd": "action", "action": "select_map_node",
                             "args": {"col": node["col"], "row": node["row"]}})
    for _ in range(20):
        if state.get("decision") == "combat_play" or state.get("type") == "error":
            break
        state = engine.send(agent.decide(state, rng))
    return state


def rollout(save_path, agent, shuffle_seed):
    rng = random.Random(shuffle_seed)
    engine = Engine()
    try:
        state = enter_fight(engine, save_path, agent, rng)
        if state.get("decision") != "combat_play":
            return None
        ids = [(c.get("id") or "").split(".", 1)[-1] for c in state["player"].get("deck") or []]
        rng.shuffle(ids)
        engine.send({"cmd": "set_draw_order", "cards": ids})
        state = engine.send({"cmd": "get_state"})
        hp = None
        for _ in range(400):
            decision = state.get("decision")
            if decision in AFTER_FIGHT or state.get("type") == "error":
                break
            if decision == "combat_play":
                # HP at our last decision (rewards after a boss may already include healing).
                hp = (state.get("player") or {}).get("hp", 0)
            state = engine.send(agent.decide(state, rng))
        if state.get("decision") == "game_over" and not state.get("victory"):
            return DEATH
        if state.get("decision") not in AFTER_FIGHT or hp is None:
            return None
        return hp
    except (RuntimeError, OSError, KeyError, ValueError, TypeError):
        return None
    finally:
        engine.close()


class FightSearch:
    """Wraps an agent: decide() plays with the chosen variant during a searched fight."""

    def __init__(self, make_agent, shuffles=2, rooms=("Boss",), variants=VARIANTS):
        self.make_agent = make_agent
        self.agent = make_agent({})
        self.base = dict(self.agent.p)
        self.shuffles = shuffles
        self.rooms = set(rooms)
        self.variants = variants
        self.log = []

    def wants(self, state):
        return (state.get("context") or {}).get("room_type") in self.rooms

    def search(self, save_path):
        results = []
        for v, variant in enumerate(self.variants):
            scores = [rollout(save_path, self.make_agent(variant), 1000 * v + k) for k in range(self.shuffles)]
            scores = [s for s in scores if s is not None]
            if scores:
                results.append((sum(scores) / len(scores), v))
        if not results:
            return {}
        best = max(results)
        self.log.append({"results": results, "chosen": best[1]})
        variant = self.variants[best[1]]
        self.agent.p = {**self.base, **variant}
        return variant

    def decide(self, state, rng):
        if state.get("decision") != "combat_play" and self.agent.p != self.base:
            self.agent.p = dict(self.base)
        return self.agent.decide(state, rng)


# ----- per-decision search (mode "turn") -----

def replay_to(engine, save_path, prefix):
    """Load the checkpoint and resend the live fight's requests; returns the state reached."""
    state = engine.send({"cmd": "load_save", "path": str(save_path)})
    if state.get("decision") == "map_select" and state.get("choices"):
        node = state["choices"][0]
        state = engine.send({"cmd": "action", "action": "select_map_node",
                             "args": {"col": node["col"], "row": node["row"]}})
    for request in prefix:
        state = engine.send(request)
    return state


def same_state(a, b):
    key = lambda s: (s.get("decision"), (s.get("player") or {}).get("hp"), (s.get("player") or {}).get("block"),
                     tuple(c.get("name") for c in s.get("hand") or []),
                     tuple((e.get("hp"), e.get("block")) for e in s.get("enemies") or []))
    return key(a) == key(b)


def finish(engine, state, agent, rng):
    """Play the rest of the fight with `agent`; returns HP at our last combat decision or DEATH."""
    ids = [(c.get("id") or "").split(".", 1)[-1] for c in (state.get("player") or {}).get("deck") or []]
    rng.shuffle(ids)
    if state.get("decision") == "combat_play":
        engine.send({"cmd": "set_draw_order", "cards": ids})
        state = engine.send({"cmd": "get_state"})
    hp = (state.get("player") or {}).get("hp")
    for _ in range(400):
        decision = state.get("decision")
        if decision in AFTER_FIGHT or state.get("type") == "error":
            break
        if decision == "combat_play":
            hp = (state.get("player") or {}).get("hp", 0)
        state = engine.send(agent.decide(state, rng))
    if state.get("decision") == "game_over" and not state.get("victory"):
        return DEATH
    if state.get("decision") not in AFTER_FIGHT or hp is None:
        return None
    return hp


def evaluate(save_path, prefix, live, candidate, make_agent, seed):
    rng = random.Random(seed)
    engine = Engine()
    try:
        state = replay_to(engine, save_path, prefix)
        if not same_state(state, live):
            return None
        state = engine.send(candidate)
        agent = make_agent({})
        agent.purpose = "best"
        return finish(engine, state, agent, rng)
    except (RuntimeError, OSError, KeyError, ValueError, TypeError):
        return None
    finally:
        engine.close()


class TurnSearch(FightSearch):
    """At close combat decisions in a searched fight, try the planner's top candidates by
    rollouts (replayed from the checkpoint, draw pile shuffled) and play the best."""

    def __init__(self, make_agent, shuffles=2, top=3, budget=120, margin=1.0, rooms=("Boss",)):
        super().__init__(make_agent, shuffles=0, rooms=rooms, variants=[{}])
        self.rollout_shuffles, self.top, self.budget, self.margin = shuffles, top, budget, margin
        self.save_path, self.prefix, self.left = None, None, 0

    def search(self, save_path):
        self.save_path, self.prefix, self.left = save_path, [], self.budget
        self.log.append({"decisions": 0, "changed": 0, "rollouts": 0})
        return {}

    def decide(self, state, rng):
        if self.prefix is None:
            return super().decide(state, rng)
        decision = state.get("decision")
        if decision in AFTER_FIGHT:
            self.prefix = None
            return super().decide(state, rng)
        request = self.agent.decide(state, rng)
        if decision == "combat_play" and self.left >= self.top * self.rollout_shuffles:
            request = self.choose(state, request)
        self.prefix.append(request)
        return request

    def choose(self, state, default):
        import turn_planner
        from agent_v5 import DISCARDING, base_name
        agent = self.agent
        if default.get("action") == "use_potion":
            return default
        options = agent.legal_actions(state)
        p = agent.p
        if p["fight_model"] >= 0.5:
            p = {**p, **agent.fight_estimates(state)}
        scores = turn_planner.rank_turn(state, options, p)
        ranked = sorted(range(len(options)), key=lambda i: -scores[i])
        ranked = [i for i in ranked if options[i]["action"] != "use_potion"][:self.top]
        if len(ranked) < 2 or scores[ranked[0]] - scores[ranked[-1]] > self.margin:
            return default
        log = self.log[-1]
        log["decisions"] += 1
        results = []
        for i in ranked:
            values = [evaluate(self.save_path, self.prefix, state, options[i], self.make_agent, 7919 * k + i)
                      for k in range(self.rollout_shuffles)]
            self.left -= self.rollout_shuffles
            log["rollouts"] += self.rollout_shuffles
            values = [v for v in values if v is not None]
            if not values:
                return default
            # Ties keep the planner's order.
            results.append((sum(values) / len(values), -len(results), i))
        best = options[max(results)[2]]
        if best != default:
            log["changed"] += 1
        if best["action"] == "play_card":
            card = next(c for c in state["hand"] if c["index"] == best["args"]["card_index"])
            agent.purpose = "worst" if base_name(card) in DISCARDING else "best"
        return best
