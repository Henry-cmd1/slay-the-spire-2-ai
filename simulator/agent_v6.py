"""Full-game Ironclad agent v6: deck building judged by a learned value model.

v5 judges each card on its own (a fixed value per card plus learned corrections).
v6 asks a neural network "how far will this run get if I take this?" for every
choice that changes the run: card rewards (including skip), shop buys and removals,
relics, upgrades and resting. The network sees the whole deck, relics, HP, gold and
where we are, so a card's worth depends on what is already in the deck and on what
is coming (value_net.py, features.py). Combat, map and events still use v5.

Until a value model exists, or for choices it has no opinion on, v6 plays as v5.
"""
import json
import pathlib
import random

import agent_v5
from agent_v5 import base_name, RELIC_PRIOR
from features import snapshot, with_card, without_card, upgraded_card, with_relic, with_hp
from full_run import action

DEFAULTS = {
    "value_weight": 1.0,       # how much the network's opinion counts against the v5 prior
    "prior_weight": 0.02,      # tie-breaker from v5's card value (score units per value point)
    "skip_margin": 0.0,
    "strike_first_removal": 0.0,  # v9 step 1: remove a Strike (then Defend) at every affordable shop
    "remove_bonus": 0.0,       # extra score for removing a card at a shop        # a card must beat skipping by this much (score units)
    "shop_margin": 0.01,       # a purchase must beat keeping the gold by this much
    "heal_amount": 0.3,        # rest heals this share of max HP
    # The network overrides v5's choice only when it expects at least this much more
    # final score (0.03 is about half a floor). Guards against acting on noise.
    "trust_margin": 0.03,
    # Ablation (96 paired seeds): the network helps on card rewards (+0.14) and shops (+0.05)
    # but hurts at rest sites (-0.29, smiths too often) and on upgrade/remove screens (-0.03).
    # Those two stay with v5 until a better network earns them back.
    "net_rest": 0,
    "net_card_select": 0,
}


# Event options whose card prompt the engine sometimes skips (docs/specs/bench_coverage.md): replays that
# cross them are not exact. Replay-dependent searches (Rewind, Summit, seed search) pass replay_safe=1.
_UNSAFE_EVENTS = {"Self-Help Book", "Field of Man-Sized Holes"}  # whole event until event_probe.py lists options
_UNSAFE_FILE = pathlib.Path(__file__).resolve().parent.parent / "docs" / "data" / "replay_unsafe_events.json"


def _unsafe_options():
    try:
        return set(json.loads(_UNSAFE_FILE.read_text(encoding="utf-8")).get("unsafe") or [])
    except (OSError, ValueError):
        return None


def replay_safe_event(state, request):
    if request.get("action") != "choose_option":
        return request
    name = state.get("event_name")
    options = [o for o in state.get("options") or [] if not o.get("is_locked") and o.get("is_enabled", True)]
    listed = _unsafe_options()
    def unsafe(o):
        if listed:
            return f"{name}|{o.get('title')}" in listed
        return name in _UNSAFE_EVENTS and not any(
            w in (o.get("title") or "").lower() for w in ("leave", "skip", "ignore"))
    chosen = next((o for o in options if o["index"] == (request.get("args") or {}).get("option_index")), None)
    if chosen is None or not unsafe(chosen):
        return request
    safe = [o for o in options if not unsafe(o)]
    for o in safe:  # prefer an explicit leave/skip
        if any(w in (o.get("title") or "").lower() for w in ("leave", "skip", "ignore")):
            return action("choose_option", option_index=o["index"])
    return action("choose_option", option_index=safe[0]["index"]) if safe else request


class Agent(agent_v5.Agent):
    def __init__(self, params=None, learned=None, explore=0.0, net=None, record=False):
        # Without a network, v6 plays as v5 and explores v5's card picks for the first data.
        super().__init__(params, learned, explore if net is None else 0.0)
        self.p = {**DEFAULTS, **self.p}
        self.net = net
        self.explore_deck = explore
        self.record = record
        self.snapshots = []       # (snapshot, exploratory) at each floor, for training
        self.choices = []         # (kind, chosen, options, act, floor, exploratory)

    def v5_choice(self, method, state, rng):
        """The action v5 would take here, without changing this agent's state."""
        saved = (self.purpose, self.shop_visit, self.removed_here, len(self.picks))
        try:
            return getattr(agent_v5.Agent, method)(self, *((state, rng) if method in ("card_reward", "shop") else (state,)))
        finally:
            self.purpose, self.shop_visit, self.removed_here = saved[:3]
            del self.picks[saved[3]:]

    def worth(self, snaps):
        return self.net.predict(snaps)

    def log(self, kind, chosen, options, state, explored):
        context = state["context"]
        self.choices.append((kind, chosen, options, context.get("act"), context.get("floor"), explored))

    # ----- card rewards -----
    def card_reward(self, state, rng):
        if self.p.get("macro_lambda", 0) > 0 and state.get("cards"):
            try:
                import macro_student
                lp = macro_student.card_logprobs(state)
                cards = state["cards"]
                counts = self.deck_counts(state["player"])
                lam = self.p["macro_lambda"]
                scores = [self.pick_value(c, counts) + lam * lp[i] for i, c in enumerate(cards)]
                skip = state.get("can_skip", True)
                skip_score = self.pick_bar(state) + (lam * lp[len(cards)] if skip else -1e9)
                best = max(range(len(cards)), key=scores.__getitem__)
                if scores[best] >= skip_score or not skip:
                    return action("select_card_reward", card_index=cards[best]["index"])
                return action("skip_card_reward")
            except Exception:
                pass
        if self.p.get("macro_student", 0) >= 0.5 and state.get("cards"):
            try:
                import macro_student
                k = macro_student.pick_card_reward(state, skip_bias=self.p.get("macro_skip_bias", 0.0))
                if k < 0:
                    return action("skip_card_reward")
                return action("select_card_reward", card_index=state["cards"][k]["index"])
            except Exception:
                pass
        if self.net is None:
            return super().card_reward(state, rng)
        cards = state.get("cards") or []
        can_skip = state.get("can_skip", True)
        base = snapshot(state)
        options = list(cards) + ([None] if can_skip else [])
        if self.explore_deck and rng.random() < self.explore_deck:
            pick = rng.choice(options)
            explored = True
        else:
            snaps = [with_card(base, c) if c is not None else base for c in options]
            values = self.worth(snaps)
            counts = self.deck_counts(state["player"])
            v5 = self.v5_choice("card_reward", state, rng)
            v5_index = v5["args"].get("card_index") if v5.get("action") == "select_card_reward" else None
            scored = []
            for c, v in zip(options, values):
                bonus = self.p["prior_weight"] * self.pick_value(c, counts) if c is not None else 0.0
                margin = 0.0 if c is not None else self.p["skip_margin"]
                if (c["index"] if c is not None else None) == v5_index:
                    margin += self.p["trust_margin"]
                scored.append(self.p["value_weight"] * v + bonus + margin)
            pick = options[max(range(len(options)), key=scored.__getitem__)]
            explored = False
        self.log("card", "SKIP" if pick is None else base_name(pick),
                 [("SKIP" if c is None else base_name(c)) for c in options], state, explored)
        if pick is None:
            return action("skip_card_reward")
        return action("select_card_reward", card_index=pick["index"])

    # ----- shops -----
    def shop(self, state, rng):
        if self.net is None:
            return super().shop(state, rng)
        player = state["player"]
        gold = player["gold"]
        visit = (state["context"].get("act"), state["context"].get("floor"))
        if visit != self.shop_visit:
            self.shop_visit, self.removed_here = visit, False
        base = snapshot(state)
        options = [("leave", None, base)]
        removal = state.get("card_removal_cost")
        if removal and not self.removed_here and gold >= removal:
            # Value of removing the card the network most wants gone.
            names = {(e[0], e[1]) for e in base["deck"]}
            removals = [without_card(base, n, u, removal) for n, u in names]
            values = self.worth(removals)
            i = max(range(len(removals)), key=values.__getitem__)
            options.append(("remove", None, removals[i]))
        for card in state.get("cards", []):
            if card.get("is_stocked") and card["cost"] <= gold:
                options.append(("card", card, with_card(base, card, card["cost"])))
        for relic in state.get("relics", []):
            if relic.get("is_stocked") and relic["cost"] <= gold:
                options.append(("relic", relic, with_relic(base, relic["name"], relic["cost"])))
        basics = [e for e in base["deck"] if e[0] in ("Strike", "Defend")]
        if (self.p["strike_first_removal"] >= 0.5 and removal and not self.removed_here
                and gold >= removal and basics):
            choice = next(o for o in options if o[0] == "remove")
            explored = False
        elif self.explore_deck and rng.random() < self.explore_deck:
            choice = rng.choice(options)
            explored = True
        else:
            values = self.worth([o[2] for o in options])
            v5 = self.v5_choice("shop", state, rng)
            v5_key = {"remove_card": ("remove", None), "buy_card": ("card", v5["args"].get("card_index")),
                      "buy_relic": ("relic", v5["args"].get("relic_index"))}.get(v5.get("action"), ("leave", None))
            scored = []
            for (kind, item, _), v in zip(options, values):
                if (kind, item["index"] if item is not None else None) == v5_key:
                    v += self.p["trust_margin"]
                bonus = 0.0
                if kind == "card":
                    bonus = self.p["prior_weight"] * self.pick_value(item, self.deck_counts(player))
                elif kind == "relic" and ("r:" + item["name"]) not in self.net.index:
                    # Unknown relic to the network: fall back to the prior.
                    bonus = 0.01 * (RELIC_PRIOR.get(item["name"], 4.5) - 4)
                if kind == "remove":
                    bonus += self.p["remove_bonus"]  # thinner decks (the maintainer's suggestion)
                margin = 0.0 if kind == "leave" else self.p["shop_margin"]
                scored.append(v + bonus - margin)
            choice = options[max(range(len(options)), key=scored.__getitem__)]
            explored = False
        kind, item, _ = choice
        self.log("shop", kind if item is None else f"{kind}:{item['name']}", len(options), state, explored)
        if kind == "remove":
            self.removed_here = True
            self.purpose = "remove"
            return action("remove_card")
        if kind == "card":
            return action("buy_card", card_index=item["index"])
        if kind == "relic":
            self.purpose = "best"
            return action("buy_relic", relic_index=item["index"])
        # Potions stay with the v5 rule once nothing better is worth buying.
        slots = 3 - len(player.get("potions") or [])
        potions = [p for p in state.get("potions", []) if p.get("is_stocked") and p["cost"] <= gold]
        if potions and slots > 0 and self.p["buy_potions"] >= 0.5:
            return action("buy_potion", potion_index=min(potions, key=lambda p: p["cost"])["index"])
        return action("leave_room")

    # ----- rest sites -----
    def rest(self, state):
        if self.p.get("macro_rest", 0) >= 0.5:
            try:
                import macro_student
                opts = [o for o in state["options"] if o.get("is_enabled", True) and not o.get("is_locked")]
                by = {(o.get("option_id") or "").upper(): o for o in opts}
                pick = macro_student.pick_rest(state, set(by))
                if pick in by:
                    self.purpose = "upgrade" if pick == "SMITH" else None
                    return action("choose_option", option_index=by[pick]["index"])
            except Exception:
                pass
        if self.net is None or not self.p["net_rest"]:
            return super().rest(state)
        player = state["player"]
        options = [o for o in state["options"] if o.get("is_enabled", True) and not o.get("is_locked")]
        ids = {(o.get("option_id") or "").upper(): o for o in options}
        if "HEAL" in ids and "SMITH" in ids:
            base = snapshot(state)
            heal = with_hp(base, base["hp"] + self.p["heal_amount"] * base["max_hp"])
            names = sorted({e[0] for e in base["deck"] if not e[1]})
            smiths = [upgraded_card(base, n) for n in names] or [base]
            values = self.worth([heal] + smiths)
            v5 = self.v5_choice("rest", state, None)
            heal_value, smith_value = values[0], max(values[1:])
            if v5["args"].get("option_index") == ids["HEAL"]["index"]:
                heal_value += self.p["trust_margin"]
            else:
                smith_value += self.p["trust_margin"]
            choice = ids["HEAL"] if heal_value >= smith_value else ids["SMITH"]
            self.purpose = "upgrade" if choice is ids["SMITH"] else None
            self.log("rest", choice.get("option_id"), 2, state, False)
            return action("choose_option", option_index=choice["index"])
        return super().rest(state)

    # ----- card selection (upgrade and remove screens) -----
    def card_select(self, state):
        purpose = self.purpose
        if state["context"].get("room_type") == "RestSite":
            purpose = "upgrade"
        cards = state.get("cards") or []
        low, high = state.get("min_select", 1), state.get("max_select", 1)
        if self.net is None or not self.p["net_card_select"] or purpose not in ("upgrade", "remove") or not cards or max(low, min(high, 1)) != 1:
            return super().card_select(state)
        base = snapshot(state)
        if purpose == "upgrade":
            candidates = [c for c in cards if not c.get("upgraded")] or cards
            snaps = [upgraded_card(base, base_name(c)) for c in candidates]
        else:
            candidates = cards
            snaps = [without_card(base, base_name(c), int(bool(c.get("upgraded")))) for c in candidates]
        values = self.worth(snaps)
        v5 = self.v5_choice("card_select", state, rng=None)
        v5_index = int(str(v5["args"].get("indices", "-1")).split(",")[0]) if v5.get("action") == "select_cards" else -1
        values = [v + (self.p["trust_margin"] if c["index"] == v5_index else 0.0) for c, v in zip(candidates, values)]
        best = candidates[max(range(len(candidates)), key=values.__getitem__)]
        self.purpose = None
        return action("select_cards", indices=str(best["index"]))

    def event(self, state, rng):
        if self.p.get("macro_ancient", 0) >= 0.5 and state.get("event_name") == "Neow":
            try:
                import macro_student
                options = [o for o in state.get("options", []) if not o.get("is_locked") and o.get("is_enabled", True)]
                if options:
                    k = macro_student.pick_ancient(state, [o.get("title") for o in options])
                    return action("choose_option", option_index=options[k]["index"])
            except Exception:
                pass
        return super().event(state, rng)

    def sandpit_play(self, state):
        """The Insatiable's Sand Pit kills the player when it reaches 0 (it drops 1 on each enemy turn). A Frantic Escape (1 energy)
        raises it by 1. Play Frantic Escapes while the counter is below `sandpit_floor` (2 is the minimum that survives the turn)."""
        counter = None
        for e in state.get("enemies") or []:
            for pw in e.get("powers") or []:
                if (pw.get("name") or pw.get("id")) == "Sandpit":
                    counter = pw.get("amount")
        if counter is None or counter >= self.p["sandpit_floor"]:
            return None
        energy = state.get("energy") or 0
        for c in state.get("hand") or []:
            if c.get("id") == "CARD.FRANTIC_ESCAPE" and c.get("can_play") and c.get("cost", 1) <= energy:
                return action("play_card", card_index=c["index"])
        return None

    def rocket_first(self, state, request):
        """Kaiser Crab (docs/specs/boss_rules.md): Rocket has less HP; kill it first. Retarget attacks from Crusher to a live Rocket."""
        enemies = state.get("enemies") or []
        rocket = next((e for e in enemies if e.get("name") == "Rocket" and e.get("hp", 0) > 0), None)
        if rocket is None or not any(e.get("name") == "Crusher" for e in enemies):
            return request
        args = request.get("args") or {}
        if request.get("action") == "play_card" and args.get("target_index") is not None:
            crusher = next((e for e in enemies if e.get("name") == "Crusher"), None)
            if crusher is not None and args["target_index"] == crusher["index"]:
                return action("play_card", **{**args, "target_index": rocket["index"]})
        return request

    def decide(self, state, rng):
        if self.record and state.get("decision") == "map_select" and state.get("player"):
            self.snapshots.append(snapshot(state))
        if state.get("decision") == "combat_play" and self.p.get("sandpit_floor", 0) > 0:
            forced = self.sandpit_play(state)
            if forced is not None:
                return forced
        request = super().decide(state, rng)
        if state.get("decision") == "combat_play" and self.p.get("kaiser_rocket_first", 0) >= 0.5:
            request = self.rocket_first(state, request)
        if self.p.get("replay_safe") and state.get("decision") == "event_choice":
            request = replay_safe_event(state, request)
        return request
