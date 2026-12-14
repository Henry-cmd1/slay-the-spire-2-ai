"""Estimate full-turn outcomes from visible cards and enemy intents."""
from dataclasses import dataclass, replace

from full_run import action, damage
from train_boss import incoming_damage, reward_value, strategy

POWER_VALUE = {"Inflame": 9, "Demon Form": 19, "Cruelty": 7, "Rupture": 4,
               "Feel No Pain": 6, "Dark Embrace": 5}
# Extra powers valued by the full-game agent (v5). v3/v4 ignore these.
EXTRA_POWER_VALUE = {
    "Pyre": 14, "Barricade": 6, "Juggernaut": 8, "Crimson Mantle": 10, "Eternal Armor": 12, "Stone Armor": 7,
    "Aggression": 8, "Mayhem": 8, "Calamity": 8, "Rolling Boulder": 12, "Prep Time": 7, "Prowess": 7,
    "Inferno": 5, "Unmovable": 6, "Stampede": 6, "Juggling": 4, "Vicious": 3, "Hellraiser": 4, "Nostalgia": 2,
    "Automation": 6, "Friendship": 8, "Stratagem": 3, "Fasten": 4, "Panache": 5, "Void Form": 10,
}
ESTIMATE_SCALE = 7.0

# Tunable weights. The defaults reproduce turn planner v3 exactly; the v4 tuner
# (simulator/train_tuner.py) searches over these values.
DEFAULTS = {
    # Turn search scoring
    "damage_weight": 0.80, "kill_bonus": 6.0, "risk": 1.2, "risk_low_hp": 1.85, "low_hp_line": 35,
    "vulnerable_bonus": 1.2, "draw_value": 1.4, "power_scale": 1.0, "progress_weight": 0.20,
    # Map routing priorities
    "map_rest": 8.0, "map_treasure": 6.0, "map_shop": 6.0, "map_monster": 4.0, "map_unknown": 1.0,
    "map_elite": -4.0, "shop_gold": 145,
    # Card rewards and rest sites
    "reward_early": 8.0, "reward_late": 16.0, "reward_deck_cut": 13, "rest_heal_missing": 14,
}


@dataclass(frozen=True)
class Turn:
    energy: int
    block: int
    health: tuple
    shields: tuple
    vulnerable: tuple
    weak: tuple
    used: frozenset
    bonus: float = 0.0
    self_loss: int = 0


def fight_outcome(turn, start, enemies, hp, p):
    """Full-game scoring: HP lost this turn plus the HP the rest of the fight should cost.

    Remaining fight length is the enemies' remaining HP over our expected damage per
    turn; every turn costs the surviving enemies' expected hits, less what we block.
    """
    loss_now = turn.self_loss
    health = turn.health
    minion = [any(x.get("name") == "Minion" for x in e.get("powers") or []) for e in enemies]
    aware = p.get("minion_aware", 0) >= 0.5 and any(minion) and not all(minion)
    if aware and not any(h > 0 for h, m in zip(health, minion) if not m):
        # Minions leave combat with their leader, so killing the leader kills them all.
        health = tuple(0 if m else h for h, m in zip(health, minion))
    incoming = 0
    threat = 0.0
    for i, enemy in enumerate(enemies):
        if health[i] <= 0:
            continue
        hit = incoming_damage(enemy) * (0.75 if turn.weak[i] else 1)
        incoming += int(hit)
        threat += p["intent_weight"] * hit + (1 - p["intent_weight"]) * p["typical_hit"]
    loss_now += max(0, incoming - turn.block)
    # The fight ends when the leaders die; minion HP does not need to be chewed through.
    remaining = sum(h + s for h, s, m in zip(health, turn.shields, minion) if h > 0 and not (aware and m))
    turns_left = remaining / max(4.0, p["dpt"])
    future = turns_left * threat * (1 - p["future_block"])
    lethal = 100 if loss_now >= hp else 0
    kills = sum((p.get("minion_kill", 0.3) if aware and m else 1.0)
                for initial, final, m in zip(start.health, health, minion) if final <= 0 < initial)
    return (-p["risk"] * loss_now - p["future_weight"] * future - lethal
            + p["kill_bonus"] * kills + turn.bonus)


def learned_outcome(turn, start, enemies, hp, p, model):
    """v7: the rest-of-fight HP cost comes from the learned combat model."""
    import combat_model
    x = combat_model.features(turn, p["_state"], p)
    unblocked = x[combat_model.NAMES.index("unblocked")] * 20
    # A won fight costs nothing more; otherwise at least this turn's unblocked damage.
    cost = 0.0 if not any(h > 0 for h in turn.health) else max(unblocked, model(x))
    lethal = 100 if turn.self_loss + unblocked >= hp else 0
    kills = sum(final <= 0 < initial for initial, final in zip(start.health, turn.health))
    return -p["cm_weight"] * cost - lethal + p["cm_kill"] * p["kill_bonus"] * kills + turn.bonus


def outcome(turn, start, enemies, hp, p=DEFAULTS):
    if p.get("_combat_model") is not None:
        learned = learned_outcome(turn, start, enemies, hp, p, p["_combat_model"])
        blend = p.get("cm_blend", 1.0)
        if blend >= 1:
            return learned
        return blend * learned + (1 - blend) * fight_outcome(turn, start, enemies, hp, p)
    if p.get("fight_model"):
        return fight_outcome(turn, start, enemies, hp, p)
    incoming = sum(int(incoming_damage(enemy) * (0.75 if turn.weak[i] else 1))
                   for i, enemy in enumerate(enemies) if turn.health[i] > 0)
    loss = turn.self_loss + max(0, incoming - turn.block)
    removed = sum(initial - final for initial, final in zip(start.health, turn.health))
    kills = sum(final <= 0 for final in turn.health)
    lethal = 100 if loss >= hp else 0
    risk = p["risk_low_hp"] if hp <= p["low_hp_line"] else p["risk"]
    return p["damage_weight"] * removed + p["kill_bonus"] * kills - risk * loss - lethal + turn.bonus


def advance(turn, card, target, enemies, p=DEFAULTS):
    if card["index"] in turn.used or card["cost"] > turn.energy:
        return None
    if target is not None and turn.health[target] <= 0:
        return None
    stats = card.get("stats") or {}
    health, shields = list(turn.health), list(turn.shields)
    vulnerable, weak = list(turn.vulnerable), list(turn.weak)
    name = card["name"].rstrip("+")
    xcost = name == "Whirlwind"
    if xcost and turn.energy < 1:
        return None
    kind = card.get("target_type")
    if kind == "AllEnemies":
        hits = range(len(enemies))
    elif target is not None:
        hits = (target,)
    elif kind == "RandomEnemy":
        alive = [i for i, current in enumerate(health) if current > 0]
        hits = alive if len(alive) == 1 else ()
    else:
        hits = ()
    for i in hits:
        if health[i] <= 0:
            continue
        hit = damage(card, enemies[i])
        if xcost:
            repeat = max(1, stats.get("repeat", 1))
            hit = hit * turn.energy // repeat if repeat > 1 else stats.get("damage", hit) * turn.energy
        if vulnerable[i] and not any(p.get("name") == "Vulnerable" for p in enemies[i].get("powers") or []):
            hit = int(1.5 * hit)
        health[i] = max(0, health[i] - max(0, hit - shields[i]))
        shields[i] = max(0, shields[i] - hit)
        vulnerable[i] |= bool(stats.get("vulnerablepower"))
        weak[i] |= bool(stats.get("weakpower"))
    if card.get("type") == "Power" and "power_default" in p:
        # Powers pay off every turn, so they are worth more in long fights.
        worth = POWER_VALUE.get(name) or EXTRA_POWER_VALUE.get(name) or p["power_default"]
        length = max(0.3, min(3.0, sum(turn.health) / 60)) ** p.get("power_length", 1.0)
        bonus = turn.bonus + p["power_scale"] * worth * length
    else:
        bonus = turn.bonus + p["power_scale"] * POWER_VALUE.get(name, 0)
    bonus += min(3, stats.get("cards", 0)) * p["draw_value"]
    if any(health):
        bonus += p["vulnerable_bonus"] * sum(flag and hp > 0 and not old for flag, hp, old in zip(vulnerable, health, turn.vulnerable))
    return replace(turn, energy=0 if xcost else turn.energy - max(0, card["cost"]),
                   block=turn.block + stats.get("block", 0), health=tuple(health), shields=tuple(shields),
                   vulnerable=tuple(vulnerable), weak=tuple(weak), used=turn.used | {card["index"]},
                   bonus=bonus, self_loss=turn.self_loss + stats.get("hploss", 0))


def rank_turn(state, actions, p=DEFAULTS):
    """Compare best reachable turn outcomes for each currently legal first play."""
    enemies = state["enemies"]
    player = state["player"]
    indices = {enemy["index"]: i for i, enemy in enumerate(enemies)}
    hand = {card["index"]: card for card in state["hand"]}
    start = Turn(state["energy"], player["block"], tuple(e["hp"] for e in enemies),
                 tuple(e["block"] for e in enemies), (False,) * len(enemies),
                 (False,) * len(enemies), frozenset())
    if p.get("combat_model", 0) >= 0.5:
        import combat_model
        model = combat_model.load(combat_model.model_path())
        if model is not None:
            p = {**p, "_state": state, "_combat_model": model}
    initial = outcome(start, start, enemies, player["hp"], p)
    scores = []
    for request in actions:
        kind, args = request["action"], request["args"]
        if kind == "use_potion":
            scores.append(None)
            continue
        if kind == "end_turn":
            scores.append(initial)
            continue
        card = hand[args["card_index"]]
        first = advance(start, card, indices.get(args.get("target_index")), enemies, p)
        if first is None:
            scores.append(initial - 30)
            continue
        score = outcome(first, start, enemies, player["hp"], p)
        beam = [first]
        seen = {first}
        for _ in range(4):
            expanded = []
            for candidate in beam:
                if not any(candidate.health):
                    continue
                for other in actions:
                    other_args = other["args"]
                    if other["action"] != "play_card":
                        continue
                    changed = advance(candidate, hand[other_args["card_index"]],
                                      indices.get(other_args.get("target_index")), enemies, p)
                    if changed is not None and changed not in seen:
                        seen.add(changed)
                        value = outcome(changed, start, enemies, player["hp"], p)
                        expanded.append((value, changed))
                        score = max(score, value)
            if not expanded:
                break
            beam = [state for _, state in sorted(expanded, key=lambda pair: pair[0], reverse=True)[:10]]
        # Prefer progress now when different moves can lead to the same end-of-turn plan.
        scores.append(score + p["progress_weight"] * (outcome(first, start, enemies, player["hp"], p) - initial))
    peak = max(value for value in scores if value is not None)
    worst = min(value for value in scores if value is not None)
    return [0.6 if value is None and (peak < initial + 12 or worst <= -65)
            else -1.5 if value is None
            else max(-12, (value - peak) / ESTIMATE_SCALE) for value in scores]


def outside_combat(state, rng, p=DEFAULTS):
    player = state["player"]
    decision = state["decision"]
    if decision == "map_select" and state.get("choices"):
        priority = {"RestSite": p["map_rest"], "Treasure": p["map_treasure"],
                    "Shop": p["map_shop"] if player["gold"] >= p["shop_gold"] else 0,
                    "Monster": p["map_monster"], "Unknown": p["map_unknown"], "Elite": p["map_elite"]}
        choice = max(state["choices"], key=lambda row: (priority.get(row["type"], 0), rng.random()))
        return action("select_map_node", col=choice["col"], row=choice["row"])
    if decision == "event_choice" and state.get("event_name") == "Neow":
        high_value = {"Neow's Talisman": 5, "Small Capsule": 4, "Pomander": 4, "Lead Paperweight": 3,
                      "Stone Humidifier": 2, "Lost Coffer": -4}
        options = [o for o in state["options"] if not o.get("is_locked")]
        if options:
            choice = max(options, key=lambda option: high_value.get(option.get("title"), 0))
            return action("choose_option", option_index=choice["index"])
    if decision == "shop":
        gold = player["gold"]
        cards = [c for c in state.get("cards", []) if c.get("is_stocked") and c["cost"] <= gold
                 and player.get("deck_size", 0) < 16 and reward_value(c) >= 16]
        if cards:
            return action("buy_card", card_index=max(cards, key=reward_value)["index"])
        # Relic purchases crash the current headless build, so they are skipped.
    if decision == "card_reward" and state.get("cards"):
        card = max(state["cards"], key=reward_value)
        bar = p["reward_early"] if player.get("deck_size", 0) <= p["reward_deck_cut"] else p["reward_late"]
        if reward_value(card) >= bar or not state.get("can_skip", True):
            return action("select_card_reward", card_index=card["index"])
        return action("skip_card_reward")
    if decision == "rest_site":
        desired = "HEAL" if player["hp"] <= player["max_hp"] - p["rest_heal_missing"] else "SMITH"
        for option in state["options"]:
            if option.get("is_enabled", True) and option.get("option_id", "").upper() == desired:
                return action("choose_option", option_index=option["index"])
    return strategy(7, state, rng)
