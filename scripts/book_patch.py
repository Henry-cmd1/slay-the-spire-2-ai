"""Fill the monster book's blank damage values from the decompiled game code (local decomp dir, not in git).
usage: python3 scripts/book_patch.py DECOMP_MONSTERS_DIR docs/data/monster_book.json out.json
A0 value = last argument of GetValueIfAscension(level, ascended, base)."""
import json, re, sys, pathlib
src, book_path, out = map(pathlib.Path, sys.argv[1:4])
book = json.load(open(book_path))["monsters"]

def split(t):
    o, d, c = [], 0, ""
    for ch in t:
        d += ch in "([<"; d -= ch in ")]>"
        if ch == "," and d == 0: o.append(c.strip()); c = ""
        else: c += ch
    return o + [c.strip()] if c.strip() else o

def consts(s):
    v = {}
    for n, e in re.findall(r"(?:private |public |protected )?(?:static |const |override )*(?:int|decimal) (\w+)\s*(?:=>|=)\s*([^;]+);", s):
        m = re.search(r"GetValueIfAscension\(AscensionLevel\.\w+,\s*([^,]+),\s*([^)]+)\)", e)
        v[n] = (m.group(2) if m else e).strip().rstrip("m")
    for _ in range(4):
        for k, x in list(v.items()):
            if x in v and x != k: v[k] = v[x]
    return v

def num(x, v):
    x = x.strip()
    if x.startswith("() =>"): x = x[5:].strip()
    x = re.sub(r"^\(int\)", "", x)
    if x in v: x = v[x]
    return int(x) if re.fullmatch(r"-?\d+", x) else x

patch = {}
for name, m in book.items():
    f = src / f"{name}.cs"
    if not f.exists(): continue
    s = f.read_text(); v = consts(s)
    for mid, mv in (m.get("moves") or {}).items():
        bad = any(re.search(r"damage|\(", json.dumps(i)) and not isinstance(i.get("damage"), int) and i["type"] not in ("Buff","Debuff","Defend","Stun","Heal","Status") for i in mv["intents"])
        if not bad: continue
        mm = re.search(r'new MoveState\("%s",[^;]*?new (SingleAttack|MultiAttack|DeathBlow)Intent\(((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)\)' % re.escape(mid), s, re.S)
        if not mm: patch.setdefault(name, {})[mid] = {"unresolved": True}; continue
        kind, args = mm.group(1), split(mm.group(2))
        e = {"type": kind, "damage": num(args[0], v), "hits": num(args[1], v) if kind == "MultiAttack" else 1, "source": "decompiled code, A0"}
        patch.setdefault(name, {})[mid] = e
json.dump(patch, open(out, "w"), indent=1)
print(sum(len(x) for x in patch.values()), "moves patched;", sum(1 for x in patch.values() for y in x.values() if y.get("unresolved")), "unresolved")
for n, x in patch.items():
    for k, y in x.items(): print(n, k, y.get("damage"), y.get("hits"), "UNRES" if y.get("unresolved") else "")
