"""Live search at hallway fights (HS1): fight_search.TurnSearch with a paired (common random numbers) rollout comparison,
an override only when the best candidate beats the planner's pick by more than `se_mult` standard errors, a per-fight rollout
budget, and a room/act filter. Use with the fast engine: FASTSIM=1 PYTHONPATH=<sts2-fastsim>/hook (rollouts use engine.Engine)."""
import math

import fight_search
from fight_search import TurnSearch, evaluate


class HallSearch(TurnSearch):
    def __init__(self, make_agent, shuffles=3, top=3, budget=45, margin=1.0, acts=(2,), room="Monster", se_mult=1.0):
        super().__init__(make_agent, shuffles=shuffles, top=top, budget=budget, margin=margin, rooms=(room,))
        self.acts, self.se_mult = set(acts), se_mult
        self.stats = {"fights": 0, "decisions": 0, "searched": 0, "changed": 0, "rollouts": 0}

    def wants(self, state):
        ctx = state.get("context") or {}
        return ctx.get("room_type") in self.rooms and ctx.get("act") in self.acts

    def search(self, save_path):
        self.stats["fights"] += 1
        return super().search(save_path)

    def choose(self, state, default):
        import turn_planner
        from agent_v5 import DISCARDING, base_name
        agent = self.agent
        self.stats["decisions"] += 1
        if default.get("action") == "use_potion":
            return default
        options = agent.legal_actions(state)
        p = agent.p
        if p["fight_model"] >= 0.5:
            p = {**p, **agent.fight_estimates(state)}
        scores = turn_planner.rank_turn(state, options, p)
        ranked = sorted(range(len(options)), key=lambda i: -scores[i])
        ranked = [i for i in ranked if options[i]["action"] != "use_potion"][:self.top]
        if len(ranked) < 2 or scores[ranked[0]] - scores[ranked[1]] > self.margin:
            return default
        self.stats["searched"] += 1
        vals = {}
        for i in ranked:
            row = [evaluate(self.save_path, self.prefix, state, options[i], self.make_agent, 7919 * k) for k in range(self.rollout_shuffles)]
            self.left -= self.rollout_shuffles
            self.stats["rollouts"] += self.rollout_shuffles
            if any(v is None for v in row):
                return default
            vals[i] = row
        top = ranked[0]
        best = max(ranked, key=lambda i: (sum(vals[i]), i == top))
        if best == top:
            return default
        diff = [b - a for a, b in zip(vals[top], vals[best])]
        m = sum(diff) / len(diff)
        se = (sum((x - m) ** 2 for x in diff) / max(1, len(diff) - 1)) ** 0.5 / math.sqrt(len(diff))
        if m <= 0 or m <= self.se_mult * se:
            return default
        self.stats["changed"] += 1
        choice = options[best]
        if choice["action"] == "play_card":
            card = next(c for c in state["hand"] if c["index"] == choice["args"]["card_index"])
            agent.purpose = "worst" if base_name(card) in DISCARDING else "best"
        return choice
