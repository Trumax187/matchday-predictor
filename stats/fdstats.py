#!/usr/bin/env python3
"""Matchday Predictor - corners and cards from football-data.co.uk (free match spreadsheets).

Commands
  fetch    <dir> <season e.g. 2627>                download this season's sheets (and last season's into <dir>/prev once)
  predict  <dir> <today.json> <out.json>           today.json = [[id, lg, h, a], ...]  -> {id: {c:[...], k:[...]}}
  grade    <dir> <day.json> <out.json>             day.json   = [[id, date, lg, h, a], ...] -> {id: {c:[hc,ac], k:[hk,ak]}}
  test     <dir>                                    walk-forward check on this season
Cards = yellows + reds (a red counts as one card).
"""
import csv, json, math, os, sys, time, unicodedata, difflib, urllib.request

DIVS = {"Premier League": "E0", "Championship": "E1", "La Liga": "SP1", "Serie A": "I1", "Bundesliga": "D1",
        "Ligue 1": "F1", "Eredivisie": "N1", "Primeira Liga": "P1", "Süper Lig": "T1"}
K = 10.0         # shrinkage: pseudo-games at league average (tuned on 2025-26)
HALF = 180.0     # time-decay half-life in days


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    for c in "&.-'":
        s = s.replace(c, " ")
    stop = {"fc", "cf", "ac", "sc", "afc", "ssc", "club", "cd", "ud", "rc", "as", "ogc", "vfl", "vfb", "tsg", "sv",
            "fk", "sk", "bk", "1", "de", "the", "calcio", "hotspur", "albion", "and", "us", "ss", "rcd", "sad", "ca",
            "city", "town", "county"}
    alias = {"man": "manchester", "utd": "united", "internazionale": "inter", "munchen": "bayern", "munich": "bayern",
             "spurs": "tottenham", "wolves": "wolverhampton", "psg": "paris", "nottm": "nottingham", "forest": "nottingham",
             "bayer": "leverkusen", "saint": "st", "germain": "paris", "sociedad": "sociedad", "ein": "eintracht",
             "m'gladbach": "gladbach", "monchengladbach": "gladbach", "mgladbach": "gladbach", "dortmund": "dortmund",
             "athletic": "bilbao", "ath": "", "espanol": "espanyol", "sp": "sporting", "lisbon": "", "fenerbahce": "fenerbahce"}
    out = []
    for w in s.split():
        if w in stop:
            continue
        w = alias.get(w, w)
        if w:
            out.append(w)
    return " ".join(out)


def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0
    if a == b:
        return 1
    ta, tb = set(a.split()), set(b.split())
    ov = len(ta & tb) / max(1, min(len(ta), len(tb)))
    return max(difflib.SequenceMatcher(None, a, b).ratio(), 0.6 + 0.4 * ov if ov else 0,
               0.9 if (a in b or b in a) else 0)


def best_team(name, teams):
    s, t = max(((sim(name, x), x) for x in teams), default=(0, None))
    return t if s >= 0.7 else None


def fetch(d, season):
    os.makedirs(os.path.join(d, "prev"), exist_ok=True)
    prev = f"{int(season[:2]) - 1:02d}{int(season[2:]) - 1:02d}"
    jobs = [(f"https://www.football-data.co.uk/mmz4281/{season}/{div}.csv", os.path.join(d, div + ".csv")) for div in DIVS.values()]
    jobs += [(f"https://www.football-data.co.uk/mmz4281/{prev}/{div}.csv", os.path.join(d, "prev", div + ".csv")) for div in DIVS.values()]
    for url, path in jobs:
        div = os.path.basename(path)[:-4]
        try:
            with urllib.request.urlopen(url, timeout=40) as r:
                data = r.read()
            open(path, "wb").write(data)
            print(url.split("/")[-2], div, len(data), "bytes")
        except Exception as e:
            print(div, "failed:", type(e).__name__)


def ival(x):
    try:
        return int(float(x))
    except Exception:
        return None


def rows(d, div):
    p = os.path.join(d, div + ".csv")
    if not os.path.exists(p):
        return []
    out = []
    with open(p, encoding="utf-8-sig", errors="replace") as f:
        for r in csv.DictReader(f):
            if not r.get("HomeTeam"):
                continue
            dt = r["Date"]
            try:
                t = time.strptime(dt, "%d/%m/%Y")
            except ValueError:
                t = time.strptime(dt, "%d/%m/%y")
            hc, ac = ival(r.get("HC")), ival(r.get("AC"))
            hy, ay, hr, ar = (ival(r.get(k)) for k in ("HY", "AY", "HR", "AR"))
            out.append({"date": time.strftime("%Y-%m-%d", t), "h": r["HomeTeam"], "a": r["AwayTeam"],
                        "c": [hc, ac] if hc is not None and ac is not None else None,
                        "k": [hy + (hr or 0), ay + (ar or 0)] if hy is not None and ay is not None else None,
                        "ref": r.get("Referee", "")})
    return out


def model(games, key, asof):
    """Return (home mean, away mean, team -> (att, def, n)) using decayed, shrunk averages."""
    t0 = time.mktime(time.strptime(asof, "%Y-%m-%d"))
    sh = sa = sw = 0.0
    team = {}
    for g in games:
        v = g[key]
        if not v or g["date"] >= asof:
            continue
        age = (t0 - time.mktime(time.strptime(g["date"], "%Y-%m-%d"))) / 86400
        w = 0.5 ** (age / HALF)
        sh += w * v[0]; sa += w * v[1]; sw += w
        for tm, fo, ag, venue in ((g["h"], v[0], v[1], 0), (g["a"], v[1], v[0], 1)):
            T = team.setdefault(tm, [0.0, 0.0, 0.0, 0.0, 0])   # for/venue-mean, against/venue-mean, weight, n
            T[4] += 1
            T[2] += w
            T[0] += w * fo
            T[1] += w * ag
            T.append(venue)
    if sw < 5:
        return None
    mh, ma = sh / sw, sa / sw
    avg = (mh + ma) / 2
    out = {}
    for tm, T in team.items():
        # venue-adjust: expected for/against given how often they were home/away
        nh = sum(1 for x in T[5:] if x == 0); na = len(T) - 5 - nh
        ef = (nh * mh + na * ma) / max(1, nh + na); ea = (nh * ma + na * mh) / max(1, nh + na)
        att = (T[0] + K * ef) / (T[2] + K) / ef if ef else 1
        dfn = (T[1] + K * ea) / (T[2] + K) / ea if ea else 1
        out[tm] = (att, dfn, T[4])
    return mh, ma, out


def lam(M, h, a):
    mh, ma, T = M
    ah, dh, nh = T.get(h, (1, 1, 0))
    aa, da, na = T.get(a, (1, 1, 0))
    return [round(mh * ah * da, 2), round(ma * aa * dh, 2), None, min(nh, na)]


def predict(d, tj, outp, asof=None):
    asof = asof or time.strftime("%Y-%m-%d")
    ours = json.load(open(tj))
    cache, out, miss = {}, {}, []
    for mid, lg, h, a in ours:
        div = DIVS.get(lg)
        if not div:
            continue
        if div not in cache:
            g = rows(d, div) + rows(os.path.join(d, "prev"), div)   # last season too, decayed
            cache[div] = (g, model(g, "c", asof), model(g, "k", asof))
        g, Mc, Mk = cache[div]
        if not Mc:
            continue
        teams = set(Mc[2])
        th, ta = best_team(h, teams), best_team(a, teams)
        if not th or not ta or th == ta:
            miss.append(f"{h} v {a}"); continue
        x = {"c": lam(Mc, th, ta)}
        if Mk:
            x["k"] = lam(Mk, th, ta)
        out[mid] = x
    json.dump(out, open(outp, "w"), ensure_ascii=False)
    print(f"corners/cards for {len(out)} games")
    if miss:
        print("UNMATCHED (football-data):", "; ".join(miss))


def grade(d, dj, outp):
    ours = json.load(open(dj))
    cache, out = {}, {}
    for mid, date, lg, h, a in ours:
        div = DIVS.get(lg)
        if not div:
            continue
        if div not in cache:
            cache[div] = rows(d, div)
        best, bs = None, 0
        for g in cache[div]:
            if abs(time.mktime(time.strptime(g["date"], "%Y-%m-%d")) - time.mktime(time.strptime(date, "%Y-%m-%d"))) > 1.5 * 86400:
                continue
            s = sim(h, g["h"]) + sim(a, g["a"])
            if s > bs:
                best, bs = g, s
        if best and bs >= 1.4:
            x = {}
            if best["c"]:
                x["c"] = best["c"] + [None, None]
            if best["k"]:
                x["k"] = best["k"] + [None, None]
            if x:
                out[mid] = x
    json.dump(out, open(outp, "w"), ensure_ascii=False)
    print(f"corner/card results for {len(out)} of {len(ours)} games")


# ------------------------------------------------------------ test
def nb(mu, phi, kmax):
    if phi <= 1.001:
        p = math.exp(-mu); out = []
        for k in range(kmax + 1):
            out.append(p); p *= mu / (k + 1)
        return out
    r = mu / (phi - 1); q = r / (r + mu); p = q ** r; out = []
    for k in range(kmax + 1):
        out.append(p); p *= (k + r) / (k + 1) * (1 - q)
    return out


def test(d):
    lines = {"c": [8.5, 9.5, 10.5], "k": [3.5, 4.5, 5.5]}
    for key in ("c", "k"):
        preds = []
        for div in DIVS.values():
            g = rows(d, div)
            dates = sorted({x["date"] for x in g})
            for dt in dates[len(dates) // 3:]:          # skip the first third of the season (warm-up)
                M = model(g, key, dt)
                if not M:
                    continue
                for x in g:
                    if x["date"] != dt or not x[key]:
                        continue
                    l = lam(M, x["h"], x["a"])
                    if l[3] < 3:
                        continue
                    preds.append((l[0] + l[1], x[key][0] + x[key][1], l[0], l[1], x[key]))
        n = len(preds)
        mu = sum(p[0] for p in preds) / n
        tot = [p[1] for p in preds]
        mean = sum(tot) / n
        resid = sum((p[1] - p[0]) ** 2 for p in preds) / n
        phi = resid / mu
        corr = sum((p[0] - mu) * (p[1] - mean) for p in preds) / math.sqrt(sum((p[0] - mu) ** 2 for p in preds) * sum((t - mean) ** 2 for t in tot))
        print(f"\n{'CORNERS' if key == 'c' else 'CARDS'}: {n} games, avg predicted {mu:.2f}, avg actual {mean:.2f}, dispersion {phi:.2f}, corr {corr:.3f}")
        for L in lines[key]:
            base = sum(1 for t in tot if t > L) / n
            for F in (phi, ):
                bs = bb = 0; bins = {}
                for p in preds:
                    po = 1 - sum(nb(p[0], max(1.0, F), int(L)))
                    y = 1 if p[1] > L else 0
                    bs += (po - y) ** 2; bb += (base - y) ** 2
                    b = min(9, int(po * 10)); bins.setdefault(b, [0, 0, 0]); bins[b][0] += 1; bins[b][1] += po; bins[b][2] += y
                print(f"  over {L}: base {base:.2f}  Brier model {bs / n:.4f} vs base {bb / n:.4f}  ({(1 - bs / bb) * 100:+.1f}%)")
                print("    calib:", "  ".join(f"{b[1] / b[0]:.2f}->{b[2] / b[0]:.2f}({b[0]})" for k, b in sorted(bins.items()) if b[0] >= 30))
        if key == "c":
            # who wins more corners
            ok = n2 = 0
            for p in preds:
                if p[4][0] == p[4][1]:
                    continue
                n2 += 1; ok += (p[2] > p[3]) == (p[4][0] > p[4][1])
            print(f"  more corners: model picks right {ok / n2:.1%} of {n2}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "fetch":
        fetch(a[1], a[2])
    elif a[0] == "predict":
        predict(a[1], a[2], a[3], a[4] if len(a) > 4 else None)
    elif a[0] == "grade":
        grade(a[1], a[2], a[3])
    elif a[0] == "test":
        test(a[1])
    else:
        sys.exit(__doc__)
