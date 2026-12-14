"""Extract the encounter list per act from the game assembly into docs/data/encounters.json.

Reads sts2.dll metadata (dnfile, pure python): for each act class (Overgrowth, Underdocks, Hive,
Glory) it scans the IL of its methods for generic calls ModelDb.Encounter<T>() and collects the
types T. The suffix tells the room: Weak/Normal = hallway, Elite, Boss, other = event fight.
"""
import json
import pathlib
import struct
import dnfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
DLL = ROOT / ".headless/lib/sts2.dll"


def compressed(blob, i):
    b = blob[i]
    if b & 0x80 == 0:
        return b, i + 1
    if b & 0xC0 == 0x80:
        return ((b & 0x3F) << 8) | blob[i + 1], i + 2
    return ((b & 0x1F) << 24) | (blob[i + 1] << 16) | (blob[i + 2] << 8) | blob[i + 3], i + 4


def main():
    pe = dnfile.dnPE(str(DLL))
    md = pe.net.mdtables
    typedefs = list(md.TypeDef)
    index = {id(t): i + 1 for i, t in enumerate(typedefs)}
    names = {i + 1: str(t.TypeName) for i, t in enumerate(typedefs)}
    namespaces = {i + 1: str(t.TypeNamespace) for i, t in enumerate(typedefs)}
    specs = list(md.MethodSpec)
    refs = list(md.MemberRef)
    out = {}
    for act_row, t in enumerate(typedefs, 1):
        if namespaces[act_row] != "MegaCrit.Sts2.Core.Models.Acts" or str(t.TypeName) == "DeprecatedAct":
            continue
        found = []
        for method in t.MethodList:
            rva = method.row.Rva if hasattr(method, "row") else getattr(method, "Rva", 0)
            if not rva:
                continue
            body = pe.get_data(rva, 4096)
            code = body[1:] if body[0] & 3 == 2 else body[1:]
            if body[0] & 3 == 3:  # fat header
                size = struct.unpack_from("<I", body, 4)[0]
                code = body[12:12 + size]
            elif body[0] & 3 == 2:
                size = body[0] >> 2
                code = body[1:1 + size]
            for i in range(len(code) - 5):
                if code[i] in (0x28, 0x6F):
                    token = struct.unpack_from("<I", code, i + 1)[0]
                    if token >> 24 == 0x2B and (token & 0xFFFFFF) - 1 < len(specs):
                        blob = specs[(token & 0xFFFFFF) - 1].Instantiation
                        data = blob.value if hasattr(blob, "value") else bytes(blob)
                        if len(data) >= 4 and data[0] == 0x0A:
                            n = data[1]
                            j = 2
                            for _ in range(n):
                                if data[j] in (0x11, 0x12):
                                    value, j = compressed(data, j + 1)
                                    kind, row = value & 3, value >> 2
                                    if kind == 0 and row in names and "Encounters" in namespaces[row]:
                                        found.append(names[row])
                                else:
                                    break
        out[str(t.TypeName)] = sorted(set(found))
    encounters = {}
    for act, lst in out.items():
        for name in lst:
            room = ("Boss" if name.endswith("Boss") else "Elite" if name.endswith("Elite")
                    else "Monster" if name.endswith(("Weak", "Normal")) else "Event")
            encounters.setdefault(name, {"id": name, "room": room, "acts": []})["acts"].append(act)
    all_enc = [str(t.TypeName) for i, t in enumerate(typedefs, 1) if namespaces[i] == "MegaCrit.Sts2.Core.Models.Encounters"]
    unlisted = [n for n in all_enc if n not in encounters]
    result = {"source": "sts2.dll act classes (ModelDb.Encounter<T> calls)", "by_act": out,
              "encounters": sorted(encounters.values(), key=lambda e: (e["acts"], e["room"], e["id"])),
              "not_in_any_act_list": unlisted}
    path = ROOT / "docs/data/encounters.json"
    path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print({a: len(v) for a, v in out.items()}, "unlisted:", len(unlisted))


if __name__ == "__main__":
    main()
