"""Upgrade-placement variants of boss-entry specs for the transplant test (docs/specs entry 43). Same upgrade count, different cards.

    python simulator/upgrade_variants.py --specs .data/elite/E0_v2.specs.jsonl --rates .data/upgrade_rates.json --out-dir .data/upg
Writes U0 (as is), U1 (top-k by human per-card upgrade rate), U3 (k = max(k, 8) top by rate), and for the human control file: HR (random placement, our mean k)."""
import argparse
import json
import pathlib
import random
import statistics


def variant(spec, rate, k, rng=None):
    s = dict(spec)
    n = len(s["deck"])
    if rng is not None:
        chosen = set(rng.sample(range(n), min(k, n)))
    else:
        order = sorted(range(n), key=lambda i: (-rate.get(s["deck"][i], 0.3), i))
        chosen = set(order[:k])
    s["deck_upgraded"] = [1 if i in chosen else 0 for i in range(n)]
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs", required=True)
    ap.add_argument("--hum", default=str(pathlib.Path(__file__).resolve().parent.parent / "docs" / "data" / "human_deck_fightspecs.jsonl"))
    ap.add_argument("--rates", required=True)
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    rate = json.load(open(a.rates))["rate"]
    ours = [json.loads(l) for l in open(a.specs, encoding="utf-8") if l.strip()]
    out = pathlib.Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ks = [sum(s.get("deck_upgraded") or []) for s in ours]
    w = lambda name, rows: (out / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    w("U0", ours)
    w("U1", [variant(s, rate, k) for s, k in zip(ours, ks)])
    w("U3", [variant(s, rate, max(k, 8)) for s, k in zip(ours, ks)])
    rng = random.Random(1)
    mean_k = round(statistics.fmean(ks))
    hum = [json.loads(l) for l in open(a.hum, encoding="utf-8") if l.strip()]
    w("HR", [variant(s, rate, mean_k, rng) for s in hum])
    w("H0", hum)
    print(json.dumps({"our_mean_upgrades": round(statistics.fmean(ks), 2), "hum_control_k": mean_k, "n_ours": len(ours), "n_hum": len(hum)}))


if __name__ == "__main__":
    main()
