"""Monster book: every monster's moves, damage and transition rules, read from the game assembly.

Source: ilspycmd output of sts2.dll (python simulator/monster_book.py --decompile builds .data/decomp, local
only: game code stays out of the repo). Reads each monster class's GenerateMoveStateMachine() and move methods
and writes docs/data/monster_book.json (values at Ascension 0).

Per monster: hp range, moves {id: intents[{type,damage,hits}], effects[] (powers applied, cards added, summons,
heals), follow: next state}, states {branch: random[(move, repeat_rule, weight)] | conditional[(move, condition)]},
initial state. Hidden rolls of random branches are never used by the model: only the weights.
"""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / ".data/decomp/MegaCrit.Sts2.Core.Models.Monsters"
OUT = ROOT / "docs/data/monster_book.json"


def asc(text):
    """GetValueIfAscension(level, ascended, base) -> base (Ascension 0); plain numbers pass through."""
    m = re.search(r"GetValueIfAscension\(AscensionLevel\.\w+,\s*([^,]+),\s*([^)]+)\)", text)
    if m:
        return m.group(2).strip()
    return text.strip()


def constants(src):
    values = {}
    for name, expr in re.findall(r"(?:static |const |override )*(?:int|decimal|float) (\w+)\s*(?:=>|=)\s*([^;]+);", src):
        values[name] = asc(expr)
    changed = True
    while changed:
        changed = False
        for k, v in list(values.items()):
            if re.fullmatch(r"-?\d+(\.\d+)?m?", v):
                continue
            if v in values and v != k and re.fullmatch(r"-?\d+(\.\d+)?m?", values[v]):
                values[k] = values[v]
                changed = True
    return values


def number(expr, values):
    expr = asc(expr).strip().rstrip("m")
    if re.fullmatch(r"-?\d+(\.\d+)?", expr):
        return float(expr) if "." in expr else int(expr)
    if expr in values and re.fullmatch(r"-?\d+(\.\d+)?m?", values[expr]):
        return number(values[expr], {})
    return expr  # symbolic: left as text so it is visible, never guessed


def split_args(text):
    out, depth, cur = [], 0, ""
    for ch in text:
        if ch in "([<":
            depth += 1
        elif ch in ")]>":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def intent(expr, values):
    m = re.fullmatch(r"new (\w+)Intent\((.*)\)", expr.strip(), re.S)
    if not m:
        return {"type": expr}
    kind, args = m.group(1), split_args(m.group(2))
    out = {"type": kind}
    if kind == "SingleAttack":
        out["damage"], out["hits"] = number(args[0], values), 1
    elif kind == "MultiAttack":
        out["damage"], out["hits"] = number(args[0], values), number(args[1], values) if len(args) > 1 else 1
    elif args:
        out["arg"] = [number(a, values) for a in args]
    return out


def method_body(src, name):
    m = re.search(r"Task " + re.escape(name) + r"\([^)]*\)\s*\{", src)
    if not m:
        return ""
    depth, i = 1, m.end()
    while depth and i < len(src):
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.end():i]


def effects(body, values):
    out = []
    for kind, power, args in re.findall(r"PowerCmd\.Apply<(\w+)>\(([^,]*),(.*)\)", body):
        pass
    for m in re.finditer(r"PowerCmd\.Apply<(\w+)>\((.*?)\);", body, re.S):
        args = split_args(m.group(2))
        who = "self" if len(args) > 1 and args[1].strip() == "Creature" else "player"
        amount = number(args[2], values) if len(args) > 2 else None
        out.append({"power": m.group(1), "amount": amount, "on": who})
    for m in re.finditer(r"CardPileCmd\.AddToCombat\w*<(\w+)>\((.*?)\);", body, re.S):
        args = split_args(m.group(2))
        out.append({"adds_card": m.group(1), "count": number(args[2], values) if len(args) > 2 else None,
                    "to": args[1].replace("PileType.", "") if len(args) > 1 else None})
    if "CreatureCmd.Heal" in body:
        out.append({"heals": True})
    if "Summon" in body or "SpawnMonster" in body or "Spawn" in body:
        out.append({"summons": sorted(set(re.findall(r"Summon\w*<(\w+)>|Spawn\w*<(\w+)>", body)[0]) - {""}) if re.findall(r"Summon\w*<(\w+)>|Spawn\w*<(\w+)>", body) else True})
    if "DamageCmd.Attack" in body:
        out.append({"attack": True})
    if "GainBlock" in body or "BlockCmd" in body:
        m = re.search(r"GainBlock\([^,]*,\s*([^,)]+)", body)
        out.append({"gains_block": number(m.group(1), values) if m else True})
    return out


def parse(path):
    src = path.read_text(encoding="utf-8")
    values = constants(src)
    name = path.stem
    book = {"name": name}
    mn = re.search(r"override int MinInitialHp => ([^;]+);", src)
    mx = re.search(r"override int MaxInitialHp => ([^;]+);", src)
    if mn:
        book["hp_min"] = number(mn.group(1), values)
    if mx:
        book["hp_max"] = book["hp_min"] if "MinInitialHp" in mx.group(1) else number(mx.group(1), values)
    m = re.search(r"GenerateMoveStateMachine\(\)\s*\{(.*?)\n\t\}\n", src, re.S)
    if not m:
        book["note"] = "no move state machine"
        return book
    body = m.group(1)
    var = {}
    moves, states, follow = {}, {}, {}
    rawfollow = []
    for line in body.split("\n"):
        line = line.strip()
        followers = re.findall(r"(\w+)\.FollowUpState = ", line)
        m = re.search(r"new MoveState\(\"(\w+)\", (\w+), (.*)\)", line)
        if m:
            mid, method, rest = m.group(1), m.group(2), m.group(3)
            rest = re.sub(r"\)+;?$", "", rest) if rest.count("(") < rest.count(")") else rest.rstrip(";")
            while rest.count(")") > rest.count("("):
                rest = rest[:-1]
            decl = re.match(r"(?:\w+ )?(\w+) = ", line)
            if decl:
                var[decl.group(1)] = mid
            moves[mid] = {"intents": [intent(x, values) for x in split_args(rest)],
                          "effects": effects(method_body(src, method), values)}
            rawfollow.extend((f, mid) for f in followers if f != (decl.group(1) if decl else None))
            continue
        m = re.search(r"new (Random|Conditional)BranchState\(\"(\w+)\"\)", line)
        if m:
            sid = m.group(2)
            decl = re.match(r"(?:\w+ )?(\w+) = ", line)
            if decl:
                var[decl.group(1)] = sid
            states[sid] = {"kind": m.group(1).lower(), "options": []}
            rawfollow.extend((f, sid) for f in followers)
    for v, target, rest in re.findall(r"(\w+)\.AddBranch\((\w+)(?:, (.*?))?\);", body):
        args = split_args(rest) if rest else []
        repeat = next((x.replace("MoveRepeatType.", "") for x in args if x.startswith("MoveRepeatType")), None)
        weight = next((x for x in args if re.fullmatch(r"[\d.]+f?", x)), "1")
        states[var[v]]["options"].append({"to": var.get(target, target), "repeat": repeat,
                                          "weight": float(weight.rstrip("f"))})
    for v, target, cond in re.findall(r"(\w+)\.AddState\((\w+), \(\) => (.*?)\);", body):
        states[var[v]]["options"].append({"to": var.get(target, target), "if": cond})
    for a, b in re.findall(r"^\s*(\w+)\.FollowUpState = (\w+);", body, re.M):
        rawfollow.append((a, b))
    for a, b in rawfollow:
        follow[var.get(a, a)] = var.get(b, b)
    init = re.search(r"return new MonsterMoveStateMachine\(list, (\w+)\)", body)
    initial = re.search(r"initialState = (?:\((?:MoveState)\))?\(?([^;]+);", body)
    book["initial"] = var.get(init.group(1), init.group(1)) if init else None
    if book["initial"] == "initialState" and initial:
        text = initial.group(1).strip()
        for raw, real in sorted(var.items(), key=lambda kv: -len(kv[0])):
            text = text.replace(raw, real)
        book["initial"] = text.strip("() ")
    book["moves"] = {mid: {**mv, "follow": follow.get(mid)} for mid, mv in moves.items()}
    book["branches"] = states
    for sid, st in states.items():
        if sid in follow:
            st["follow"] = follow[sid]
    return book


def main():
    if "--decompile" in sys.argv:
        import os
        env = dict(os.environ, DOTNET_CLI_HOME=str(ROOT / ".dotnet-cli"), DOTNET_ROOT=str(ROOT / ".sdk"))
        subprocess.run([str(ROOT / ".dotnet-cli/ilspy/ilspycmd.cmd"), "-p", "-o", str(ROOT / ".data/decomp"),
                        str(ROOT / ".headless/lib/sts2.dll")], env=env, check=True)
    monsters = {}
    for path in sorted(SRC.glob("*.cs")):
        try:
            monsters[path.stem] = parse(path)
        except Exception as error:  # a monster that does not parse is listed, never silently dropped
            monsters[path.stem] = {"name": path.stem, "error": f"{type(error).__name__}: {error}"}
    OUT.write_text(json.dumps({"ascension": 0, "monsters": monsters}, indent=1), encoding="utf-8")
    ok = sum(1 for m in monsters.values() if m.get("moves"))
    print(f"{len(monsters)} monsters, {ok} with a move table, {sum('error' in m for m in monsters.values())} errors")


if __name__ == "__main__":
    main()
