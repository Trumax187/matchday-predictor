#!/usr/bin/env node
/* Saves a day's tips into its day document, so the app's record can't change later.

   node savepicks.js <index.html> <cal.json> <day.json> <HH:MM> [--late]

   <index.html>  the app page (docs/index.html): its own code makes the picks, so they are always what the app shows
   <cal.json>    the percentages setting (system/cal in the app database)
   <day.json>    the day document {date, matches:[...], tb}; the "picks" field is added to this file
   <HH:MM>       the time now in Lusaka
   --late        for days saved after their games: the app then does not say "saved HH:MM"

   Picks that were saved before are never replaced. Exit code 1 = nothing was saved. */
"use strict";
const fs = require("fs"), vm = require("vm");

function loadApp(pageFile) {
  const html = fs.readFileSync(pageFile, "utf8");
  const code = [...html.matchAll(/<script>\n(\{[\s\S]*?\n\})\n<\/script>/g)].map(x => x[1]).pop();
  if (!code) throw new Error("the app's code was not found in " + pageFile);
  const els = {}, el = () => ({ innerHTML: "", textContent: "", hidden: false, style: {}, dataset: {}, addEventListener() {}, setAttribute() {} });
  const box = {
    console, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, scrollTo() {},
    localStorage: { getItem: () => null, setItem() {} }, location: { hash: "", pathname: "/", protocol: "file:" },
    history: { replaceState() {}, pushState() {}, back() {} }, navigator: {},
    document: { getElementById: id => els[id] || (els[id] = el()), createElement: el, body: { appendChild() {} }, visibilityState: "hidden", addEventListener() {} },
  };
  box.window = { addEventListener() {}, scrollTo() {}, claude: { use: async () => null } };   // "claude" present: the page then skips its own data loading
  let app = null;
  box.mdpExport = a => { app = a; };
  vm.runInNewContext(code, box, { filename: "index.html" });
  if (!app || !app.dayPicks) throw new Error("this version of the app has no mdpExport hook");
  return app;
}

function savePicks(app, cal, day, at, late) {
  app.useCal(cal);
  app.setDays([day]);
  const d = app.days()[0];
  if (d.date !== day.date) throw new Error("the day document was not accepted");
  const first = d.matches.map(m => m.t).filter(Boolean).sort()[0] || "99:99";
  return app.dayPicks(d, late ? "" : at, late || at >= first);
}

module.exports = { loadApp, savePicks };

if (require.main === module) {
  const args = process.argv.slice(2), late = args.includes("--late"), [page, calFile, dayFile, at] = args.filter(a => a !== "--late");
  try {
    if (!dayFile || (!late && !/^\d\d:\d\d$/.test(at || ""))) throw new Error("usage: node savepicks.js index.html cal.json day.json HH:MM [--late]");
    const day = JSON.parse(fs.readFileSync(dayFile, "utf8")), cal = JSON.parse(fs.readFileSync(calFile, "utf8"));
    if (day.picks && day.picks.c) { console.log("kept the picks already saved at " + (day.picks.at || "an earlier time")); process.exit(0); }
    if (!cal.keys || !cal.keys["1"]) throw new Error("cal.json has no per-tip percentages");
    if (!Array.isArray(day.matches) || !day.matches.length) throw new Error("no games in the day document");
    const app = loadApp(page), P = savePicks(app, cal, day, at, late), n = Object.values(P.c).reduce((a, r) => a + r.length, 0);
    if (!n) throw new Error("no tips were made");
    day.picks = P;
    fs.writeFileSync(dayFile, JSON.stringify(day));
    console.log(`saved ${n} tips for ${P.g.length} games: ` + app.CATS.map(c => `${c.t} ${P.c[c.k].length}`).join(", "));
  } catch (e) { console.error("PICKS NOT SAVED: " + e.message); process.exit(1); }
}
