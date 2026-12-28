#!/usr/bin/env python3
"""Where the numbers on the app's Pro tips page come from.

Usage: python3 protips_test.py <dir>
<dir> is the folder filled by `fdstats.py fetch` (this season's sheets, and last season's in <dir>/prev).
Prices are Bet365's early prices unless stated. Fair chances have the bookmaker's margin taken out.
"""
import csv, math, os, random, sys
from datetime import datetime


def num(x):
    try:
        v = float(x)
        return v if v > 1 else None
    except (TypeError, ValueError):
        return None


def load(root):
    games = []
    for d in ("prev", ""):
        folder = os.path.join(root, d)
        for fn in sorted(os.listdir(folder)):
            if not fn.endswith(".csv"):
                continue
            with open(os.path.join(folder, fn), encoding="utf-8-sig", errors="replace") as f:
                for r in csv.DictReader(f):
                    if not r.get("HomeTeam") or r.get("FTR") not in ("H", "D", "A"):
                        continue
                    try:
                        day = datetime.strptime(r["Date"], "%d/%m/%Y").date()
                    except ValueError:
                        day = datetime.strptime(r["Date"], "%d/%m/%y").date()
                    g = {"day": day, "res": "HDA".index(r["FTR"])}
                    for tag in ("B365", "Avg", "Max", "AvgC", "BFEC"):
                        o = [num(r.get(tag + k)) for k in "HDA"]
                        g[tag] = o if all(o) else None
                    games.append(g)
    return games


def fair(o):
    t = sum(1 / x for x in o)
    return [1 / x / t for x in o]


def ret(v):
    n = len(v)
    m = sum(v) / n
    se = math.sqrt(sum((x - m) ** 2 for x in v) / max(1, n - 1) / n)
    return f"{m:+.1%} (+/- {1.96 * se:.1%}, {n} bets)"


def main(root):
    G = load(root)
    print(f"{len(G)} games, {min(g['day'] for g in G)} to {max(g['day'] for g in G)}\n")

    print("Leave the long shots: backing every result at Bet365, by odds")
    for lo, hi in ((1, 1.5), (1.5, 5), (5, 1000)):
        print(f"  {lo}-{hi}:", ret([g["B365"][k] - 1 if g["res"] == k else -1 for g in G if g["B365"]
                                   for k in range(3) if lo < g["B365"][k] <= hi]))

    print("\nShop for the best price: the favourite in every game")
    fav = [(g, max(range(3), key=lambda k: fair(g["Avg"])[k])) for g in G if g["B365"] and g["Avg"] and g["Max"]]
    for tag in ("B365", "Max"):
        print(f"  {tag}:", ret([g[tag][k] - 1 if g["res"] == k else -1 for g, k in fav]))

    print("\nSingles before slips: fair value one leg keeps at Bet365, against the exchange closing price")
    for lo, hi in ((1, 1.5), (1.5, 5), (5, 1000)):
        v = [fair(g["BFEC"])[k] * g["B365"][k] for g in G if g["B365"] and g["BFEC"] for k in range(3) if lo < g["B365"][k] <= hi]
        m = sum(v) / len(v)
        print(f"  odds {lo}-{hi}: 1 leg {m:.0%}, 3 legs {m ** 3:.0%}, 5 legs {m ** 5:.0%}")

    print("\nBeat the final price: Bet365 bets at 1.20-6.00 against the average closing price without margin")
    beat, rest = [], []
    for g in G:
        if g["B365"] and g["AvgC"]:
            p = fair(g["AvgC"])
            for k in range(3):
                o = g["B365"][k]
                if 1.2 <= o <= 6:
                    (beat if o * p[k] > 1 else rest).append(o - 1 if g["res"] == k else -1)
    print("  beat it:", ret(beat), "\n  did not:", ret(rest))

    random.seed(5)
    print("\nStake small: 40 slips at odds of 2.00 from K20, each with a 47.5% chance (a 5% bookmaker edge)")
    for stake in (5, 2, 1):
        broke = 0
        for _ in range(40000):
            bank = 20
            for _ in range(40):
                if bank < stake:
                    break
                bank += stake if random.random() < 0.475 else -stake
            broke += bank < stake
        print(f"  K{stake} a slip: out of money {broke / 40000:.0%}")

    print("\nNever chase: chance of 5 losses in a row within 30 slips that each win 45%")
    hits = 0
    for _ in range(60000):
        run = best = 0
        for _ in range(30):
            run = 0 if random.random() < 0.45 else run + 1
            best = max(best, run)
        hits += best >= 5
    print(f"  {hits / 60000:.0%}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1])
