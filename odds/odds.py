"""Matchday Predictor odds helper (The Odds API).
Needs ODDS_KEY in the environment. Region eu. Every command prints the credits left.
  python3 -I odds.py fetch    today_odds.json odds_out.json      # odds for our fixtures [[id,"HH:MM",home,away,league],...]  (2 credits per league)
  python3 -I odds.py extras   YYYY-MM-DD extras_out.json         # today's games + odds in the extra leagues (events list is free; 2 credits per league with games)
  python3 -I odds.py scores   YYYY-MM-DD scores_out.json lg ...  # finished games of the last 2 days in those extra leagues (2 credits per league)
  python3 -I odds.py closing  today_odds.json closing_out.json   # near-kick-off Pinnacle odds for games starting 20+ minutes from now (2 credits per league)
Add --min-credits N to skip paid calls once fewer than N credits are left (the guard).
"""
import json, os, re, sys, unicodedata, difflib, urllib.request, datetime as dt
SPORT = {"ucl": "soccer_uefa_champs_league", "en.1": "soccer_epl", "es.1": "soccer_spain_la_liga",
         "it.1": "soccer_italy_serie_a", "de.1": "soccer_germany_bundesliga", "fr.1": "soccer_france_ligue_one",
         "en.2": "soccer_efl_champ", "nl.1": "soccer_netherlands_eredivisie", "pt.1": "soccer_portugal_primeira_liga",
         "tr.1": "soccer_turkey_super_league"}
EXTRA = {"en.2": "Championship", "nl.1": "Eredivisie", "pt.1": "Primeira Liga", "tr.1": "Süper Lig"}
STOP = {"fc", "cf", "afc", "sc", "ac", "ssc", "calcio", "fk", "club", "de", "cd", "rc", "ca", "ud", "sk", "sv", "tsg",
        "vfb", "vfl", "bc", "acf", "us", "as", "ogc", "rcd", "sd", "ss", "1", "04", "05", "07", "29", "1907", "1909",
        "1913", "balompie", "futbol", "seville", "sevilla", "milano", "turin", "rome", "istanbul", "linz", "munich",
        "munchen", "olympique", "stade", "racing", "real", "united", "city", "town", "hotspur", "and", "hove", "albion"}
FIX = {"inter": "internazionale", "bodoe glimt": "bodo glimt", "cologne": "koln", "monchengladbach": "gladbach",
       "borussia gladbach": "gladbach", "psg": "paris saint germain"}
LUSAKA = dt.timedelta(hours=2)
KEY = os.environ.get("ODDS_KEY", "").strip()
MINC = int(sys.argv[sys.argv.index("--min-credits") + 1]) if "--min-credits" in sys.argv else 0
state = {"left": None, "skipped": []}

def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = " ".join(t for t in re.split(r"[^a-z0-9]+", s) if t and t not in STOP)
    return FIX.get(s, s)
def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b: return 0
    if a in b or b in a: return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()
def slug(s): return re.sub(r"[^a-z0-9]", "", norm(s))[:5] or "x"
def local(iso): return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")) + LUSAKA

def get(path, paid=True):
    if paid and MINC and state["left"] is not None and state["left"] < MINC:
        state["skipped"].append(path.split("?")[0]); return None
    url = f"https://api.the-odds-api.com/v4/{path}{'&' if '?' in path else '?'}apiKey={KEY}"
    with urllib.request.urlopen(url, timeout=30) as r:
        left = r.headers.get("x-requests-remaining")
        if left is not None: state["left"] = int(float(left))
        return json.load(r)
def odds_for(lg, markets="h2h,totals"):
    return get(f"sports/{SPORT[lg]}/odds?regions=eu&markets={markets}&oddsFormat=decimal&dateFormat=iso") or []

def parse(e):
    H, A = e["home_team"], e["away_team"]
    rec = {"pin": None, "x1": None, "best": [0, 0, 0], "bestbk": ["", "", ""], "ou": None}
    ou = {}
    for b in e.get("bookmakers", []):
        for m in b["markets"]:
            if m["key"] == "h2h":
                p = {o["name"]: o["price"] for o in m["outcomes"]}
                if not all(k in p for k in (H, "Draw", A)): continue
                tri = [p[H], p["Draw"], p[A]]
                if b["key"] == "pinnacle": rec["pin"] = tri
                if b["key"] == "onexbet": rec["x1"] = tri
                for i in range(3):
                    if tri[i] > rec["best"][i]: rec["best"][i], rec["bestbk"][i] = tri[i], b["title"]
            elif m["key"] == "totals":
                if {o.get("point") for o in m["outcomes"]} != {2.5}: continue
                p = {o["name"]: o["price"] for o in m["outcomes"]}
                if "Over" not in p or "Under" not in p: continue
                ou.setdefault("best", [0, 0])
                if b["key"] == "pinnacle": ou["pin"] = [p["Over"], p["Under"]]
                if b["key"] == "onexbet": ou["x1"] = [p["Over"], p["Under"]]
                ou["best"] = [max(ou["best"][0], p["Over"]), max(ou["best"][1], p["Under"])]
    if ou: ou["line"] = 2.5; rec["ou"] = ou
    if rec["best"][0] == 0: rec["best"] = None
    return rec

def match(events, mid, t, h, a):
    """Return a confident same-day fixture match, or None if it is ambiguous."""
    ranked = []
    for e in events:
        ko = local(e["commence_time"])
        if ko.strftime("%Y-%m-%d") != mid[:10]:
            continue
        home_score = sim(h, e["home_team"])
        away_score = sim(a, e["away_team"])
        # A strong match on one team must not compensate for a poor match on the other.
        if min(home_score, away_score) < 0.65:
            continue
        score = home_score + away_score + (0.3 if ko.strftime("%H:%M") == t else 0)
        ranked.append((score, e))

    if not ranked:
        return None
    ranked.sort(key=lambda item: item[0], reverse=True)
    best_score, best_event = ranked[0]
    if best_score < 1.3:
        return None
    # If two candidates are nearly tied, do not silently attach odds to either fixture.
    if len(ranked) > 1 and best_score - ranked[1][0] < 0.15:
        return None
    return best_event

def cmd_fetch(inp, outp, closing=False):
    today = json.load(open(inp)); out = {}; ev = {}
    now = dt.datetime.now(dt.timezone.utc) + LUSAKA
    for mid, t, h, a, lg in today:
        if lg not in SPORT: continue
        if lg not in ev: ev[lg] = odds_for(lg)
        e = match(ev[lg], mid, t, h, a)
        if not e: print("no odds match:", h, "v", a); continue
        if closing:
            if local(e["commence_time"]) < now + dt.timedelta(minutes=20): continue
            r = parse(e); out[mid] = {"pin": r["pin"], "ou": {"pin": (r["ou"] or {}).get("pin")}, "at": now.strftime("%H:%M")}
        else:
            out[mid] = parse(e)
    json.dump(out, open(outp, "w")); print("matched", len(out), "of", len(today))

def cmd_extras(day, outp):
    games = []
    for lg, name in EXTRA.items():
        evs = get(f"sports/{SPORT[lg]}/events?dateFormat=iso", paid=False) or []
        if not any(local(e["commence_time"]).strftime("%Y-%m-%d") == day for e in evs): continue
        for e in odds_for(lg):
            ko = local(e["commence_time"])
            if ko.strftime("%Y-%m-%d") != day: continue
            od = parse(e); src = od["pin"] or (od["best"] if od["best"] else None)
            if not src: continue
            imp = [1 / x for x in src]; tot = sum(imp)
            games.append({"id": f"{day}-{slug(e['home_team'])}-{slug(e['away_team'])}", "t": ko.strftime("%H:%M"),
                          "lg": name, "code": lg, "h": e["home_team"], "a": e["away_team"],
                          "p": [round(100 * x / tot, 1) for x in imp], "od": od, "ev": e["id"]})
    json.dump(games, open(outp, "w")); print("extra games", len(games))

def cmd_scores(day, outp, lgs):
    res = []
    for lg in lgs:
        if lg not in SPORT: continue
        for e in get(f"sports/{SPORT[lg]}/scores?daysFrom=2&dateFormat=iso") or []:
            if not e.get("completed") or not e.get("scores"): continue
            sc = {s["name"]: s["score"] for s in e["scores"]}
            try: hg, ag = int(sc[e["home_team"]]), int(sc[e["away_team"]])
            except (KeyError, ValueError): continue
            res.append({"date": local(e["commence_time"]).strftime("%Y-%m-%d"), "code": lg, "h": e["home_team"],
                        "a": e["away_team"], "hg": hg, "ag": ag,
                        "id": f"{local(e['commence_time']).strftime('%Y-%m-%d')}-{slug(e['home_team'])}-{slug(e['away_team'])}"})
    json.dump(res, open(outp, "w")); print("finished games", len(res))

if __name__ == "__main__":
    c = sys.argv[1]
    get("sports?all=false", paid=False)
    args = [x for x in sys.argv[2:] if not x.startswith("--") and not (sys.argv[sys.argv.index(x) - 1] == "--min-credits")]
    if c == "fetch": cmd_fetch(args[0], args[1])
    elif c == "closing": cmd_fetch(args[0], args[1], closing=True)
    elif c == "extras": cmd_extras(args[0], args[1])
    elif c == "scores": cmd_scores(args[0], args[1], args[2:])
    print("credits left", state["left"], "| skipped by guard:", state["skipped"] or "none")
