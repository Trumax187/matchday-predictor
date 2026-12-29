"""Refit the app's per-tip calibration (system/cal) from fdbacktest.py walk-forward predictions.

  python3 fdcalib.py preds.json cal_new.json [--rho -0.04] [--old old_cal.json]
Fits Dixon-Coles rho by exact-score likelihood (unless --rho), then a Platt slope/intercept on log-odds for each
tip key the app calibrates, using the same market formulas as calib.py / the app. Validates out of sample:
fit on the first half of games, score on the second half, against the current calibration if --old is given.
"""
import json, math, sys
import numpy as np
from scipy.optimize import minimize
sys.argv, A = sys.argv[:1], sys.argv[:]
exec(open(__file__.replace("fdcalib.py", "fdbacktest.py")).read().split("if __name__")[0])

KEYS = ["1", "X", "2", "O15", "O25", "U35", "BTTS", "HS", "AS", "H15", "A15", "HT00", "HTU15", "HTX"]
FTF = {"1": lambda h, a: h > a, "X": lambda h, a: h == a, "2": lambda h, a: a > h, "O15": lambda h, a: h + a > 1, "O25": lambda h, a: h + a > 2,
       "U35": lambda h, a: h + a < 4, "BTTS": lambda h, a: h > 0 and a > 0, "HS": lambda h, a: h > 0, "AS": lambda h, a: a > 0,
       "H15": lambda h, a: h > 1, "A15": lambda h, a: a > 1, "HT00": lambda h, a: h + a == 0, "HTU15": lambda h, a: h + a < 2, "HTX": lambda h, a: h == a}

def raw(lh, la, rho):
    g = grid(lh, la, rho); S = lambda f: sum(g[i][j] for i in range(11) for j in range(11) if f(i, j))
    r = {k: S(FTF[k]) for k in KEYS if not k.startswith("HT")}
    hh, ha = lh * .45, la * .45; t = hh + ha; e = math.exp(-t)
    r["HT00"] = e; r["HTU15"] = e * (1 + t)
    r["HTX"] = sum(math.exp(-hh) * hh ** k / F[k] * math.exp(-ha) * ha ** k / F[k] for k in range(9))
    return r

def lg(p): p = min(max(p, 1e-4), 1 - 1e-4); return math.log(p / (1 - p))
def sig(z): return 1 / (1 + math.exp(-z))
def platt(X, Y):
    X, Y = np.array(X, dtype=float), np.array(Y, dtype=float)
    if len(X) < 20 or len(np.unique(Y)) < 2 or not np.all(np.isfinite(X)):
        raise ValueError("Platt calibration needs at least 20 finite observations containing both outcomes")
    f = lambda v: -np.sum(Y * np.log(np.clip(1 / (1 + np.exp(-(v[0] * X + v[1]))), 1e-9, 1)) + (1 - Y) * np.log(np.clip(1 - 1 / (1 + np.exp(-(v[0] * X + v[1]))), 1e-9, 1)))
    r = minimize(f, [1, 0])
    if not r.success or not np.all(np.isfinite(r.x)) or not np.isfinite(r.fun):
        raise RuntimeError(f"Platt calibration failed: {r.message}")
    return [round(float(r.x[0]), 3), round(float(r.x[1]), 3)]

def rows(P, rho):
    out = []
    for m in P:
        R = raw(m["lh"], m["la"], rho); y = {}
        for k in KEYS:
            if k.startswith("HT"):
                if m.get("hh") is None: continue
                y[k] = 1 if FTF[k](m["hh"], m["ha"]) else 0
            else: y[k] = 1 if FTF[k](m["hg"], m["ag"]) else 0
        out.append((R, y))
    return out

def apply(R, keys):  # as the app: 1/X/2 calibrated separately then renormalised
    c = {k: (sig(keys[k][0] * lg(R[k]) + keys[k][1]) if k in keys else R[k]) for k in KEYS}
    t = c["1"] + c["X"] + c["2"]; c["1"] /= t; c["X"] /= t; c["2"] /= t; return c

def fitkeys(D):
    """Fit only keys with enough observations and both outcomes; otherwise retain raw probabilities."""
    fitted = {}
    for k in KEYS:
        pairs = [(R[k], y[k]) for R, y in D if k in y and k in R and math.isfinite(R[k])]
        outcomes = {y for _, y in pairs}
        if len(pairs) < 20 or len(outcomes) < 2:
            continue
        fitted[k] = platt([lg(p) for p, _ in pairs], [y for _, y in pairs])
    return fitted

def score(D, keys):
    out = {}
    for k in KEYS:
        L = [(apply(R, keys)[k] if keys is not None else R[k], y[k]) for R, y in D if k in y]
        out[k] = (sum(-math.log(max(p if v else 1 - p, 1e-9)) for p, v in L) / len(L)) if L else None
    return out

if __name__ == "__main__":
    P = sorted(json.load(open(A[1])), key=lambda m: m["d"]); out = A[2]
    if len(P) < 4:
        raise ValueError("At least four walk-forward predictions are required")
    fixed_rho = float(A[A.index("--rho") + 1]) if "--rho" in A else None
    h = len(P) // 2
    # Holdout rho is estimated from training matches only; the later half remains unseen.
    rho_eval = fixed_rho if fixed_rho is not None else fit_rho(P[:h])
    print("holdout rho", rho_eval, "training games", h, "holdout games", len(P) - h)
    Dn_tr, Dn_te = rows(P[:h], rho_eval), rows(P[h:], rho_eval)
    new_half = fitkeys(Dn_tr); s_new = score(Dn_te, new_half); s_raw = score(Dn_te, None)
    if "--old" in A:
        old = json.load(open(A[A.index("--old") + 1])); s_old = score(rows(P[h:], old["rho"]), old["keys"])
    print(f"{'tip':6} {'raw':>7} {'new cal':>8}" + (f" {'current':>8}" if "--old" in A else "") + "   (log loss on the later half, lower is better)")
    fmt = lambda v: f"{v:7.4f}" if v is not None else "    n/a"
    for k in KEYS: print(f"{k:6} {fmt(s_raw[k])} {fmt(s_new[k])}" + (f" {fmt(s_old[k])}" if "--old" in A else ""))
    tot = lambda s: sum(v for v in s.values() if v is not None)
    print(f"total  {tot(s_raw):7.4f} {tot(s_new):8.4f}" + (f" {tot(s_old):8.4f}" if "--old" in A else ""))
    # After reporting the honest holdout result, refit the deployable artifact on all available history.
    rho_final = fixed_rho if fixed_rho is not None else fit_rho(P)
    D_all = rows(P, rho_final)
    keys = fitkeys(D_all)
    cal = {"rho": rho_final, "keys": keys, "n": len(P), "groups": {}, "note": f"Final per-tip calibration fitted on all {len(P):,} walk-forward games ({P[0]['d']} to {P[-1]['d']}, 13 leagues, football-data.co.uk) with Dixon-Coles rho {rho_final}. Holdout evaluation used rho {rho_eval} fitted on the first {h} games and calibration parameters fitted only on that first half; complements are 1 minus their pair."}
    json.dump(cal, open(out, "w"), indent=1); print("wrote", out)
