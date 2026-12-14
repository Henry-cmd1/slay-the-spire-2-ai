"""Full-game Ironclad agent v6: deck building judged by a learned value model.

v5 judges each card on its own (a fixed value per card plus learned corrections).
v6 asks a neural network "how far will this run get if I take this?" for every
choice that changes the run: card rewards (including skip), shop buys and removals,
relics, upgrades and resting. The network sees the whole deck, relics, HP, gold and
where we are, so a card's worth depends on what is already in the deck and on what
is coming (value_net.py, features.py). Combat, map and events still use v5.

Until a value model exists, or for choices it has no opinion on, v6 plays as v5.
"""
import random

import agent_v5
from agent_v5 import base_name, RELIC_PRIOR
from features import snapshot, with_card, without_card, upgraded_card, with_relic, with_hp
from full_run import action

DEFAULTS = {
    "value_weight": 1.0,       # how much the network's opinion counts against the v5 prior
    "prior_weight": 0.02,      # tie-breaker from v5's card value (score units per value point)
    "skip_margin": 0.0,        # a card must beat skipping by this much (score units)
    "shop_margin": 0.01,       # a purchase must beat keeping the gold by this much
    "heal_amount": 0.3,        # rest heals this share of max HP
}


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

    def worth(self, snaps):
        return self.net.predict(snaps)

    def log(self, kind, chosen, options, state, explored):
        context = state["context"]
        self.choices.append((kind, chosen, options, context.get("act"), context.get("floor"), explored))

    # ----- card rewards -----
    def card_reward(self, state, rng):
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
            scored = []
            for c, v in zip(options, values):
                bonus = self.p["prior_weight"] * self.pick_value(c, counts) if c is not None else 0.0
                margin = 0.0 if c is not None else self.p["skip_margin"]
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
        if self.explore_deck and rng.random() < self.explore_deck:
            choice = rng.choice(options)
            explored = True
        else:
            values = self.worth([o[2] for o in options])
            scored = []
            for (kind, item, _), v in zip(options, values):
                bonus = 0.0
                if kind == "card":
                    bonus = self.p["prior_weight"] * self.pick_value(item, self.deck_counts(player))
                elif kind == "relic" and ("r:" + item["name"]) not in self.net.index:
                    # Unknown relic to the network: fall back to the prior.
                    bonus = 0.01 * (RELIC_PRIOR.get(item["name"], 4.5) - 4)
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
        if self.net is None:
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
            choice = ids["HEAL"] if values[0] >= max(values[1:]) else ids["SMITH"]
            if choice is ids["SMITH"]:
                self.purpose = "upgrade"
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
        if self.net is None or purpose not in ("upgrade", "remove") or not cards or max(low, min(high, 1)) != 1:
            return super().card_select(state)
        base = snapshot(state)
        if purpose == "upgrade":
            candidates = [c for c in cards if not c.get("upgraded")] or cards
            snaps = [upgraded_card(base, base_name(c)) for c in candidates]
        else:
            candidates = cards
            snaps = [without_card(base, base_name(c), int(bool(c.get("upgraded")))) for c in candidates]
        values = self.worth(snaps)
        best = candidates[max(range(len(candidates)), key=values.__getitem__)]
        self.purpose = None
        return action("select_cards", indices=str(best["index"]))

    def decide(self, state, rng):
        if self.record and state.get("decision") == "map_select" and state.get("player"):
            self.snapshots.append(snapshot(state))
        return super().decide(state, rng)
