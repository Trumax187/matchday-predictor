# Scheduled tasks

These run in Claude as scheduled tasks. Their full prompts live in Claude; this is the plan so they can be rebuilt.
The Odds API key is **not** stored here. Where a step needs it, use `ODDS_KEY=<your key>`.

## Morning update — every day 07:41 Lusaka
0. Setup: write `system/model`, `system/odds`, `system/fdstats` and `system/picks` code to files (from the app database), `system/cal` to `cal.json`, and download this repo's `docs/index.html` as `page.html`; `fdstats.py fetch` downloads the football-data.co.uk sheets.
1. Grade yesterday: main leagues from the sports data feed (with half-time), extra leagues with `odds.py scores ... --min-credits 120`. Write `results/<match id>`.
1b. Corners/cards results: `fdstats.py grade` for the last 14 days, saved as `x` on each result.
2. Learn: append finished games to `system/recent`.
3. Today's main-league fixtures from the sports feed (Champions League, Premier League, La Liga, Serie A, Bundesliga, Ligue 1).
4. Today's extra-league fixtures: `odds.py extras <today> ... --min-credits 120` (Championship, Eredivisie, Primeira Liga, Süper Lig).
5. League tables → `standings.json` (fills gaps in match history).
6. Model: after downloading openfootball, `fdstats.py merge` replaces this season's and last season's files with complete football-data results (openfootball is months behind).
   Then: download openfootball history, run `model.py --predict ... --standings standings.json`.
6b. Corners/cards predictions: `fdstats.py predict`, saved as `x` on each match (not Champions League).
7. Odds for main-league games: `odds.py fetch ... --min-credits 30`.
8. Build the day document, add the day's picks with `node savepicks.js page.html cal.json day.json HH:MM`, and save it to `days/<today>`. Picks that are already saved are never replaced.
9. Health: write `system/status` {day, at, games, withOdds, credits, graded, ok, problems}.

## Closing odds — every day 16:41 Lusaka
For today's games kicking off 20+ minutes later: `odds.py closing ... --min-credits 150`, save as `odc` on each match.
Used for closing line value (CLV) on value bets.

## Phone app data (Supabase)
Both tasks finish by copying the day, new results and the health status into Supabase
(project "Trumax187's Project", tables `mp_days`, `mp_results`, `mp_system`).
The phone app reads these with the public read-only key; only the tasks can write.
