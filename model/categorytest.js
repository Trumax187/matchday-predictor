#!/usr/bin/env node
/* Runs the app's own categories on past games: how often did each one say, and how often did it win?

   python3 fdbacktest.py predict <csv folder> preds.json      # walk-forward predictions, see fdbacktest.py
   node categorytest.js ../docs/index.html preds.json cal_fd.json [from YYYY-MM-DD]

   For a fair test of a calibration, fit it on early games only (fdcalib.py on a cut preds.json) and pass a later start date. */
"use strict";
const fs = require("fs"), path = require("path"), { loadApp } = require(path.join(__dirname, "..", "picks", "savepicks.js"));
const [page, predsFile, calFile, from = ""] = process.argv.slice(2);
if (!calFile) { console.error("usage: node categorytest.js index.html preds.json cal.json [from date]"); process.exit(1); }
const LG = { "en.1": "Premier League", "en.2": "Championship", "es.1": "La Liga", "it.1": "Serie A", "de.1": "Bundesliga", "fr.1": "Ligue 1", "nl.1": "Eredivisie", "pt.1": "Primeira Liga", "tr.1": "Süper Lig" };
const fair = o => { const t = o.reduce((a, x) => a + 1 / x, 0); return o.map(x => 100 / x / t); };
const days = {}, res = {}, b365 = {}; let games = 0;
JSON.parse(fs.readFileSync(predsFile, "utf8")).forEach((m, i) => {
  if (!LG[m.lg] || m.d < from) return;
  const id = "m" + i, o = m.po || m.avg || m.b365, low = Math.min(m.nh, m.na) < 10; if (low && !o) return; games++;
  (days[m.d] = days[m.d] || { date: m.d, matches: [] }).matches.push({ id, t: "20:00", lg: LG[m.lg], h: m.h, a: m.a, p: o ? fair(o) : [40, 27, 33], lh: m.lh, la: m.la, low,
    od: m.po && m.b365 ? { pin: m.po, x1: m.b365, best: m.mx, bestbk: ["best", "best", "best"], ou: m.ouo ? { pin: m.ouo, x1: null, best: m.oum } : null } : null });
  res[id] = { h: m.hg, a: m.ag }; if (m.hh != null) { res[id].hh = m.hh; res[id].ha = m.ha; } b365[id] = m.b365;
});
const app = loadApp(page), pc = x => (100 * x).toFixed(1) + "%";
app.setResults(res); app.useCal(JSON.parse(fs.readFileSync(calFile, "utf8"))); app.setDays(Object.values(days));
console.log(`${games} games on ${Object.keys(days).length} days`);
for (const C of app.CATS) {
  let w = 0, n = 0, said = 0, sw = 0, sn = 0; const ret = [];
  for (const d of app.days()) {
    const T = app.tipsFor(C, d); if (!T.length) continue; let ok = true, odds = 1;
    for (const x of T) { const h = app.hit(x.t.k, res[x.m.id]); if (h === null) continue; n++; said += x.t.p; h ? w++ : ok = false;
      if (C.k == "wins3") { const o = b365[x.m.id]; odds *= o ? o[x.t.k == "1" ? 0 : 2] : NaN; } }
    if (C.slip && T.length >= C.slip[0]) { sn++; if (ok) sw++; if (odds > 1) ret.push(ok ? odds - 1 : -1); }
  }
  if (!n) continue;
  const avg = ret.reduce((a, x) => a + x, 0) / ret.length, se = Math.sqrt(ret.reduce((a, x) => a + (x - avg) ** 2, 0) / (ret.length - 1) / ret.length);
  console.log(`${C.t.padEnd(17)} said ${pc(said / n)}  won ${pc(w / n)}  (${w}/${n} tips)` + (C.slip ? `  full slips won ${sw}/${sn} days (${pc(sw / sn)})` : "") + (ret.length ? `, return at Bet365 ${pc(avg)} +/- ${pc(1.96 * se)}` : ""));
}
