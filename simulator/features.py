"""State features for the v6 value model.

A run state is described by what matters for the rest of the run: the deck (each
card name, counted, with upgrades counted separately), relics, HP, gold, potions,
where in the game we are, and which boss waits at the end of the act. Features are
sparse {name: value} dictionaries, so a new card or relic only adds a new column.
"""


def card_name(card):
    return (card.get("name") or "").rstrip("+")


def is_upgraded(card):
    return bool(card.get("upgraded")) or (card.get("name") or "").endswith("+")


def snapshot(state):
    """The compact part of a decision state that the value model reads."""
    player = state.get("player") or {}
    context = state.get("context") or {}
    deck = [[card_name(c), int(is_upgraded(c)), c.get("type") or "", c.get("cost", 1)]
            for c in player.get("deck") or []]
    return {"act": context.get("act", 1), "floor": context.get("floor", 0),
            "boss": (context.get("boss") or {}).get("id", ""),
            "hp": player.get("hp", 0), "max_hp": player.get("max_hp", 80), "gold": player.get("gold", 0),
            "potions": len(player.get("potions") or []),
            "relics": sorted(r.get("name", "") for r in player.get("relics") or []),
            "deck": deck}


def encode(snap):
    """Sparse features of a snapshot."""
    features = {}
    deck = snap["deck"]
    size = max(1, len(deck))
    kinds = {"Attack": 0, "Skill": 0, "Power": 0, "Curse": 0, "Status": 0}
    for name, upgraded, kind, cost in deck:
        key = "c:" + name
        features[key] = features.get(key, 0.0) + 1.0
        if upgraded:
            key = "u:" + name
            features[key] = features.get(key, 0.0) + 1.0
        if kind in kinds:
            kinds[kind] += 1
    for kind, count in kinds.items():
        features["share:" + kind] = count / size
    for relic in snap["relics"]:
        features["r:" + relic] = 1.0
    act, floor = snap["act"], snap["floor"] or 0
    max_hp = max(1, snap["max_hp"])
    features.update({
        "bias": 1.0, "hp_frac": snap["hp"] / max_hp, "max_hp": max_hp / 80, "hp": snap["hp"] / 80,
        "gold": min(snap["gold"], 600) / 300, "potions": snap["potions"] / 3, "deck_size": len(deck) / 20,
        "act:" + str(act): 1.0, "floor": floor / 17, "progress": ((act - 1) * 17 + floor) / 51,
        "boss:" + snap["boss"]: 1.0,
    })
    return features


# ---- edits used to score a decision before taking it ----

def with_card(snap, card, gold_cost=0):
    out = dict(snap)
    out["deck"] = snap["deck"] + [[card_name(card), int(is_upgraded(card)), card.get("type") or "",
                                   card.get("card_cost", card.get("cost", 1))]]
    out["gold"] = snap["gold"] - gold_cost
    return out


def without_card(snap, name, upgraded, gold_cost=0):
    out = dict(snap)
    deck = list(snap["deck"])
    for i, entry in enumerate(deck):
        if entry[0] == name and entry[1] == upgraded:
            del deck[i]
            break
    out["deck"] = deck
    out["gold"] = snap["gold"] - gold_cost
    return out


def upgraded_card(snap, name):
    out = dict(snap)
    deck = [list(e) for e in snap["deck"]]
    for entry in deck:
        if entry[0] == name and not entry[1]:
            entry[1] = 1
            break
    out["deck"] = deck
    return out


def with_relic(snap, name, gold_cost=0):
    out = dict(snap)
    out["relics"] = sorted(snap["relics"] + [name])
    out["gold"] = snap["gold"] - gold_cost
    return out


def with_hp(snap, hp):
    out = dict(snap)
    out["hp"] = min(snap["max_hp"], hp)
    return out
