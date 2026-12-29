#!/usr/bin/env python3
"""Matchday Predictor - corners, cards and goal scorers from API-Football (free plan).

Free-plan limits: 100 requests/day, 10/minute, dates only yesterday..tomorrow,
season-wide endpoints only for 2022-2024. Fixture-id endpoints work for current games,
so we collect our own per-match records every day and build ratings from them.

Key: environment variable AF_KEY. Never print it.

Store: <db> is a base path; files <db>.fx.json and <db>.pl.json.

Commands
  collect  <db> <date> [<date> ...] [--floor 8]   fetch finished games + their stats/players
  seed     <db.json>                                     one-off: 2024-25 top scorers as a prior
  predict  <db.json> <today> <today.json> <out.json>     today.json = [[id, lg, h, a], ...]
  grade    <db.json> <day.json> <out.json>               day.json = [[id, date, lg, h, a], ...]
"""
import json, math, os, sys, time, unicodedata, difflib, urllib.request, urllib.parse

BASE = "https://v3.football.api-sports.io"
LEAGUES = {2: "Champions League", 39: "Premier League", 140: "La Liga", 135: "Serie A", 78: "Bundesliga",
           61: "Ligue 1", 40: "Championship", 88: "Eredivisie", 94: "Primeira Liga", 203: "Süper Lig"}
LG_ID = {v: k for k, v in LEAGUES.items()}
TOP = {2, 39, 140, 135, 78, 61}                     # leagues where we also collect players (scorers)
CUPS = {3, 848, 45, 48, 143, 137, 81, 66, 96, 90}   # extra team data only (corners/cards)
KEEP_DAYS = 110
REMAINING = [None]
LAST_CALL = [0.0]


STOP = [None]


def api(path, **q):
    key = os.environ.get("AF_KEY")
    if not key:
        sys.exit("AF_KEY not set")
    wait = 6.5 - (time.time() - LAST_CALL[0])
    if wait > 0:
        time.sleep(wait)
    url = BASE + path + ("?" + urllib.parse.urlencode(q) if q else "")
    req = urllib.request.Request(url, headers={"x-apisports-key": key})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                LAST_CALL[0] = time.time()
                rem = r.headers.get("x-ratelimit-requests-remaining")
                if rem is not None:
                    REMAINING[0] = int(rem)
                d = json.loads(r.read().decode())
                if d.get("errors") and "rateLimit" in str(d["errors"]):
                    time.sleep(20); continue
                e = d.get("errors")
                if e and any(k in str(e) for k in ("suspended", "requests", "token", "access")):
                    STOP[0] = str(list(e.values())[0] if isinstance(e, dict) else e)
                return d
        except Exception as e:
            err = e
            time.sleep(5)
    print("request failed:", path, type(err).__name__)
    return {"errors": {"fail": str(type(err).__name__)}, "response": []}


def load(p):
    """p is a base path: <p>.fx.json holds games + pending, <p>.pl.json holds players + seed."""
    d = {}
    for part in ("fx", "pl"):
        f = f"{p}.{part}.json"
        if os.path.exists(f):
            with open(f) as fh:
                x = json.load(fh)
            if isinstance(x, dict) and "data" in x and isinstance(x["data"], dict) and len(x) <= 4:
                x = x["data"]
            d.update(x)
    d.setdefault("fx", {})      # fid -> game row
    d.setdefault("pend", [])    # [fid, need players]
    d.setdefault("pl", {})      # pid -> [name, team id, goals, minutes, apps, last date, [last 5 minutes]]
    d.setdefault("seed", {})    # pid -> [goals, minutes] from 2024-25
    return d


def save(d, p):
    with open(f"{p}.fx.json", "w") as f:
        json.dump({"fx": d["fx"], "pend": d["pend"]}, f, separators=(",", ":"), ensure_ascii=False)
    with open(f"{p}.pl.json", "w") as f:
        json.dump({"pl": d["pl"], "seed": d["seed"]}, f, separators=(",", ":"), ensure_ascii=False)
    for part in ("fx", "pl"):
        size = os.path.getsize(f"{p}.{part}.json")
        if size > 230000:
            print(f"WARNING {part} store is {size // 1024} KB, near the 256 KB limit")


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " ").replace(".", " ").replace("-", " ").replace("'", "")
    stop = {"fc", "cf", "ac", "sc", "afc", "ssc", "club", "cd", "ud", "rc", "as", "ogc", "vfl", "vfb", "tsg", "sv",
            "fk", "sk", "bk", "1", "de", "the", "calcio", "hotspur", "albion", "and", "us", "ss", "rcd", "sad", "ca"}
    alias = {"man": "manchester", "utd": "united", "internazionale": "inter", "munchen": "bayern", "munich": "bayern",
             "spurs": "tottenham", "wolves": "wolverhampton", "psg": "paris", "atletico": "atletico",
             "monchengladbach": "gladbach", "nottm": "nottingham", "forest": "nottingham", "sporting": "sporting",
             "leverkusen": "leverkusen", "bayer": "leverkusen", "saint": "st", "germain": "paris"}
    out = []
    for w in s.split():
        if w in stop:
            continue
        out.append(alias.get(w, w))
    return " ".join(out)


def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0
    if a == b:
        return 1
    ta, tb = set(a.split()), set(b.split())
    ov = len(ta & tb) / max(1, min(len(ta), len(tb)))
    return max(difflib.SequenceMatcher(None, a, b).ratio(), 0.6 + 0.4 * ov if ov else 0, 0.9 if (a in b or b in a) else 0)


def match_fixture(h, a, cands):
    """cands: list of (key, home name, away name). Returns best key or None."""
    best, bs = None, 0
    for k, ch, ca in cands:
        s = sim(h, ch) + sim(a, ca)
        if s > bs:
            best, bs = k, s
    return best if bs >= 1.3 else None


def stat(lst, name):
    for x in lst or []:
        if x["type"] == name:
            v = x["value"]
            if isinstance(v, bool):
                return None
            if isinstance(v, (int, float)):
                return int(v) if math.isfinite(v) and v >= 0 else None
            if isinstance(v, str):
                try:
                    n = float(v)
                    return int(n) if math.isfinite(n) and n >= 0 and n.is_integer() else None
                except ValueError:
                    return None
            return None
    return None


# ---------------------------------------------------------------- collect
def collect(dbp, dates, floor=8):
    d = load(dbp)
    pendset = {p[0] for p in d["pend"]}
    for date in dates:
        r = api("/fixtures", date=date)
        if r.get("errors"):
            print("fixtures", date, "error:", list(r["errors"].values())[0]); continue
        n = 0
        for f in r["response"]:
            lid = f["league"]["id"]
            if lid not in LEAGUES and lid not in CUPS:
                continue
            if f["fixture"]["status"]["short"] not in ("FT", "AET", "PEN"):
                continue
            fid = str(f["fixture"]["id"])
            if fid in d["fx"] or fid in pendset:
                continue
            d["fx"][fid] = {"d": f["fixture"]["date"][:10], "l": lid, "hi": f["teams"]["home"]["id"],
                            "ai": f["teams"]["away"]["id"], "hn": f["teams"]["home"]["name"],
                            "an": f["teams"]["away"]["name"], "g": [f["goals"]["home"], f["goals"]["away"]],
                            "ht": [f["score"]["halftime"]["home"], f["score"]["halftime"]["away"]]}
            d["pend"].append([fid, lid in TOP])
            pendset.add(fid); n += 1
        print(f"{date}: {n} new finished games in our leagues/cups")
    # priority: league stats (top first), top players, cup stats
    def pri(p):
        lid = d["fx"].get(p[0], {}).get("l", 0)
        return (0 if lid in TOP else 1 if lid in LEAGUES else 2)
    d["pend"].sort(key=pri)
    done_s = done_p = 0
    left = []
    for p in d["pend"]:
        fid, needp = p[0], p[1]
        row = d["fx"].get(fid)
        if row is None:
            continue
        if STOP[0] or (REMAINING[0] is not None and REMAINING[0] <= floor):
            left.append(p); continue
        if "c" not in row:
            r = api("/fixtures/statistics", fixture=fid, half="true")
            if r.get("errors"):
                left.append(p); continue
            resp = r.get("response") or []
            if len(resp) == 2:
                H, A = resp
                if H["team"]["id"] != row["hi"]:
                    H, A = A, H
                row["c"] = [stat(H["statistics"], "Corner Kicks"), stat(A["statistics"], "Corner Kicks"),
                            stat(H.get("statistics_1h"), "Corner Kicks"), stat(A.get("statistics_1h"), "Corner Kicks")]
                def card_total(stats):
                    if stats is None:
                        return None
                    yellow, red = stat(stats, "Yellow Cards"), stat(stats, "Red Cards")
                    return yellow + red if yellow is not None and red is not None else None
                row["k"] = [card_total(H["statistics"]), card_total(A["statistics"]),
                            card_total(H.get("statistics_1h")), card_total(A.get("statistics_1h"))]
                if row["c"][0] is None:
                    row["c"] = None
                done_s += 1
            else:
                row["c"] = None; row["k"] = None   # no coverage for this game
        if needp and "s" not in row:
            if REMAINING[0] is not None and REMAINING[0] <= floor:
                left.append(p); continue
            r = api("/fixtures/players", fixture=fid)
            if r.get("errors"):
                left.append(p); continue
            resp = r.get("response") or []
            sc = []
            for t in resp:
                tid = t["team"]["id"]
                for q in t["players"]:
                    s = q["statistics"][0]
                    mins = s["games"]["minutes"] or 0
                    g = s["goals"]["total"] or 0
                    if mins <= 0:
                        continue
                    pid = str(q["player"]["id"])
                    if pid not in d["pl"] and not g and pid not in d["seed"]:
                        continue   # only track players who have scored (or were top scorers last season)
                    pl = d["pl"].get(pid) or [q["player"]["name"], tid, 0, 0, 0, "", []]
                    pl[0], pl[1] = q["player"]["name"], tid
                    pl[2] += g; pl[3] += mins; pl[4] += 1; pl[5] = row["d"]
                    pl[6] = (pl[6] + [mins])[-5:]
                    d["pl"][pid] = pl
                    if g:
                        sc.append(q["player"]["name"])
            row["s"] = sc if resp else None
            done_p += 1
    d["pend"] = left
    # prune old
    cut = time.strftime("%Y-%m-%d", time.gmtime(time.time() - KEEP_DAYS * 86400))
    d["fx"] = {k: v for k, v in d["fx"].items() if v["d"] >= cut}
    old = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 4 * 86400))
    for v in d["fx"].values():          # names only needed for grading recent games
        if v["d"] < old:
            v.pop("hn", None); v.pop("an", None); v.pop("ht", None)
    cutp = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 60 * 86400))
    d["pl"] = {k: v for k, v in d["pl"].items() if v[5] >= cutp}
    save(d, dbp)
    print(f"stats fetched {done_s}, player sheets {done_p}, still pending {len(left)}, games stored {len(d['fx'])}, players {len(d['pl'])}")
    print("api requests left today:", REMAINING[0])
    if STOP[0]:
        print("API-FOOTBALL PROBLEM:", STOP[0])


def seed(dbp):
    d = load(dbp)
    for lid in (39, 140, 135, 78, 61):
        r = api("/players/topscorers", league=lid, season=2024)
        for q in r.get("response", []):
            s = q["statistics"][0]
            d["seed"][str(q["player"]["id"])] = [s["goals"]["total"] or 0, s["games"]["minutes"] or 0]
    save(d, dbp)
    print("seeded", len(d["seed"]), "players; requests left", REMAINING[0])


# ---------------------------------------------------------------- ratings
def ratings(d, key, half_key=True):
    """Per-league home/away means and per-team for/against indexes (shrunk), for key 'c' or 'k'."""
    lg = {}
    team = {}
    for f in d["fx"].values():
        v = f.get(key)
        if not v or v[0] is None or v[1] is None:
            continue
        L = lg.setdefault(f["l"], [0, 0, 0, 0, 0])   # home sum, away sum, n, first-half sum, n1h
        L[0] += v[0]; L[1] += v[1]; L[2] += 1
        if len(v) > 3 and v[2] is not None and v[3] is not None:
            L[3] += v[2] + v[3]; L[4] += v[0] + v[1]
        for tid, fo, ag in ((f["hi"], v[0], v[1]), (f["ai"], v[1], v[0])):
            T = team.setdefault(tid, [0, 0, 0])
            T[0] += fo; T[1] += ag; T[2] += 1
    return lg, team


DEF = {"c": (5.4, 4.5, 0.46), "k": (2.0, 2.3, 0.40)}


def lam(d, key, lid, hi, ai, rt=None):
    lg, team = rt or ratings(d, key)
    dh, da, ds = DEF[key]
    L = lg.get(lid)
    allh = sum(x[0] for x in lg.values()); alla = sum(x[1] for x in lg.values()); alln = sum(x[2] for x in lg.values())
    gh, ga = (allh / alln, alla / alln) if alln >= 20 else (dh, da)
    if L and L[2] >= 15:
        mh, ma = L[0] / L[2], L[1] / L[2]
    else:
        w = (L[2] if L else 0) / 15
        mh = (L[0] / L[2] if L and L[2] else gh) * w + gh * (1 - w)
        ma = (L[1] / L[2] if L and L[2] else ga) * w + ga * (1 - w)
    s1 = (L[3] / L[4]) if L and L[4] >= 40 else ds
    avg = (mh + ma) / 2
    K = 4.0

    def idx(tid):
        T = team.get(tid, [0, 0, 0])
        att = (T[0] + K * avg) / (T[2] + K) / avg
        dfn = (T[1] + K * avg) / (T[2] + K) / avg
        return att, dfn, T[2]
    ah, dh_, nh = idx(hi)
    aa, da_, na = idx(ai)
    return [round(mh * ah * da_, 2), round(ma * aa * dh_, 2), round(s1, 3), min(nh, na)]


def players_for(d, tid, today):
    out = []
    for pid, p in d["pl"].items():
        if p[1] != tid or p[4] < 2 or p[2] + d["seed"].get(pid, [0, 0])[0] == 0:
            continue
        # skip players not seen in the last 21 days (injured / dropped)
        if p[5] < time.strftime("%Y-%m-%d", time.gmtime(time.mktime(time.strptime(today, "%Y-%m-%d")) - 21 * 86400)):
            continue
        sg, sm = d["seed"].get(pid, [0, 0])
        sm = min(sm, 1500); sg = sg * (sm / max(1, d["seed"].get(pid, [0, 1])[1])) if sm else 0
        PRIOR_RATE, PRIOR_MIN = 0.12, 450      # goals per 90 for a typical squad player
        rate = (p[2] + sg * 0.5 + PRIOR_RATE * PRIOR_MIN / 90) / ((p[3] + sm * 0.5 + PRIOR_MIN) / 90)
        last = p[6][-5:]
        exp_min = sum(last) / len(last)
        if exp_min < 30:
            continue
        xg = rate * exp_min / 90
        if xg < 0.12:
            continue
        out.append([p[0], round(xg, 3), p[4], p[2]])
    out.sort(key=lambda x: -x[1])
    return out[:4]


# ---------------------------------------------------------------- predict / grade
def predict(dbp, today, tj, outp):
    d = load(dbp)
    ours = json.load(open(tj))
    r = api("/fixtures", date=today)
    fx = [f for f in r.get("response", []) if f["league"]["id"] in LEAGUES]
    rc, rk = ratings(d, "c"), ratings(d, "k")
    out, miss = {}, []
    for mid, lg, h, a in ours:
        lid = LG_ID.get(lg)
        cands = [(i, f["teams"]["home"]["name"], f["teams"]["away"]["name"]) for i, f in enumerate(fx) if f["league"]["id"] == lid]
        i = match_fixture(h, a, cands)
        if i is None:
            miss.append(f"{h} v {a}"); continue
        f = fx[i]
        hi, ai = f["teams"]["home"]["id"], f["teams"]["away"]["id"]
        x = {"fid": f["fixture"]["id"], "c": lam(d, "c", lid, hi, ai, rc), "k": lam(d, "k", lid, hi, ai, rk)}
        if lid in TOP:
            sh, sa = players_for(d, hi, today), players_for(d, ai, today)
            if sh or sa:
                x["sc"] = [[p[0], 0, p[1], p[2]] for p in sh] + [[p[0], 1, p[1], p[2]] for p in sa]
        out[mid] = x
    json.dump(out, open(outp, "w"), ensure_ascii=False)
    print(f"extras for {len(out)} of {len(ours)} games; requests left {REMAINING[0]}")
    if miss:
        print("UNMATCHED (api-football):", "; ".join(miss))


def grade(dbp, dj, outp):
    d = load(dbp)
    ours = json.load(open(dj))
    out = {}
    for mid, date, lg, h, a in ours:
        lid = LG_ID.get(lg)
        cands = [(k, f["hn"], f["an"]) for k, f in d["fx"].items() if f["l"] == lid and f["d"] in (date, shift(date, 1), shift(date, -1))]
        k = match_fixture(h, a, cands)
        if not k:
            continue
        f = d["fx"][k]
        x = {}
        if f.get("c"):
            x["c"] = f["c"]
        if f.get("k"):
            x["k"] = f["k"]
        if f.get("s") is not None:
            x["s"] = f["s"]
        if x:
            out[mid] = x
    json.dump(out, open(outp, "w"), ensure_ascii=False)
    print(f"graded extras for {len(out)} of {len(ours)} games")


def shift(date, n):
    t = time.mktime(time.strptime(date, "%Y-%m-%d")) + n * 86400 + 43200
    return time.strftime("%Y-%m-%d", time.gmtime(t))


if __name__ == "__main__":
    a = sys.argv[1:]
    floor = 8
    if "--floor" in a:
        i = a.index("--floor"); floor = int(a[i + 1]); del a[i:i + 2]
    if not a:
        sys.exit(__doc__)
    c = a[0]
    if c == "collect":
        collect(a[1], a[2:], floor)
    elif c == "seed":
        seed(a[1])
    elif c == "predict":
        predict(a[1], a[2], a[3], a[4])
    elif c == "grade":
        grade(a[1], a[2], a[3])
    else:
        sys.exit(__doc__)
