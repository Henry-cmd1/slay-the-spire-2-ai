"""v11 student: an entity transformer over the combat state with a pointer scorer over the legal actions.

Tokens: one player token (hp, block, energy, powers, deck histogram, pile features), up to 12 hand cards, up to 5
enemies. Actions score as (card token + target-enemy token + kind embedding) -> MLP -> logit; end_turn uses the
player token. Value head on the player token. Config-driven, pure PyTorch, no machine paths (portability.md).

    python simulator/student_net.py --test      # params, forward/backward fp16, samples per second
"""
import argparse
import time

import numpy as np

import combat_v8
import pile_features

HAND, ENEMIES, MAX_ACTIONS = 12, 5, 48
CARD_F = 5 + 4          # type one-hot(5) + cost, damage, block, can_play
ENEMY_F = 6 + len(combat_v8.INTENTS) + combat_v8.EPOW_B
PLAYER_F = 11 + combat_v8.PPOW_B + combat_v8.DECK_B + pile_features.PILE_DIM
NAME_B = 1024


def featurize(s):
    """compact state (with 'pl') -> arrays; one decision. Returns dict of numpy arrays."""
    card_id = np.zeros(HAND, dtype=np.int64)
    card_x = np.zeros((HAND, CARD_F), dtype=np.float32)
    card_mask = np.zeros(HAND, dtype=bool)
    card_index = {}
    for k, c in enumerate(s["hand"][:HAND]):
        name, cost, ctype, _tt, dmg, block, can_play, index, _bt = c
        card_id[k] = 1 + combat_v8.bucket(combat_v8.base(name), NAME_B - 1)
        if ctype in combat_v8.CARD_TYPES:
            card_x[k, combat_v8.CARD_TYPES.index(ctype)] = 1
        card_x[k, 5:] = [(cost if isinstance(cost, (int, float)) else 1) / 3, dmg / 20, block / 20, float(can_play)]
        card_mask[k] = True
        card_index[index] = k
    en_id = np.zeros(ENEMIES, dtype=np.int64)
    en_x = np.zeros((ENEMIES, ENEMY_F), dtype=np.float32)
    en_mask = np.zeros(ENEMIES, dtype=bool)
    en_index = {}
    for k, e in enumerate(s["en"][:ENEMIES]):
        name, hp, mhp, block, dmg, intents, powers, index = e
        en_id[k] = 1 + combat_v8.bucket(name, NAME_B - 1)
        en_x[k, :6] = [hp > 0, hp / 100, mhp / 100, block / 20, dmg / 20 if hp > 0 else 0, len(intents) / 3]
        for t in intents:
            if t in combat_v8.INTENTS:
                en_x[k, 6 + combat_v8.INTENTS.index(t)] = 1
        for pname, amount in powers:
            en_x[k, 6 + len(combat_v8.INTENTS) + combat_v8.bucket(pname, combat_v8.EPOW_B)] += amount / 5
        en_mask[k] = hp > 0
        en_index[index] = k
    hp, max_hp, block, energy, max_energy, draw, discard, rnd, act, room, potions = s["p"]
    p = np.zeros(PLAYER_F, dtype=np.float32)
    p[:11] = [hp / 50, max_hp / 80, block / 20, energy / 3, max_energy / 3, draw / 10, discard / 10,
              min(rnd, 15) / 5, act / 2, room / 2, potions / 2]
    for name, amount in s["pp"]:
        p[11 + combat_v8.bucket(name, combat_v8.PPOW_B)] += amount / 5
    for name in s["deck"]:
        p[11 + combat_v8.PPOW_B + combat_v8.bucket(combat_v8.base(name), combat_v8.DECK_B)] += 0.25
    pl = s.get("pl")
    if pl:
        p[-pile_features.PILE_DIM:] = pl
    return {"card_id": card_id, "card_x": card_x, "card_mask": card_mask, "en_id": en_id, "en_x": en_x,
            "en_mask": en_mask, "player": p, "card_index": card_index, "en_index": en_index}


def actions_to_arrays(f, actions):
    """compact actions -> (kind, card slot, enemy slot, mask) padded to MAX_ACTIONS; kind 0 play, 1 end turn."""
    kind = np.zeros(MAX_ACTIONS, dtype=np.int64)
    card = np.zeros(MAX_ACTIONS, dtype=np.int64)
    enemy = np.full(MAX_ACTIONS, ENEMIES, dtype=np.int64)    # slot ENEMIES = no target
    mask = np.zeros(MAX_ACTIONS, dtype=bool)
    for i, (k, ci, ti) in enumerate(actions[:MAX_ACTIONS]):
        if k == 1:
            kind[i] = 1
        else:
            card[i] = f["card_index"].get(ci, 0)
            enemy[i] = f["en_index"].get(ti, ENEMIES) if ti is not None else ENEMIES
        mask[i] = True
    return kind, card, enemy, mask


def build(d=256, layers=6, heads=8, ff=1024, dropout=0.0):
    import torch
    nn = torch.nn

    class Student(nn.Module):
        def __init__(self):
            super().__init__()
            self.card_name = nn.Embedding(NAME_B, d, padding_idx=0)
            self.enemy_name = nn.Embedding(NAME_B, d, padding_idx=0)
            self.card_in = nn.Linear(CARD_F, d)
            self.enemy_in = nn.Linear(ENEMY_F, d)
            self.player_in = nn.Linear(PLAYER_F, d)
            self.kind = nn.Embedding(2, d)
            layer = nn.TransformerEncoderLayer(d, heads, ff, dropout, batch_first=True, norm_first=True, activation="gelu")
            self.encoder = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
            self.norm = nn.LayerNorm(d)
            self.scorer = nn.Sequential(nn.Linear(3 * d, d), nn.GELU(), nn.Linear(d, 1))
            self.value = nn.Sequential(nn.Linear(d, d), nn.GELU(), nn.Linear(d, 1))

        def forward(self, b):
            card = self.card_name(b["card_id"]) + self.card_in(b["card_x"])
            enemy = self.enemy_name(b["en_id"]) + self.enemy_in(b["en_x"])
            player = self.player_in(b["player"]).unsqueeze(1)
            tokens = torch.cat([player, card, enemy], 1)
            pad = torch.cat([torch.zeros_like(b["card_mask"][:, :1]), ~b["card_mask"], ~b["en_mask"]], 1)
            h = self.norm(self.encoder(tokens, src_key_padding_mask=pad))
            hp, hc, he = h[:, :1], h[:, 1:1 + HAND], h[:, 1 + HAND:]
            he = torch.cat([he, torch.zeros_like(he[:, :1])], 1)          # slot ENEMIES = no target
            idx = torch.arange(h.shape[0], device=h.device).unsqueeze(1)
            c = hc[idx, b["a_card"]]
            e = he[idx, b["a_enemy"]]
            is_end = b["a_kind"].unsqueeze(-1).float()
            c = c * (1 - is_end) + hp.expand_as(c) * is_end              # end_turn uses the player token
            z = torch.cat([c + self.kind(b["a_kind"]), e * (1 - is_end), hp.expand_as(c)], -1)
            logits = self.scorer(z).squeeze(-1).float().masked_fill(~b["a_mask"], -1e9)
            return logits, self.value(hp.squeeze(1)).squeeze(-1)

    return Student()


def collate(rows, device):
    import torch
    keys = ("card_id", "card_x", "card_mask", "en_id", "en_x", "en_mask", "player", "a_kind", "a_card", "a_enemy", "a_mask")
    out = {k: [] for k in keys}
    for f, acts in rows:
        a = actions_to_arrays(f, acts)
        for k, v in zip(keys, [f[x] for x in keys[:7]] + list(a)):
            out[k].append(v)
    return {k: torch.as_tensor(np.stack(v), device=device) for k, v in out.items()}


def self_test():
    import torch
    rng = np.random.default_rng(0)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    net = build().to(dev)
    n = sum(p.numel() for p in net.parameters())
    B = 256
    batch = {
        "card_id": torch.randint(1, NAME_B, (B, HAND)), "card_x": torch.randn(B, HAND, CARD_F),
        "card_mask": torch.rand(B, HAND) < 0.6, "en_id": torch.randint(1, NAME_B, (B, ENEMIES)),
        "en_x": torch.randn(B, ENEMIES, ENEMY_F), "en_mask": torch.rand(B, ENEMIES) < 0.7,
        "player": torch.randn(B, PLAYER_F), "a_kind": torch.randint(0, 2, (B, MAX_ACTIONS)),
        "a_card": torch.randint(0, HAND, (B, MAX_ACTIONS)), "a_enemy": torch.randint(0, ENEMIES + 1, (B, MAX_ACTIONS)),
        "a_mask": torch.rand(B, MAX_ACTIONS) < 0.2}
    batch["card_mask"][:, 0] = True
    batch["en_mask"][:, 0] = True
    batch["a_mask"][:, 0] = True
    batch = {k: v.to(dev) for k, v in batch.items()}
    opt = torch.optim.AdamW(net.parameters(), 1e-4)
    scaler = torch.amp.GradScaler(enabled=dev.type == "cuda")
    for step in range(25):
        if step == 5 and dev.type == "cuda":
            torch.cuda.synchronize()
        if step == 5:
            t = time.time()
        with torch.autocast(dev.type, dtype=torch.float16, enabled=dev.type == "cuda"):
            logits, value = net(batch)
            loss = torch.nn.functional.cross_entropy(logits.float(), torch.zeros(B, dtype=torch.long, device=dev)) + value.float().pow(2).mean()
        opt.zero_grad()
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
    if dev.type == "cuda":
        torch.cuda.synchronize()
    sps = 20 * B / (time.time() - t)
    print({"params_M": round(n / 1e6, 2), "device": str(dev), "finite_loss": bool(torch.isfinite(loss)),
           "train_samples_per_s_fp16": round(sps)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    if parser.parse_args().test:
        self_test()
