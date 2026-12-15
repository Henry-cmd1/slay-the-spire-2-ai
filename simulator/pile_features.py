"""v10 draw-pile model (docs/PLAN.md, plateau step 6).

The engine reports only the sizes of the draw and discard piles. The cards in them are tracked here
from the fight start (draw = deck minus the opening hand) and the plays made: a played card goes to the
discard, the hand is discarded at end of turn, exhausts are inferred from the discard count. Draw ORDER
is never used: only which cards could be drawn, hypergeometrically.

    tracker = PileTracker(); tracker.observe(state, last_action); tracker.features(state)
"""
import math
from collections import Counter

import numpy as np

import combat_v8

PILE_B = combat_v8.HAND_B
PILE_DIM = PILE_B + 6 + 4   # p_in_next_hand by name bucket, draw/discard type shares, scalars


def _names(cards):
    return [combat_v8.base(c.get("name") if isinstance(c, dict) else c) for c in cards]


class PileTracker:
    def __init__(self):
        self.reset()

    def reset(self):
        self.discard = []          # estimated names in the discard pile
        self.exhausted = 0
        self.last_round = 0
        self.last_hand = []        # names of the hand at the previous observation
        self.deck = []

    def observe(self, state, last_action=None):
        """Call once per decision, before features(); last_action is the action that led to this state."""
        deck = _names(state["player"].get("deck") or [])
        hand = _names(state.get("hand") or [])
        draw_n = state.get("draw_pile_count") or 0
        disc_n = state.get("discard_pile_count") or 0
        rnd = state.get("round") or 1
        fresh = rnd == 1 and disc_n == 0 and draw_n + len(hand) == len(deck) and not self.last_hand
        if rnd < self.last_round or fresh:
            self.reset()
        self.deck = deck
        if last_action and self.last_hand is not None:
            kind = last_action.get("action")
            if kind == "play_card" and self._prev_hand_by_index:
                card = self._prev_hand_by_index.get((last_action.get("args") or {}).get("card_index"))
                if card:
                    self.discard.append(card)
            elif kind == "end_turn":
                self.discard.extend(self.last_hand_rest)
        # reconcile with the real count: extra estimated discards were exhausted (newest first)
        while len(self.discard) > disc_n and self.discard:
            self.discard.pop()
            self.exhausted += 1
        if rnd > self.last_round and disc_n < len(self.discard):
            self.discard = self.discard[:disc_n]
        # a reshuffle emptied the discard: the real count is smaller than our estimate and handled above;
        # if the real count is larger (created cards), pad with unknown
        self.last_round = rnd
        self.last_hand = hand
        self._prev_hand_by_index = {c.get("index"): combat_v8.base(c.get("name")) for c in state.get("hand") or []}
        self.last_hand_rest = list(hand)

    _prev_hand_by_index = None
    last_hand_rest = ()

    def pools(self, state):
        """Estimated multiset of the draw pile and of the discard pile."""
        hand = Counter(_names(state.get("hand") or []))
        deck = Counter(self.deck or _names(state["player"].get("deck") or []))
        discard = Counter(self.discard)
        draw = deck - hand - discard
        draw_n = state.get("draw_pile_count") or 0
        # created or exhausted cards make the estimate drift: scale to the real draw size
        total = sum(draw.values())
        return draw, discard, draw_n, total

    def features(self, state, draws=5):
        draw, discard, draw_n, total = self.pools(state)
        disc_n = state.get("discard_pile_count") or 0
        out = np.zeros(PILE_DIM, dtype=np.float32)
        # cards that can be drawn next turn: the draw pile; if it is shorter than the draw, the whole draw pile
        # comes first and the rest is drawn from the reshuffled discard
        shortfall = max(0, draws - draw_n)
        reshuffle = shortfall > 0 and disc_n > 0
        n_draw = max(1, sum(draw.values()))
        for name, k in draw.items():
            kk = k * draw_n / n_draw          # scale the estimate to the real pile size
            if reshuffle:
                out[combat_v8.bucket(name, PILE_B)] += 1.0
            else:
                out[combat_v8.bucket(name, PILE_B)] += next_hand_probability({name: kk}, draw_n, draws, name)
        if reshuffle:
            n_disc = max(1, sum(discard.values()))
            for name, k in discard.items():
                kk = k * disc_n / n_disc
                out[combat_v8.bucket(name, PILE_B)] += next_hand_probability({name: kk}, disc_n, shortfall, name)
        types = {"Attack": 0, "Skill": 1, "Power": 2}
        by_type = {}
        for c in state["player"].get("deck") or []:
            by_type[combat_v8.base(c.get("name"))] = c.get("type")
        for pile, row in ((draw, 0), (discard, 3)):
            n = max(1, sum(pile.values()))
            for name, k in pile.items():
                t = types.get(by_type.get(name))
                if t is not None:
                    out[PILE_B + row + t] += k / n
        o = PILE_B + 6
        out[o:o + 4] = [draw_n / 20, disc_n / 20, 1.0 if reshuffle else 0.0, self.exhausted / 5]
        return out


def next_hand_probability(draw_counts, draw_n, draws, name):
    """Exact chance that a named card is in a hand drawn from a pile of draw_n cards that holds draw_counts[name]."""
    k = int(round(draw_counts.get(name, 0)))
    if k <= 0 or draw_n <= 0:
        return 0.0
    draws = min(draws, draw_n)
    if k >= draw_n or draw_n - k < draws:
        return 1.0
    return 1.0 - math.comb(draw_n - k, draws) / math.comb(draw_n, draws)
