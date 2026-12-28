# Matchday Predictor

Honest football tips from our own model. Daily slips (Safe 5, 2 Direct wins, BTTS 3, Big 10), single tips by category,
value bets against real bookmaker odds, and a history where every tip is graded — losses included.

**Install on your phone:** open the app's GitHub Pages address in Chrome (Android) or Safari (iPhone) →
menu → *Add to Home screen / Install app*. It gets the football logo and opens full-screen like a normal app.

## How it fits together

```
 sports data feed ─┐                       ┌─> Claude artifact (private copy of the app)
 The Odds API ─────┼─> morning task 07:41 ─┤
 openfootball ─────┘   (runs model.py,     └─> Supabase tables mp_days / mp_results / mp_system
 (match history)        odds.py)                      │
                                                      └─> docs/ app on GitHub Pages (phone install)
```

| Folder | What it is |
|---|---|
| `docs/` | The app itself: one page (`index.html`), install files (`manifest.webmanifest`, `sw.js`) and icons. GitHub Pages serves this folder. |
| `model/model.py` | The prediction model. Gives every team attack and defence ratings from ~15,000 past results (recent games count more), fills missing weeks from league tables, and outputs expected goals for each game. |
| `model/calib*.py`, `cal2.json` | Calibration: checks the model against 2,679 past games so a tip shown as 75% really wins ~75%. Also the low-score (0–0, 1–1) correction. |
| `model/gaptest.py`, `backfill.py` | Tests: what happens when data is missing, and the 4–8 Dec test run. |
| `model/fdbacktest.py`, `fdcalib.py`, `cal_fd.json` | Walk-forward backtest against real Pinnacle opening/closing odds (football-data.co.uk, 13 leagues), and the calibration refit from it. See *Backtest* below. |
| `stats/fdstats.py` | Downloads the football-data.co.uk match sheets: corners and cards, and complete results for the goals model. Links feed club names to sheet names. |
| `stats/protips_test.py` | Re-runs the past-game tests and the slip simulations behind the app's **Pro tips** page. |
| `odds/odds.py` | Talks to The Odds API: today's odds (Pinnacle, 1xBet, best price), extra leagues, scores, closing odds. Has a credit guard. |
| `tasks/` | What the daily scheduled tasks do, so they can be rebuilt. |

### How a tip is made (in the app)
1. Expected goals for each team come from `model.py` (or from the market when a team has too little data).
2. Every scoreline's chance is worked out (Poisson + low-score correction), then each tip type is calibrated.
3. Categories pick the strongest tips; slips multiply their chances. Value bets take Pinnacle's no-margin price as the fair chance and compare it with 1xBet / the best price; our model only vetoes games where it disagrees with Pinnacle by more than 12 points.

### Backtest (December 2026)
`fdbacktest.py` refits the model every 14 days from Aug 2024 to Dec 2026 using only earlier games, and scores it on 6,717 games that have Pinnacle odds.

| 1X2, lower is better | log loss | RPS |
|---|---|---|
| Our model (Dixon-Coles rho −0.04) | 1.0119 | 0.2058 |
| Our model with rho +0.22 (old setting) | 1.0277 | 0.2071 |
| Pinnacle opening | 0.9898 | 0.1992 |
| Pinnacle closing | 0.9870 | 0.1984 |

- **Pinnacle is clearly sharper than our model**, and the best blend weight for our model is 0: it adds nothing to 1X2 where Pinnacle has a price. Over 2.5 goals: model 0.684, Pinnacle 0.676 (coin flip 0.693).
- **Value bets:** the old 50/50 blend lost 13% at Bet365 (759 bets, CLV −6%). Pinnacle's price against Bet365 made +1.5% (57 bets, CLV +1.3%); against the best price across all books, +8 to +9% (about 260 bets, CLV +3.7%; best prices include exchanges and stale quotes, so real returns are lower). Good value is rare: expect a bet every few days, not several a day.
- **Rho was the wrong sign.** Fitted by likelihood it is −0.04 (the literature finds about −0.13 in a single league); +0.22 made 0–0 and 1–1 too rare. `cal_fd.json` refits the per-tip calibration with rho −0.04 on 11,308 games; on the later half it beats the current calibration (total log loss 8.574 vs 8.605, mostly draws, team-to-score and half-time 0–0).
- **Accumulators lose by design:** Bet365's 1X2 margin averages 6.3%, so a 5-leg slip keeps about 74% of fair value. A daily 5-fold of the model's strongest results won 14% of 273 days and returned −17% to −23%.
- Tuning: half-life 270 days beats 180 slightly (1.0110 vs 1.0119); ridge 3 is right. Learning 30% from shots on target (football-data `HST`/`AST`) helps a little more (1.0096). Neither closes the gap to Pinnacle.

### Pro tips and the Pro check
The Pro tips page holds ten rules. Eight have an outside source, and eight have a test of our own: four on 6,780 past games, two on simulated slips
(`stats/protips_test.py` re-runs both kinds), and two on the app's live record.
The **Pro check** on My slip and the slip builder applies them to each slip: number of legs, price against Pinnacle's fair price (our model only
where Pinnacle has none), stake against the money in the account, games already started, little-data teams, and raising the stake after a loss.

### Club names
Each source spells clubs its own way, and a wrong link is silent: Sporting Lisbon's result once went to Sporting Gijón, Vicenza's to Venezia, and
Manchester City was given Manchester United's corners. So a name is only linked inside its own league, never when two clubs are close, and anything
unclear is reported by the morning task instead of guessed. Checked on 28 December 2026: 180 different finished games from the feeds match the sheets
on both clubs and the score, none wrong, and all 96 clubs in the five main leagues have the same wins, draws and losses as the official tables.

### Data and privacy
- The phone app only **reads** public match data from Supabase (read-only key). Nobody can change it from the app.
- Your bets and bankroll stay **on your phone** (or in your private Claude account in the Claude version).
- No secret keys are stored in this repository.

Probabilities, not guarantees. No tip is ever "fixed" or certain. Bet only what you can afford to lose.
