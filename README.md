# Matchday Predictor

Honest football tips from our own model. Daily slips (Safe 5, 3 Direct wins, Big 10), single tips by category,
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
| `odds/odds.py` | Talks to The Odds API: today's odds (Pinnacle, 1xBet, best price), extra leagues, scores, closing odds. Has a credit guard. |
| `tasks/` | What the daily scheduled tasks do, so they can be rebuilt. |

### How a tip is made (in the app)
1. Expected goals for each team come from `model.py` (or from the market when a team has too little data).
2. Every scoreline's chance is worked out (Poisson + low-score correction), then each tip type is calibrated.
3. Categories pick the strongest tips; slips multiply their chances; value bets blend our model with Pinnacle and compare with 1xBet.

### Data and privacy
- The phone app only **reads** public match data from Supabase (read-only key). Nobody can change it from the app.
- Your bets and bankroll stay **on your phone** (or in your private Claude account in the Claude version).
- No secret keys are stored in this repository.

Probabilities, not guarantees. No tip is ever "fixed" or certain. Bet only what you can afford to lose.
