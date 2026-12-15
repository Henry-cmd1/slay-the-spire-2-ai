"""Full-game Ironclad agent (policy v5).

Combat uses the turn planner's search. Everything outside combat is driven by a
card value table: a hand-written prior that training corrects with learned
estimates from exploratory card picks (see train_v5.py). The agent also removes
cards and buys relics, cards and potions at shops, upgrades its best cards at rest
sites, uses potions in hard fights, and resolves card selections by purpose.
"""
import json
import numpy as np
import os
import pathlib
import re

from full_run import action
from train_boss import incoming_damage
import turn_planner

# Ironclad card strength on a 0-10 scale (5 is a solid pick). Unlisted cards use
# a value estimated from their stats. Training adds learned corrections.
CARD_PRIOR = {
    # Commons
    "Thunderclap": 5.5, "Blood Wall": 4.5, "Havoc": 2.5, "Anger": 4.0, "Cinder": 5.0, "Taunt": 4.5,
    "Perfected Strike": 4.5, "Tremble": 3.5, "Armaments": 4.5, "Twin Strike": 5.0, "Shrug It Off": 6.5,
    "True Grit": 5.0, "Setup Strike": 4.5, "Body Slam": 3.5, "Headbutt": 5.0, "Breakthrough": 5.0,
    "Pommel Strike": 6.0, "Iron Wave": 5.0, "Sword Boomerang": 4.5, "Molten Fist": 5.0,
    # Uncommons
    "Rupture": 4.0, "Inferno": 4.0, "Drum of Battle": 5.0, "Rampage": 5.0, "Cruelty": 4.0,
    "Dismantle": 5.5, "Vicious": 3.5, "Battle Trance": 6.0, "Stone Armor": 5.5, "Rage": 4.0, "Bully": 4.0,
    "Ashen Strike": 4.0, "Howl from Beyond": 5.5, "Evil Eye": 5.0, "Forgotten Ritual": 3.0,
    "Colossus": 4.5, "Unrelenting": 5.5, "Inflame": 7.0, "Stomp": 5.0, "Expect a Fight": 3.0,
    "Juggling": 3.5, "Stampede": 4.0, "Pillage": 4.5, "Whirlwind": 6.0, "Infernal Blade": 4.0,
    "Spite": 4.0, "Uppercut": 6.5, "Fight Me!": 5.0, "Bloodletting": 4.5, "Feel No Pain": 6.0,
    "Hemokinesis": 6.0, "Second Wind": 5.0, "Bludgeon": 5.5, "Burning Pact": 5.5, "Flame Barrier": 6.5,
    "Prolong": 3.0, "The Bomb": 5.0, "Ultimate Strike": 5.0, "Fisticuffs": 5.5, "Stratagem": 3.0,
    "Prowess": 5.0, "Prep Time": 4.0, "Panic Button": 4.5, "Catastrophe": 3.5, "Thrumming Hatchet": 6.0,
    "Shockwave": 6.5, "Ultimate Defend": 5.0, "Discovery": 4.5, "Salvo": 5.0, "Dramatic Entrance": 5.0,
    "Seeker Strike": 5.0, "Omnislice": 5.5, "Fight Through": 5.0, "Dark Shackles": 4.5,
    "Flash of Steel": 5.0, "Thinking Ahead": 4.0, "Equilibrium": 4.5, "Volley": 5.0,
    # Rares
    "Aggression": 5.0, "Brand": 5.5, "Hidden Gem": 3.0, "Mayhem": 4.5, "Thrash": 5.0,
    "One-Two Punch": 4.5, "Tear Asunder": 5.0, "Dark Embrace": 6.0, "Calamity": 5.0, "Splash": 4.0,
    "Offering": 8.0, "Alchemize": 3.5, "Conflagration": 6.0, "Fiend Fire": 6.0, "The Gambit": 3.0,
    "Not Yet": 4.0, "Unmovable": 5.0, "Eternal Armor": 6.5, "Nostalgia": 3.0, "Cascade": 4.0,
    "Barricade": 5.5, "Demon Form": 8.0, "Dominate": 5.5, "Hellraiser": 3.5, "Jackpot": 5.0,
    "Mangle": 6.0, "Impervious": 7.5, "Feed": 6.5, "Pyre": 6.5, "Juggernaut": 5.5, "Crimson Mantle": 6.0,
    "Rend": 5.5, "Pact's End": 4.0, "Stoke": 4.0, "Rolling Boulder": 5.5, "Master of Strategy": 6.0,
    "Apotheosis": 7.0, "Hand of Greed": 6.0, "Comet": 8.0, "Devastate": 7.0,
    # Starters and statuses
    "Strike": 0.5, "Defend": 1.0, "Bash": 5.5,
}
# v10 data (docs/PLAN.md): with SPIRE_COMBAT_LOG=<folder>, every planner combat decision is
# appended to <folder>/<pid>.jsonl (state, legal actions, planner scores, choice).
COMBAT_LOG = os.environ.get("SPIRE_COMBAT_LOG")
PILES = bool(COMBAT_LOG) and os.environ.get("SPIRE_PILES", "1") == "1"
COMBAT_LOG_RATE = float(os.environ.get("SPIRE_COMBAT_LOG_RATE", "0.25"))
_log_handle = []


def log_decision(state, options, scores, choice, pl=None):
    import random as _random
    if len(options) < 2 or _random.random() > COMBAT_LOG_RATE:
        return
    try:
        import combat_v8
        if not _log_handle:
            folder = pathlib.Path(COMBAT_LOG)
            folder.mkdir(parents=True, exist_ok=True)
            _log_handle.append((folder / f"{os.getpid()}.jsonl").open("a", encoding="utf-8"))
        row = {"s": combat_v8.compact(state), "a": [combat_v8.compact_action(o) for o in options],
               "q": [round(float(x), 4) for x in scores], "c": options.index(choice)}
        if pl is not None:
            row["s"]["pl"] = pl
        _log_handle[0].write(json.dumps(row, separators=(",", ":")) + "\n")
    except Exception:  # logging must never break a game
        pass


# Cards worth removing first, from worst to least bad.
REMOVE_ORDER = ("Curse", "Status", "Strike", "Defend")
RELIC_PRIOR = {
    "Vajra": 7, "Lantern": 8, "Bag of Marbles": 7, "Bag of Preparation": 6, "Anchor": 6, "Strawberry": 6,
    "Lee's Waffle": 7, "Blood Vial": 6, "Oddly Smooth Stone": 6, "Red Mask": 6, "Festive Popper": 6,
    "Mercury Hourglass": 7, "Happy Flower": 7, "Pen Nib": 6, "Gorget": 6, "Horn Cleat": 5, "Candelabra": 6,
    "Orrery": 6, "Brimstone": 6, "Gremlin Horn": 5, "Sling of Courage": 5, "Pantograph": 5, "Meal Ticket": 4,
    "Regal Pillow": 4, "Bronze Scales": 5, "Vambrace": 5, "Centennial Puzzle": 5, "Pendulum": 5,
    "Ghost Seed": 2, "Dingy Rug": 2, "Membership Card": 4, "Dolly's Mirror": 5, "Stone Cracker": 5,
}
# Cards whose selection screens exhaust or discard, so the worst card should be chosen.
DISCARDING = {"True Grit", "Burning Pact", "Brand", "Purity", "Second Wind", "Thrash", "Gambler's Brew"}

# Weights tuned by train_v5.py. Turn planner weights come from turn_planner.DEFAULTS.
DEFAULTS = {
    **turn_planner.DEFAULTS,
    "pick_bar": 4.2, "pick_bar_growth": 0.12, "pick_bar_act": 0.3, "duplicate_penalty": 0.8,
    "learned_scale": 1.0, "remove_bar": 1.5, "shop_card_bar": 5.0, "relic_reserve": 0.0,
    "buy_potions": 1.0, "heal_fraction": 0.55, "boss_heal_fraction": 0.8, "elite_hp_fraction": 0.7,
    "elite_bonus": 3.0, "potion_danger": 0.35, "potion_elite": 1.0,
    # Use a potion in any fight when the belt is full (a new one would be wasted) or HP is low.
    "potion_full": 0.0, "minion_aware": 0.0, "q_net": 0.0, "bc_net": 0.0, "q_weight": 1.0, "combat_model": 0.0, "cm_weight": 1.2, "cm_kill": 0.25, "minion_kill": 0.3, "potion_low_hp": 0.0,
    "power_default": 5.0, "power_length": 1.0,
    # Fight-length scoring (see turn_planner.fight_outcome)
    "fight_model": 1.0, "future_weight": 1.6, "future_block": 0.4, "intent_weight": 0.5,
    "dpt_scale": 1.0, "hit_base": 9.0, "hit_per_act": 5.0,
    # Map path planning (fractions of max HP and value points)
    "path_planning": 0.0, "path_loss_monster": 0.09, "path_loss_elite": 0.2, "path_act_loss": 0.6,
    "path_gain_monster": 1.0, "path_gain_elite": 3.0, "path_gain_unknown": 1.2, "path_gain_treasure": 2.5,
    "path_gain_shop": 1.5, "path_gain_smith": 1.5, "path_rest_heal": 0.5, "path_death": 20.0,
    "path_boss_hp": 8.0,
    # The maintainer's rule (2026-12-14): route around elites, through ? rooms and shops. Looks ahead on
    # the whole act map: each elite on the best remaining path costs avoid_elite_cost.
    "avoid_elites": 0.0, "sandpit_floor": 5, "kaiser_rocket_first": 1, "avoid_elite_cost": 6.0, "avoid_unknown_gain": 1.0, "avoid_shop_gain": 1.0,
    "avoid_from_act": 1,
    # elite readiness (v10 gate 4a): fight elites when the matchup model says the death chance is under T and HP is above the floor
    # route scorer (v10 gate 4b): enumerate routes to the next rest/boss, score by matchup-model HP cost, room value and risk
    "route_scorer": 0.0, "route_risk": 1.0, "route_D": 0.08, "route_use_model": 1.0, "route_const_loss": 6.0,
    "route_v_rest": 7.0, "route_v_shop": 5.0, "route_v_treasure": 6.0, "route_v_elite": 9.0, "route_v_monster": 2.5, "route_v_unknown": 2.0,
    "map_elite_a1": None,       # elite priority in Act 1 only (elite policy arms E1/E2)
    "elite_ready_T": 0.0, "elite_ready_floor": 0.0, "elite_ready_hp_after": 0.0, "elite_ready_priority": 3.0,
}


def base_name(card):
    return (card.get("name") or "").rstrip("+")


def stat_value(card):
    """Rough value for cards without a prior, from their visible stats."""
    stats = card.get("stats") or {}
    cost = card.get("card_cost", card.get("cost", 1))
    cost = max(0.5, cost if isinstance(cost, (int, float)) and cost >= 0 else 1)
    effect = (stats.get("damage", 0) * max(1, stats.get("repeat", 1)) + 1.2 * stats.get("block", 0)
              + 4 * stats.get("cards", 0) + 5 * stats.get("energy", 0) + 4 * stats.get("strengthpower", 0)
              + 3 * stats.get("vulnerablepower", 0) + 3 * stats.get("weakpower", 0))
    return max(1.0, min(7.0, 1.5 + effect / (2.6 * cost)))


class CardValues:
    def __init__(self, learned=None, scale=1.0):
        self.learned = learned or {}
        self.scale = scale

    def __call__(self, card):
        name = base_name(card)
        kind = card.get("type")
        if kind in ("Curse", "Status"):
            return -3.0
        value = CARD_PRIOR.get(name)
        if value is None:
            value = stat_value(card)
        value += self.scale * self.learned.get(name, 0.0)
        if card.get("upgraded") or (card.get("name") or "").endswith("+"):
            value += 0.6
        return value


class Agent:
    """One full-game policy. explore > 0 makes random card picks and logs them for learning."""

    def __init__(self, params=None, learned=None, explore=0.0):
        self.p = {**DEFAULTS, **(params or {})}
        self.value = CardValues(learned, self.p["learned_scale"])
        self.explore = explore
        self.picks = []          # (option name, act, floor, deck size, exploratory)
        self.purpose = None      # what the next card_select screen is for
        self.shop_visit = None
        self.removed_here = False

    # ----- combat -----
    def legal_actions(self, state):
        enemies = state["enemies"]
        options = []
        for card in state["hand"]:
            if not card["can_play"]:
                continue
            if card.get("target_type") == "AnyEnemy":
                options += [action("play_card", card_index=card["index"], target_index=e["index"]) for e in enemies]
            else:
                options.append(action("play_card", card_index=card["index"]))
        options.append(action("end_turn"))
        return options

    def potion(self, state):
        """Use potions in elite and boss fights, or when the incoming hit is dangerous."""
        player = state["player"]
        potions = player.get("potions") or []
        if not potions:
            return None
        enemies = state["enemies"]
        room = state["context"].get("room_type")
        incoming = max(0, sum(map(incoming_damage, enemies)) - player["block"])
        danger = incoming >= max(1, player["hp"] * self.p["potion_danger"]) or incoming >= player["hp"]
        big_fight = room in ("Boss", "Elite") and self.p["potion_elite"] >= 0.5
        full = self.p["potion_full"] >= 0.5 and len(potions) >= 3
        low = player["hp"] <= self.p["potion_low_hp"] * player["max_hp"]
        if not (danger or big_fight or full or low):
            return None
        early = state.get("round", 1) <= 2
        for potion in potions:
            name, kind = potion["name"], potion.get("target_type")
            values = potion.get("vars") or {}
            if name == "Fairy in a Bottle":
                continue
            request = action("use_potion", potion_index=potion["index"])
            if kind == "AnyEnemy":
                target = max(enemies, key=lambda e: (incoming_damage(e), e["hp"]))
                request["args"]["target_index"] = target["index"]
            defensive = "Block" in values or "PlatingPower" in values or "WeakPower" in values or name == "Blood Potion"
            if danger and defensive:
                return request
            if name == "Blood Potion" and player["max_hp"] - player["hp"] < 15:
                continue
            if big_fight and (early or danger):
                return request
            if (full or low) and not defensive and early:
                return request
            if low and defensive and incoming > 0:
                return request
        return None

    def fight_estimates(self, state):
        """Expected damage per turn from the deck, and a typical enemy hit for this act."""
        deck = state["player"].get("deck") or []
        total = 0.0
        for card in deck:
            stats = card.get("stats") or {}
            if card.get("type") == "Attack":
                total += stats.get("damage", stats.get("calculateddamage", 6)) * max(1, stats.get("repeat", 1))
        per_card = total / max(1, len(deck))
        strength = sum(x.get("amount", 0) for x in state.get("player_powers") or [] if x.get("name") == "Strength")
        dpt = self.p["dpt_scale"] * (5 * per_card + 2.5 * strength)
        act = state["context"].get("act", 1)
        return {"fight_model": True, "dpt": max(4.0, dpt),
                "typical_hit": self.p["hit_base"] + self.p["hit_per_act"] * (act - 1)}

    def combat(self, state, rng):
        choice = self._combat(state, rng)
        self._last_choice = choice
        return choice

    def _observe_piles(self, state):
        import pile_features
        if getattr(self, "_pt", None) is None:
            self._pt = pile_features.PileTracker()
            self._last_choice = None
        self._pt.observe(state, getattr(self, "_last_choice", None))
        return [round(float(v), 3) for v in self._pt.features(state)]

    def _combat(self, state, rng):
        pl = self._observe_piles(state) if (PILES or self.p.get("bc_net", 0) >= 1.5 or self.p.get("reranker", 0) >= 0.5) else None
        self._pl = pl
        potion = self.potion(state)
        if potion:
            self.purpose = "best"
            return potion
        options = self.legal_actions(state)
        p = self.p
        if p["fight_model"] >= 0.5:
            p = {**p, **self.fight_estimates(state)}
        if p.get("bc_net", 0) >= 0.5 and len(options) > 1:
            # v10: the imitation net picks the play (bench parity gate); the planner is not consulted.
            import combat_bc
            import combat_v8
            cs = combat_v8.compact(state)
            v2 = p.get("bc_net", 0) >= 1.5
            if v2:
                cs["pl"] = self._pl
            lg = combat_bc.load_net(v2=v2).logits(cs, [combat_v8.compact_action(o) for o in options[:48]])
            choice = options[int(lg.argmax())]
            if p.get("dagger", 0) >= 0.5 and COMBAT_LOG:
                # on-policy data: the net plays, the planner labels the states the net reaches
                pp = {k: v for k, v in p.items() if k not in ("bc_net", "dagger")}
                if pp["fight_model"] >= 0.5:
                    pp = {**pp, **self.fight_estimates(state)}
                planner_scores = turn_planner.rank_turn(state, options, pp)
                planner_choice = options[max(range(len(options)), key=planner_scores.__getitem__)]
                log_decision(state, options, planner_scores, planner_choice, getattr(self, "_pl", None))
            if choice["action"] == "play_card":
                card = next(c for c in state["hand"] if c["index"] == choice["args"]["card_index"])
                self.purpose = "worst" if base_name(card) in DISCARDING else "best"
            return choice
        scores = turn_planner.rank_turn(state, options, p)
        if getattr(self, "trace", None) is not None:
            import combat_v8
            cs = combat_v8.compact(state)
            cs["pl"] = getattr(self, "_pl", None)
            self.trace.append({"s": cs, "options": options, "scores": list(scores)})
        if p.get("q_net", 0) >= 0.5:
            scores = self.q_blend(state, options, scores)
        if p.get("reranker", 0) >= 0.5:
            scores = self.rerank(state, options, scores)
        choice = options[max(range(len(options)), key=scores.__getitem__)]
        if COMBAT_LOG:
            log_decision(state, options, scores, choice, getattr(self, '_pl', None))
        if choice["action"] == "play_card":
            card = next(c for c in state["hand"] if c["index"] == choice["args"]["card_index"])
            self.purpose = "worst" if base_name(card) in DISCARDING else "best"
        return choice

    def rerank(self, state, options, scores):
        """v10 residual reranker: planner score plus a capped learned correction on the top candidates."""
        import combat_v8
        import reranker
        net = reranker.load()
        if net is None:
            return scores
        try:
            idx = [i for i, o in enumerate(options) if o["action"] in ("play_card", "end_turn") and scores[i] is not None]
            idx = sorted(idx, key=lambda i: -scores[i])[:reranker.K]
            if len(idx) < 2:
                return scores
            cs = combat_v8.compact(state)
            cs["pl"] = self._pl
            delta = net.deltas(cs, [combat_v8.compact_action(options[i]) for i in idx], [scores[i] for i in idx])
        except Exception:  # never break a game: fall back to the planner
            return scores
        out = list(scores)
        margin = self.p.get("reranker_margin", 0.1)    # override the planner only when the correction wins by this much
        top = max(idx, key=lambda i: scores[i])
        gain = {i: scores[i] + d for i, d in zip(idx, delta)}
        best = max(gain, key=gain.get)
        if best != top and gain[best] - gain[top] > margin:
            out[best] = max(scores[i] for i in idx) + 1.0     # make the override the argmax
        return out

    def q_blend(self, state, options, scores):
        """v8: add the learned action value (HP until the fight ends) to the planner's score."""
        import combat_v8
        model = combat_v8.load(combat_v8.model_path())
        if model is None:
            return scores
        idx = [i for i, o in enumerate(options) if o["action"] in ("play_card", "end_turn")]
        if len(idx) < 2:
            return scores
        compact = combat_v8.compact(state)
        q = model.q_values(compact, [combat_v8.compact_action(options[i]) for i in idx])
        top = max(q)
        out = list(scores)
        for i, value in zip(idx, q):
            # Planner scores are in units of ~7 HP (turn_planner.ESTIMATE_SCALE).
            out[i] = scores[i] + self.p["q_weight"] * (value - top) / 7.0
        return out

    # ----- deck building -----
    def deck_counts(self, player):
        counts = {}
        for card in player.get("deck", []):
            counts[base_name(card)] = counts.get(base_name(card), 0) + 1
        return counts

    def pick_value(self, card, counts):
        value = self.value(card)
        if card.get("type") == "Power" or CARD_PRIOR.get(base_name(card), 0) < 6:
            value -= self.p["duplicate_penalty"] * counts.get(base_name(card), 0)
        return value

    def pick_bar(self, state):
        player = state["player"]
        act = state["context"].get("act", 1)
        size = player.get("deck_size", len(player.get("deck", [])))
        return self.p["pick_bar"] + self.p["pick_bar_growth"] * max(0, size - 12) + self.p["pick_bar_act"] * (act - 1)

    def card_reward(self, state, rng):
        cards = state.get("cards") or []
        context = state["context"]
        player = state["player"]
        size = player.get("deck_size", 0)
        counts = self.deck_counts(player)
        if self.explore and rng.random() < self.explore:
            choices = cards + ([None] if state.get("can_skip", True) else [])
            pick = rng.choice(choices)
            self.picks.append(("SKIP" if pick is None else base_name(pick), context.get("act"), context.get("floor"),
                               size, True))
            if pick is None:
                return action("skip_card_reward")
            return action("select_card_reward", card_index=pick["index"])
        best = max(cards, key=lambda c: self.pick_value(c, counts)) if cards else None
        if best is not None and (self.pick_value(best, counts) >= self.pick_bar(state) or not state.get("can_skip", True)):
            self.picks.append((base_name(best), context.get("act"), context.get("floor"), size, False))
            return action("select_card_reward", card_index=best["index"])
        self.picks.append(("SKIP", context.get("act"), context.get("floor"), size, False))
        return action("skip_card_reward")

    def removable(self, player):
        deck = player.get("deck", [])
        for kind in REMOVE_ORDER:
            for card in deck:
                if card.get("type") == kind or base_name(card) == kind:
                    return card
        worst = min(deck, key=self.value, default=None)
        return worst if worst is not None and self.value(worst) < self.p["remove_bar"] else None

    def shop(self, state, rng):
        player = state["player"]
        gold = player["gold"]
        visit = (state["context"].get("act"), state["context"].get("floor"))
        if visit != self.shop_visit:
            self.shop_visit, self.removed_here = visit, False
        counts = self.deck_counts(player)
        removal = state.get("card_removal_cost")
        if (removal and not self.removed_here and gold >= removal and self.removable(player) is not None):
            self.removed_here = True
            self.purpose = "remove"
            return action("remove_card")
        if self.p.get("shop_relic_first", 0) >= 0.5:
            first = [r for r in state.get("relics", []) if r.get("is_stocked") and r["cost"] <= gold
                     and RELIC_PRIOR.get(r["name"], 4.5) >= self.p.get("shop_relic_min", 4.5)]
            if first:
                relic = max(first, key=lambda r: (RELIC_PRIOR.get(r["name"], 4.5), -r["cost"]))
                self.purpose = "best"
                return action("buy_relic", relic_index=relic["index"])
        cards = [c for c in state.get("cards", []) if c.get("is_stocked") and c["cost"] <= gold]
        bar = max(self.p["shop_card_bar"], self.pick_bar(state))
        if self.p.get("shop_save_bar", 0) > 0:
            pending = [r["cost"] for r in state.get("relics", []) if r.get("is_stocked") and r["cost"] > gold
                       and RELIC_PRIOR.get(r["name"], 4.5) >= self.p.get("shop_relic_min", 4.5)]
            if pending and gold + self.p.get("shop_save_reach", 120) >= min(pending):
                bar = max(bar, self.p["shop_save_bar"])
        cards = [c for c in cards if self.pick_value(c, counts) >= bar]
        if cards:
            card = max(cards, key=lambda c: (self.pick_value(c, counts), -c["cost"]))
            return action("buy_card", card_index=card["index"])
        relics = [r for r in state.get("relics", []) if r.get("is_stocked")
                  and r["cost"] + self.p["relic_reserve"] <= gold]
        if relics:
            relic = max(relics, key=lambda r: (RELIC_PRIOR.get(r["name"], 4.5), -r["cost"]))
            self.purpose = "best"
            return action("buy_relic", relic_index=relic["index"])
        slots = 3 - len(player.get("potions") or [])
        potions = [p for p in state.get("potions", []) if p.get("is_stocked") and p["cost"] <= gold]
        if potions and slots > 0 and self.p["buy_potions"] >= 0.5:
            return action("buy_potion", potion_index=min(potions, key=lambda p: p["cost"])["index"])
        return action("leave_room")

    def card_select(self, state):
        cards = state.get("cards") or []
        low, high = state.get("min_select", 1), state.get("max_select", 1)
        purpose = self.purpose
        room = state["context"].get("room_type")
        if room == "RestSite":
            purpose = "upgrade"
        if purpose is None:
            purpose = "best"
        if purpose in ("remove", "worst"):
            ranked = sorted(cards, key=lambda c: (self.value(c), c.get("upgraded", False)))
            if purpose == "remove" and self.p.get("strike_first_removal", 0) >= 0.5:
                order = {"Strike": 0, "Defend": 1}
                ranked = sorted(cards, key=lambda c: (order.get(base_name(c), 2), c.get("upgraded", False),
                                                      self.value(c)))
            count = max(low, min(high, 1)) if purpose == "remove" else max(low, 0)
            if purpose == "worst" and low == 0 and high >= 1:
                count = sum(1 for c in ranked[:high] if self.value(c) <= 1.0)
        elif purpose == "upgrade":
            candidates = [c for c in cards if not c.get("upgraded")] or cards
            ranked = sorted(candidates, key=lambda c: -(self.value(c) + (3 if base_name(c) == "Bash" else 0)))
            count = max(low, min(high, 1))
        else:
            ranked = sorted(cards, key=lambda c: -self.value(c))
            count = max(low, min(high, 1))
        self.purpose = None
        if count == 0:
            return action("skip_select")
        return action("select_cards", indices=",".join(str(c["index"]) for c in ranked[:count]))

    # ----- map, rests and events -----
    def plan_path(self, state):
        """Pick the next node by looking at every path to the boss on the full map.

        Each room changes HP by an expected amount and gives an expected gain (cards,
        relics, gold, upgrades). A path is worth its gains plus how healthy it reaches the
        boss, with a large penalty for paths that are expected to run out of HP.
        """
        p = self.p
        player = state["player"]
        act = state["context"].get("act", 1)
        max_hp = max(1, player["max_hp"])
        nodes = {(n["col"], n["row"]): n for row in state["map"]["rows"] for n in row}
        scale = 1 + p["path_act_loss"] * (act - 1)
        loss = {"Monster": p["path_loss_monster"] * scale, "Elite": p["path_loss_elite"] * scale,
                "Unknown": 0.5 * p["path_loss_monster"] * scale}
        gain = {"Monster": p["path_gain_monster"], "Elite": p["path_gain_elite"],
                "Unknown": p["path_gain_unknown"], "Treasure": p["path_gain_treasure"],
                "Shop": p["path_gain_shop"] if player["gold"] >= p["shop_gold"] else 0.0}
        memo = {}

        def best(key, hp):
            hp = max(0.0, min(1.0, hp))
            memo_key = (key, round(hp * 20))
            if memo_key in memo:
                return memo[memo_key]
            node = nodes.get(key)
            kind = node["type"] if node else "Boss"
            value = gain.get(kind, 0.0)
            if kind == "RestSite":
                if hp < p["heal_fraction"]:
                    hp += 0.3
                    value += p["path_rest_heal"]
                else:
                    value += p["path_gain_smith"]
            hp -= loss.get(kind, 0.0)
            if hp <= 0.05:
                value -= p["path_death"]
            children = [(c["col"], c["row"]) for c in (node or {}).get("children", [])]
            if children:
                value += max(best(child, hp) for child in children)
            else:
                value += p["path_boss_hp"] * hp
            memo[memo_key] = value
            return value

        start = player["hp"] / max_hp
        return max(state["choices"], key=lambda c: best((c["col"], c["row"]), start))

    def map_select(self, state, rng):
        player = state["player"]
        if state.get("map") and self.p["path_planning"] >= 0.5:
            try:
                node = self.plan_path(state)
                return action("select_map_node", col=node["col"], row=node["row"])
            except (KeyError, TypeError, ValueError, RecursionError):
                pass
        p = self.p
        healthy = player["hp"] >= p["elite_hp_fraction"] * player["max_hp"]
        priority = {"RestSite": p["map_rest"], "Treasure": p["map_treasure"],
                    "Shop": p["map_shop"] if player["gold"] >= p["shop_gold"] else 0,
                    "Monster": p["map_monster"], "Unknown": p["map_unknown"],
                    "Elite": p["map_elite"] + (p["elite_bonus"] if healthy else 0)}
        if p["route_scorer"] >= 0.5 and state.get("map"):
            try:
                choice = self.route_choice(state)
                if choice is not None:
                    return action("select_map_node", col=choice["col"], row=choice["row"])
            except Exception:
                pass
        if p.get("map_elite_a1") is not None and state["context"].get("act", 1) == 1:
            priority["Elite"] = p["map_elite_a1"]
        avoid = p["avoid_elites"] >= 0.5 and state["context"].get("act", 1) >= p["avoid_from_act"]
        self._elite_ok = self.elite_ready(state) if avoid and p["elite_ready_T"] > 0 else False
        if self._elite_ok:
            priority["Elite"] = p["elite_ready_priority"]
        ahead = self.elite_free_paths(state) if avoid and state.get("map") else {}
        node = max(state["choices"], key=lambda row: (priority.get(row["type"], 0) + ahead.get((row["col"], row["row"]), 0),
                                                      rng.random()))
        return action("select_map_node", col=node["col"], row=node["row"])

    def room_costs(self, state):
        """(death chance, HP lost if surviving) for a hallway and an elite fight this act, from the matchup model."""
        p = self.p
        if p["route_use_model"] < 0.5:
            return {"Monster": (0.01, p["route_const_loss"]), "Elite": (0.08, 2.2 * p["route_const_loss"])}
        import matchup
        from features import snapshot
        model = matchup.load()
        act = str(state["context"].get("act", 1))
        snap = snapshot(state)
        out = {}
        for room in ("Monster", "Elite"):
            pool = (model.pools.get(act) or {}).get(room) if model else None
            if not pool:
                out[room] = (0.02, p["route_const_loss"] * (2 if room == "Elite" else 1))
                continue
            X = np.stack([matchup.encode(snap, e, hp, room) for e, hp, _ in pool])
            d, lost = model.predict(X)
            w = np.asarray([f for _, _, f in pool])
            out[room] = (float(np.dot(w, d) / w.sum()), float(np.dot(w, lost) / w.sum()))
        return out

    def route_choice(self, state):
        """Best route from the current fork to the next rest site or the end of the map; returns the first node to enter."""
        p = self.p
        nodes = {(n["col"], n["row"]): n for row in state["map"]["rows"] for n in row}
        player = state["player"]
        costs = self.room_costs(state)
        value = {"RestSite": p["route_v_rest"], "Shop": p["route_v_shop"] if player["gold"] >= p["shop_gold"] else 0.0,
                 "Treasure": p["route_v_treasure"], "Elite": p["route_v_elite"], "Monster": p["route_v_monster"],
                 "Unknown": p["route_v_unknown"]}
        max_hp = max(1, player["max_hp"])
        floor_hp = 0.3 * max_hp
        best = {}                                    # first-node key -> (score, death)

        def walk(key, hp, alive, total, first, depth):
            node = nodes.get(key)
            if node is None:
                return
            kind = node["type"]
            v = value.get(kind, 0.0)
            death, lost = 0.0, 0.0
            if kind in ("Monster", "Elite"):
                death, lost = costs[kind]
            elif kind == "Unknown":
                d, l = costs["Monster"]
                death, lost = 0.3 * d, 0.3 * l
            if kind == "RestSite":
                hp = min(max_hp, hp + 0.3 * max_hp) if hp < 0.7 * max_hp else hp
            hp_next = hp - (1 - death) * lost
            alive_next = alive * (1 - death)
            risk = 60.0 * (1 - alive_next) + (10.0 * max(0.0, floor_hp - hp_next) / max_hp * 5 if hp_next < floor_hp else 0.0)
            total_next = total + v - (1 - death) * lost
            children = [(c["col"], c["row"]) for c in node.get("children", [])]
            if kind == "RestSite" or not children or depth >= 8:
                score = total_next - p["route_risk"] * risk + 0.5 * hp_next
                cur = best.get(first)
                if cur is None or score > cur[0]:
                    best[first] = (score, 1 - alive_next)
                return
            for child in children:
                walk(child, hp_next, alive_next, total_next, first, depth + 1)

        for c in state["choices"]:
            key = (c["col"], c["row"])
            walk(key, float(player["hp"]), 1.0, 0.0, key, 0)
        if not best:
            return None
        safe = {k: v for k, v in best.items() if v[1] <= p["route_D"]} or best
        if len(safe) < len(best) and len(safe) == len(best):
            safe = best
        key = max(safe, key=lambda k: safe[k][0] if safe is best else safe[k][0])
        if best and not any(v[1] <= p["route_D"] for v in best.values()):
            key = min(best, key=lambda k: best[k][1])
        return {"col": key[0], "row": key[1]}

    def elite_ready(self, state):
        """Matchup-model readiness: mean death chance against this act's elite pool is under T and HP is over the floor."""
        p = self.p
        player = state["player"]
        if player["hp"] < p["elite_ready_floor"] * player["max_hp"]:
            return False
        try:
            import matchup
            from features import snapshot
            model = matchup.load()
            pool = (model.pools.get(str(state["context"].get("act", 1))) or {}).get("Elite") if model else None
            if not pool:
                return False
            snap = snapshot(state)
            X = [matchup.encode(snap, enemies, enemy_hp, "Elite") for enemies, enemy_hp, _ in pool]
            death, _loss = model.predict(np.stack(X))
            weights = np.asarray([freq for _, _, freq in pool])
            self.last_elite_death = float(np.dot(weights, death) / weights.sum())
            if p.get("elite_ready_hp_after", 0) > 0:
                # E1h: Act 1 only; fight when HP after the mean HP loss (deaths count as full loss) stays above the fraction of max HP.
                if state["context"].get("act", 1) != 1:
                    return False
                loss = float(np.dot(weights, np.where(death > 0.5, player["hp"], _loss)) / weights.sum())
                if p.get("elite_ready_fixed_loss", 0) > 0:
                    loss = float(p["elite_ready_fixed_loss"])
                self.last_elite_loss = loss
                return player["hp"] - loss > p["elite_ready_hp_after"] * player["max_hp"]
            if os.environ.get("ELITE_LOG"):
                with open(os.environ["ELITE_LOG"], "a") as fh:
                    fh.write(f"{state['context'].get('act')} {player['hp'] / player['max_hp']:.2f} {self.last_elite_death:.4f}\n")
            return self.last_elite_death <= p["elite_ready_T"]
        except Exception:
            return False

    def elite_free_paths(self, state):
        """Best remaining-path value from each choice: elites cost, ? rooms and shops gain."""
        p = self.p
        try:
            nodes = {(n["col"], n["row"]): n for row in state["map"]["rows"] for n in row}
        except (KeyError, TypeError):
            return {}
        gold = (state.get("player") or {}).get("gold", 0)
        elite_cost = 0.0 if getattr(self, "_elite_ok", False) else p["avoid_elite_cost"]
        worth = {"Elite": -elite_cost, "Unknown": p["avoid_unknown_gain"],
                 "Shop": p["avoid_shop_gain"] * min(2.0, gold / 100)}
        memo = {}

        def best(key):
            if key in memo:
                return memo[key]
            node = nodes.get(key)
            if node is None:
                return 0.0
            children = [(c["col"], c["row"]) for c in node.get("children", [])]
            memo[key] = worth.get(node["type"], 0.0) + (max(map(best, children)) if children else 0.0)
            return memo[key]

        out = {}
        for c in state["choices"]:
            key = (c["col"], c["row"])
            # The choice's own room is already scored by the greedy priority; add only elites there.
            own = -elite_cost if c["type"] == "Elite" else 0.0
            out[key] = best(key) - worth.get(c["type"], 0.0) + own
        return out

    def rest(self, state):
        player = state["player"]
        boss_next = state["context"].get("floor", 0) >= 15
        line = self.p["boss_heal_fraction"] if boss_next else self.p["heal_fraction"]
        desired = "HEAL" if player["hp"] < line * player["max_hp"] else "SMITH"
        options = [o for o in state["options"] if o.get("is_enabled", True) and not o.get("is_locked")]
        for option in options:
            if (option.get("option_id") or "").upper() == desired:
                self.purpose = "upgrade"
                return action("choose_option", option_index=option["index"])
        if options:
            return action("choose_option", option_index=options[0]["index"])
        return action("proceed")

    def event(self, state, rng):
        player = state["player"]
        options = [o for o in state.get("options", []) if not o.get("is_locked") and o.get("is_enabled", True)]
        if not options:
            return action("leave_room")
        if state.get("event_name") == "Neow":
            ranked = {"Neow's Talisman": 5, "Small Capsule": 4, "Pomander": 4, "Lead Paperweight": 3,
                      "Stone Humidifier": 2, "Lost Coffer": -4}
            if self.p.get("ancient_prior", 0) >= 0.5:
                choice = max(options, key=lambda o: ranked.get(o.get("title"), RELIC_PRIOR.get(o.get("title"), 4.5) - 4.5))
            else:
                choice = max(options, key=lambda o: ranked.get(o.get("title"), 0))
            return action("choose_option", option_index=choice["index"])

        def score(option):
            text = f"{option.get('title', '')} {option.get('description') or ''}".lower()
            value = 0.0
            if re.search(r"remove", text):
                value += 3
            if "upgrade" in text:
                value += 2
            if "relic" in text:
                value += 2.5
            if "max hp" in text and "lose" not in text:
                value += 2
            if "heal" in text:
                value += 1 + 2 * (player["hp"] < 0.5 * player["max_hp"])
            if "curse" in text:
                value -= 4
            if "lose" in text and "hp" in text:
                value -= 1.5 if player["hp"] > 0.6 * player["max_hp"] else 4
            if "gold" in text and "lose" not in text:
                value += 1
            if any(word in text for word in ("leave", "ignore", "skip")):
                value += 0.2
            return value

        choice = max(options, key=score)
        text = f"{choice.get('title', '')} {choice.get('description') or ''}".lower()
        self.purpose = ("remove" if "remove" in text else "upgrade" if "upgrade" in text
                        else "worst" if "transform" in text else "best")
        return action("choose_option", option_index=choice["index"])

    def decide(self, state, rng):
        decision = state["decision"]
        if decision == "combat_play":
            return self.combat(state, rng)
        if decision == "card_reward" and state.get("cards"):
            return self.card_reward(state, rng)
        if decision == "card_select":
            return self.card_select(state)
        if decision == "shop":
            return self.shop(state, rng)
        if decision == "map_select" and state.get("choices"):
            return self.map_select(state, rng)
        if decision == "rest_site":
            return self.rest(state)
        if decision == "event_choice":
            return self.event(state, rng)
        if decision == "bundle_select":
            return action("select_bundle", bundle_index=0)
        if decision == "card_reward":
            return action("skip_card_reward")
        return action("proceed")
