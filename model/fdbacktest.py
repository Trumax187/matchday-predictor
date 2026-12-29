"""Walk-forward backtest of the Matchday Predictor goals model against real Pinnacle odds.

Data: football-data.co.uk season CSVs (results + Pinnacle opening PSH/PSD/PSA and closing PSCH/PSCD/PSCA,
over/under 2.5 P>2.5 / PC>2.5, best price Max*, Bet365 B365*). Download them first, e.g.
  for s in 2122 2223 2324 2425 2526 2627; do for d in E0 E1 SP1 SP2 I1 I2 D1 D2 F1 F2 P1 N1 T1; do
    curl -sL -o fd/${s}_$d.csv https://football-data.co.uk/mmz4281/$s/$d.csv; done; done

  python3 fdbacktest.py predict fd preds.json --half 180 --ridge 3     # walk-forward predictions (refit every 14 days)
  (add --sot 0.5 to learn half from shots on target, half from goals)
  python3 fdbacktest.py report preds.json                              # scores, rho, blend weight, value-bet simulation
The model is the same as model.py's fit(): Poisson attack/defence per team + league strength, time-decayed, ridge-penalised.
"""
import csv, glob, json, math, os, sys, datetime as dt
import numpy as np
from scipy.optimize import minimize

DIV = {"E0": "en.1", "E1": "en.2", "SP1": "es.1", "SP2": "es.2", "I1": "it.1", "I2": "it.2", "D1": "de.1", "D2": "de.2",
       "F1": "fr.1", "F2": "fr.2", "P1": "pt.1", "N1": "nl.1", "T1": "tr.1"}

def fnum(r, k):
    try:
        v = float(r.get(k) or "")
        return v if math.isfinite(v) and v > 1 else None
    except (TypeError, ValueError, OverflowError):
        return None


def optional_count(r, key):
    """Return a valid non-negative integer statistic, otherwise None."""
    try:
        raw = r.get(key)
        if raw in (None, ""):
            return None
        value = float(raw)
        if not math.isfinite(value) or value < 0 or not value.is_integer():
            return None
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None

def load(folder):
    rows = []
    for f in sorted(glob.glob(os.path.join(folder, "*.csv"))):
        season = os.path.basename(f)[:4]
        with open(f, encoding="utf-8-sig", errors="ignore") as fh:
            for r in csv.DictReader(fh):
                if not all((r.get("FTHG"), r.get("FTAG"), r.get("HomeTeam"), r.get("AwayTeam"))) or r.get("Div") not in DIV:
                    continue
                try:
                    date_text = r["Date"]
                    d = dt.datetime.strptime(date_text, "%d/%m/%Y" if len(date_text) == 10 else "%d/%m/%y").date()
                    raw_hg, raw_ag = float(r["FTHG"]), float(r["FTAG"])
                    if not (math.isfinite(raw_hg) and math.isfinite(raw_ag)):
                        continue
                    if raw_hg < 0 or raw_ag < 0 or not raw_hg.is_integer() or not raw_ag.is_integer():
                        continue
                    hg, ag = int(raw_hg), int(raw_ag)
                except (KeyError, TypeError, ValueError, OverflowError):
                    continue
                tri = lambda a, b, c: [fnum(r, a), fnum(r, b), fnum(r, c)] if all(fnum(r, x) for x in (a, b, c)) else None
                pair = lambda a, b: [fnum(r, a), fnum(r, b)] if fnum(r, a) and fnum(r, b) else None
                rows.append(dict(d=d.isoformat(), s=season, lg=DIV[r["Div"]], h=r["HomeTeam"], a=r["AwayTeam"], hg=hg, ag=ag,
                                 po=tri("PSH", "PSD", "PSA"), pc=tri("PSCH", "PSCD", "PSCA"), mx=tri("MaxH", "MaxD", "MaxA"),
                                 b365=tri("B365H", "B365D", "B365A"), avg=tri("AvgH", "AvgD", "AvgA"),
                                 ouo=pair("P>2.5", "P<2.5"), ouc=pair("PC>2.5", "PC<2.5"), oum=pair("Max>2.5", "Max<2.5"),
                                 hh=optional_count(r, "HTHG"), ha=optional_count(r, "HTAG"),
                                 hst=optional_count(r, "HST"), ast=optional_count(r, "AST")))
    rows.sort(key=lambda r: r["d"])
    return rows

def fit(ms, asof, half=180.0, ridge=3.0, team_lg=None, sot=0.0):
    """Same objective as model.py fit(). ms: list of dicts with h,a,hg,ag,d,lg."""
    if not ms:
        raise ValueError("Cannot fit the historical model without training matches")
    teams = sorted({m["h"] for m in ms} | {m["a"] for m in ms}); ti = {t: i for i, t in enumerate(teams)}
    tl = team_lg or {}
    lgs = sorted(set(tl.get(t, "other") for t in teams) | {"en.1"}); li = {l: i for i, l in enumerate(lgs)}
    nT, nL, ref = len(teams), len(lgs), li["en.1"]
    H = np.array([ti[m["h"]] for m in ms]); A = np.array([ti[m["a"]] for m in ms])
    LH = np.array([li[tl.get(m["h"], "other")] for m in ms]); LA = np.array([li[tl.get(m["a"], "other")] for m in ms])
    hg = np.array([m["hg"] for m in ms], float); ag = np.array([m["ag"] for m in ms], float)
    if sot:  # learn partly from shots on target: target = (1-sot)*goals + sot*(shots on target x league conversion rate)
        S = [(m.get("hst"), m.get("ast")) for m in ms]; ok = [x[0] is not None and x[1] is not None for x in S]
        conv = sum(m["hg"] + m["ag"] for m, k in zip(ms, ok) if k) / max(1, sum(x[0] + x[1] for x, k in zip(S, ok) if k))
        hg = np.array([(1 - sot) * g + sot * x[0] * conv if k else g for g, x, k in zip(hg, S, ok)])
        ag = np.array([(1 - sot) * g + sot * x[1] * conv if k else g for g, x, k in zip(ag, S, ok)])
    age = np.array([(asof - dt.date.fromisoformat(m["d"])).days for m in ms], float)
    w = np.exp(-math.log(2) * age / half)
    def unpack(x):
        return x[0], x[1], x[2:2 + nT], x[2 + nT:2 + 2 * nT], x[2 + 2 * nT:2 + 2 * nT + nL].copy(), x[2 + 2 * nT + nL:].copy()
    def f(x):
        mu, hadv, a, d, la, ld = unpack(x); la = la - la[ref]; ld = ld - ld[ref]
        eh = mu + hadv + la[LH] + a[H] - ld[LA] - d[A]; ea = mu + la[LA] + a[A] - ld[LH] - d[H]
        lh, lA = np.exp(eh), np.exp(ea)
        nll = np.sum(w * (lh - hg * eh)) + np.sum(w * (lA - ag * ea)) + ridge * (np.sum(a * a) + np.sum(d * d))
        gh = w * (lh - hg); ga = w * (lA - ag); g = np.zeros_like(x)
        g[0] = gh.sum() + ga.sum(); g[1] = gh.sum()
        ga_ = np.zeros(nT); gd_ = np.zeros(nT); gla = np.zeros(nL); gld = np.zeros(nL)
        np.add.at(ga_, H, gh); np.add.at(ga_, A, ga); np.add.at(gd_, A, -gh); np.add.at(gd_, H, -ga)
        np.add.at(gla, LH, gh); np.add.at(gla, LA, ga); np.add.at(gld, LA, -gh); np.add.at(gld, LH, -ga)
        gla[ref] = 0; gld[ref] = 0
        g[2:2 + nT] = ga_ + 2 * ridge * a; g[2 + nT:2 + 2 * nT] = gd_ + 2 * ridge * d
        g[2 + 2 * nT:2 + 2 * nT + nL] = gla; g[2 + 2 * nT + nL:] = gld
        return nll, g
    x0 = np.zeros(2 + 2 * nT + 2 * nL); x0[0] = math.log(1.3); x0[1] = 0.2
    r = minimize(f, x0, jac=True, method="L-BFGS-B", options={"maxiter": 3000})
    if not r.success or not np.all(np.isfinite(r.x)) or not np.isfinite(r.fun):
        raise RuntimeError(f"Poisson fit failed as of {asof}: {r.message}")
    mu, hadv, a, d, la, ld = unpack(r.x); la = la - la[ref]; ld = ld - ld[ref]
    def lam(h, aw, lgh, lga):
        i, j = ti.get(h), ti.get(aw)
        if i is None or j is None: return None
        Li, Lj = li.get(tl.get(h, lgh), li.get(lgh)), li.get(tl.get(aw, lga), li.get(lga))
        if Li is None or Lj is None: return None
        return (math.exp(mu + hadv + la[Li] + a[i] - ld[Lj] - d[j]), math.exp(mu + la[Lj] + a[j] - ld[Li] - d[i]))
    return lam

def predict(folder, out, half, ridge, start="2024-08-01", step=14, sot=0.0):
    rows = load(folder)
    if not rows:
        raise ValueError(f"No usable historical matches found in {folder!r}; check the CSV files and their contents")
    t = dt.date.fromisoformat(start); end = dt.date.fromisoformat(rows[-1]["d"]) + dt.timedelta(days=1); preds = []
    while t < end:
        t2 = t + dt.timedelta(days=step)
        tr = [m for m in rows if (t - dt.timedelta(days=3 * 365)).isoformat() <= m["d"] < t.isoformat()]
        team_lg = {}
        for m in tr:  # each team's most recent league
            team_lg[m["h"]] = m["lg"]; team_lg[m["a"]] = m["lg"]
        te = [m for m in rows if t.isoformat() <= m["d"] < t2.isoformat()]
        if te:
            if not tr:
                raise ValueError(f"Cannot predict matches from {t}: no historical training matches exist before this date")
            lam = fit(tr, t, half, ridge, team_lg, sot)
            for m in te:
                L = lam(m["h"], m["a"], m["lg"], m["lg"])
                if L: preds.append({**m, "lh": round(L[0], 4), "la": round(L[1], 4), "nh": sum(1 for x in tr[-4000:] if m["h"] in (x["h"], x["a"])), "na": sum(1 for x in tr[-4000:] if m["a"] in (x["h"], x["a"]))})
        print(t, len(te), file=sys.stderr); t = t2
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(preds, fh)
    print("predictions", len(preds))

# ---------- scoring ----------
F = [math.factorial(k) for k in range(11)]
def grid(lh, la, rho):
    ph = [math.exp(-lh) * lh ** k / F[k] for k in range(11)]; pa = [math.exp(-la) * la ** k / F[k] for k in range(11)]
    g = [[ph[i] * pa[j] for j in range(11)] for i in range(11)]
    g[0][0] *= max(0, 1 - lh * la * rho); g[0][1] *= 1 + lh * rho; g[1][0] *= 1 + la * rho; g[1][1] *= 1 - rho
    t = sum(map(sum, g)); return [[v / t for v in r] for r in g]
def mk(lh, la, rho):
    g = grid(lh, la, rho)
    H = sum(g[i][j] for i in range(11) for j in range(i)); D = sum(g[i][i] for i in range(11))
    o25 = sum(g[i][j] for i in range(11) for j in range(11) if i + j > 2)
    return [H, D, 1 - H - D], o25
def devig(o):
    if not o: return None
    v = [1 / x for x in o]; s = sum(v); return [x / s for x in v]
def outc(m): return 0 if m["hg"] > m["ag"] else 1 if m["hg"] == m["ag"] else 2
def ll3(p, o): return -math.log(max(p[o], 1e-9))
def rps(p, o):
    y = [1 if i == o else 0 for i in range(3)]; c1 = p[0] - y[0]; c2 = p[0] + p[1] - y[0] - y[1]; return (c1 * c1 + c2 * c2) / 2
def logit(p): p = min(max(p, 1e-6), 1 - 1e-6); return math.log(p / (1 - p))

def fit_rho(rows):
    """Fit Dixon-Coles rho on the supplied training rows only."""
    if not rows:
        raise ValueError("Cannot fit Dixon-Coles rho without training matches")
    best = max(
        ((round(float(r), 2), sum(math.log(max(grid(m["lh"], m["la"], r)[min(m["hg"], 10)][min(m["ag"], 10)], 1e-12)) for m in rows))
         for r in np.arange(-0.3, 0.31, 0.02)),
        key=lambda item: item[1],
    )
    return best[0]

def report(path, rho=None):
    with open(path, encoding="utf-8") as fh:
        P = json.load(fh)
    P = sorted((m for m in P if m["pc"] and m["po"]), key=lambda m: m["d"])
    if len(P) < 4:
        raise ValueError("At least four matches with opening and closing odds are required")
    half = len(P) // 2
    rho = fit_rho(P[:half]) if rho is None else rho
    print(f"Dixon-Coles rho fitted on first {half} matches only: {rho}  (app uses 0.22)")
    for m in P:
        m["pm"], m["o25"] = mk(m["lh"], m["la"], rho); m["pm22"], _ = mk(m["lh"], m["la"], 0.22)
        m["ppo"], m["ppc"] = devig(m["po"]), devig(m["pc"]); m["y"] = outc(m)
    E = P[half:]
    n = len(E)
    def score(key): return sum(ll3(m[key], m["y"]) for m in E) / n, sum(rps(m[key], m["y"]) for m in E) / n
    print(f"\n1X2 holdout on later {n} games (lower is better):  log loss | RPS")
    for k, lab in (("pm", f"model (rho {rho})"), ("pm22", "model (rho 0.22, as app)"), ("ppo", "Pinnacle opening"), ("ppc", "Pinnacle closing")):
        a, b = score(k); print(f"  {lab:28} {a:.4f} | {b:.4f}")
    # 2. blend weight: p ∝ model^w * pin^(1-w) (log-linear pool), fitted on the first half, tested on the second
    def pool(m, w, key="ppo"):
        v = [math.exp(w * math.log(max(m["pm"][i], 1e-9)) + (1 - w) * math.log(max(m[key][i], 1e-9))) for i in range(3)]; s = sum(v); return [x / s for x in v]
    def lin(m, w, key="ppo"): return [w * m["pm"][i] + (1 - w) * m[key][i] for i in range(3)]
    ws = [i / 20 for i in range(21)]
    tr = min(ws, key=lambda w: sum(ll3(pool(m, w), m["y"]) for m in P[:half]) / half)
    print(f"\nBest model weight vs Pinnacle OPENING (log-linear pool, fitted on first {half} games): {tr}")
    for w in sorted({0.0, tr, 0.5, 1.0}):
        print(f"  weight {w:.2f}: holdout log loss {sum(ll3(pool(m, w), m['y']) for m in E) / n:.4f}   linear pool {sum(ll3(lin(m, w), m['y']) for m in E) / n:.4f}")
    # 3. Proper scoring and reliability diagnostics on the untouched holdout.
    from calibration_metrics import multiclass_brier, reliability
    outcomes = [m["y"] for m in E]
    forecasts = (("model", "pm"), ("Pinnacle opening", "ppo"), ("Pinnacle closing", "ppc"))
    print(f"\nCalibration diagnostics on the same {n} holdout games (lower Brier/ECE is better):")
    for label, key in forecasts:
        probs = [m[key] for m in E]
        print(f"  {label:16} multiclass Brier {multiclass_brier(probs, outcomes):.4f}")
        for i, lab in enumerate(("home", "draw", "away")):
            diag = reliability([p[i] for p in probs], [1 if y == i else 0 for y in outcomes])
            print(f"    {lab:5} Brier {diag['brier']:.4f}  ECE({diag['bins']} bins) {diag['ece']:.4f}  forecast {diag['mean_probability']:.3f}  observed {diag['observed_rate']:.3f}")
    # 4. over/under 2.5
    Q = [m for m in E if m["ouc"] and m["ouo"]]
    def llb(p, y): return -math.log(max(p if y else 1 - p, 1e-9))
    yo = lambda m: m["hg"] + m["ag"] > 2
    if Q:
        print(f"\nOver 2.5 on {len(Q)} games: model {sum(llb(m['o25'], yo(m)) for m in Q) / len(Q):.4f}  Pinnacle open {sum(llb(devig(m['ouo'])[0], yo(m)) for m in Q) / len(Q):.4f}  close {sum(llb(devig(m['ouc'])[0], yo(m)) for m in Q) / len(Q):.4f}  coin-flip {math.log(2):.4f}")
    else:
        print("\nOver 2.5 comparison skipped: no holdout matches have both opening and closing totals odds.")
    # 5. value bets: app rule (50/50 of model and Pinnacle opening, skip if >12 pts apart, EV>=3%, cons>=30%) vs alternatives
    def sim(label, pf, price, minev=0.03, gap=0.12, minp=0.30):
        nb = pl = clv = 0; stake = 1
        for m in E:
            od = m.get(price)
            if not od: continue
            best = None
            for i in range(3):
                pp = m["ppo"][i]; mp = m["pm"][i]
                if abs(mp - pp) > gap: continue
                c = pf(m, i); ev = c * od[i] - 1
                if ev < minev or c < minp: continue
                if not best or ev > best[0]: best = (ev, i)
            if not best: continue
            i = best[1]; nb += 1; pl += stake * (od[i] - 1) if m["y"] == i else -stake; clv += od[i] * m["ppc"][i] - 1
        if nb: print(f"  {label:58} bets {nb:5}  ROI {100 * pl / nb:+6.2f}%  avg CLV vs Pinnacle close {100 * clv / nb:+5.2f}%")
        else: print(f"  {label:58} no bets")
    print("\nValue-bet simulation, 1 unit flat stakes, 1X2 only. 'Max' = best price across ~40 books (optimistic); B365 = a typical soft book.")
    for price in ("b365", "mx"):
        sim(f"app rule (50/50 model+Pinnacle) at {price}", lambda m, i: (m["pm"][i] + m["ppo"][i]) / 2, price)
        sim(f"fitted pool w={tr} at {price}", lambda m, i: pool(m, tr)[i], price)
        sim(f"market only (Pinnacle open, no model) at {price}", lambda m, i: m["ppo"][i], price, gap=9)
        sim(f"fitted pool w={tr}, EV>=5% at {price}", lambda m, i: pool(m, tr)[i], price, minev=0.05)
    # 6. accumulators: average Bet365 margin and what a 5-leg slip of favourites returns
    mg = [sum(1 / x for x in m["b365"]) - 1 for m in E if m["b365"]]
    if mg:
        avg_margin = float(np.mean(mg))
        print(f"\nBet365 average 1X2 margin {100 * avg_margin:.1f}%  ->  a 5-leg slip keeps about {100 * (1 / (1 + avg_margin)) ** 5:.0f}% of fair value")
    else:
        print("\nBet365 margin analysis skipped: no holdout matches have complete Bet365 1X2 odds.")
    byday = {}
    for m in E:
        if m["b365"]:
            i = max(range(3), key=lambda k: m["pm"][k]); byday.setdefault(m["d"], []).append((m["pm"][i], m["b365"][i], m["y"] == i, m["ppc"][i]))
    n5 = pl5 = w5 = 0
    for d, L in byday.items():
        if len(L) < 5: continue
        L = sorted(L, reverse=True)[:5]; od = np.prod([x[1] for x in L]); win = all(x[2] for x in L)
        n5 += 1; w5 += win; pl5 += (od - 1) if win else -1
    print(f"Daily 5-fold of the model's 5 strongest 1X2 picks at Bet365: {n5} slips, won {w5} ({100 * w5 / max(n5, 1):.0f}%), ROI {100 * pl5 / max(n5, 1):+.1f}%")

if __name__ == "__main__":
    a = sys.argv
    opt = lambda k, d: float(a[a.index(k) + 1]) if k in a else d
    try:
        if len(a) < 2:
            raise ValueError("usage: fdbacktest.py predict <csv-folder> <output.json> | report <predictions.json>")
        if a[1] == "predict" and len(a) >= 4:
            predict(a[2], a[3], opt("--half", 180.0), opt("--ridge", 3.0), step=int(opt("--step", 14)), sot=opt("--sot", 0.0))
        elif a[1] == "report" and len(a) >= 3:
            report(a[2], None if "--rho" not in a else opt("--rho", 0))
        else:
            raise ValueError("usage: fdbacktest.py predict <csv-folder> <output.json> | report <predictions.json>")
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        sys.exit(f"error: {exc}")
