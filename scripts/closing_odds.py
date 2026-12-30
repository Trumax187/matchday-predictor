#!/usr/bin/env python3
"""Apply The Odds API closing prices to today's Matchday Predictor document.

Only public.mp_days (today's row) and public.mp_system (status row) are written.
The app page and all other Supabase tables are untouched.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LUSAKA = dt.timezone(dt.timedelta(hours=2), "Africa/Lusaka")
ROOT = Path(__file__).resolve().parents[1]


def request(method, url, key, payload=None, prefer=None):
    headers = {"apikey": key, "Accept": "application/json"}
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
    if prefer:
        headers["Prefer"] = prefer
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read()
            return json.loads(raw) if raw else []
    except urllib.error.HTTPError as exc:
        # Do not print request headers or credentials.
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Supabase {method} returned HTTP {exc.code}: {detail}") from None


def table_url(base, table, query):
    return f"{base}/rest/v1/{table}?{urllib.parse.urlencode(query)}"


def fetch_one(base, table, key, query):
    rows = request("GET", table_url(base, table, query), key)
    if not rows:
        return None
    if len(rows) != 1:
        raise RuntimeError(f"Expected one row from {table}; received {len(rows)}.")
    return rows[0]


def eligible_matches(day_doc, now):
    matches = day_doc.get("matches")
    if not isinstance(matches, list) or not matches:
        return []
    selected = []
    for m in matches:
        if not isinstance(m, dict) or not all(m.get(k) for k in ("id", "t", "h", "a", "code")):
            continue
        try:
            kickoff = dt.datetime.combine(
                now.date(), dt.time.fromisoformat(str(m["t"])[:5]), tzinfo=LUSAKA
            )
        except ValueError:
            continue
        if kickoff >= now + dt.timedelta(minutes=20):
            selected.append(m)
    return selected


def update_day(base, key, day, closing):
    # Re-read and reapply only odc fields once if another writer changed the row.
    for attempt in range(2):
        row = fetch_one(base, "mp_days", key, {
            "select": "date,data,updated_at", "date": f"eq.{day}"
        })
        if not row or not isinstance(row.get("data"), dict):
            raise RuntimeError("Today's Supabase day row disappeared or has invalid data.")
        data = row["data"]
        matches = data.get("matches")
        if not isinstance(matches, list):
            raise RuntimeError("Today's day document has no matches array.")
        by_id = {str(m.get("id")): m for m in matches if isinstance(m, dict) and m.get("id")}
        for mid, odds in closing.items():
            if mid in by_id:
                by_id[mid]["odc"] = odds
        version = row.get("updated_at")
        if not version:
            raise RuntimeError("mp_days.updated_at is missing; refusing an unsafe overwrite.")
        query = {
            "date": f"eq.{day}",
            "updated_at": f"eq.{version}",
            "select": "date"
        }
        result = request(
            "PATCH", table_url(base, "mp_days", query), key,
            {"data": data, "updated_at": dt.datetime.now(dt.timezone.utc).isoformat()},
            "return=representation"
        )
        if result:
            return
        if attempt == 0:
            print("Day row changed during update; re-reading and reapplying odc fields once.")
    raise RuntimeError("Day update conflicted twice; no further write attempted.")


def main():
    base = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    odds_key = os.environ.get("ODDS_KEY", "").strip()
    if not base.startswith("https://") or not key or not odds_key:
        raise RuntimeError("SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and ODDS_KEY must be configured.")

    now = dt.datetime.now(LUSAKA)
    day = now.strftime("%Y-%m-%d")
    row = fetch_one(base, "mp_days", key, {
        "select": "date,data,updated_at", "date": f"eq.{day}"
    })
    if not row or not isinstance(row.get("data"), dict):
        print(f"No day document for {day}; stopping without writes.")
        return
    selected = eligible_matches(row["data"], now)
    if not selected:
        print(f"No coded matches kick off at least 20 minutes from now on {day}; stopping without writes.")
        return

    pairs = [[m["id"], str(m["t"])[:5], m["h"], m["a"], m["code"]] for m in selected]
    run_dir = Path("/tmp/run")
    run_dir.mkdir(parents=True, exist_ok=True)
    today_file = run_dir / "today_odds.json"
    output_file = run_dir / "closing_out.json"
    today_file.write_text(json.dumps(pairs), encoding="utf-8")

    env = os.environ.copy()
    # ODDS_KEY is inherited only by this subprocess; never write it to disk or print it.
    command = [
        sys.executable, "-I", str(ROOT / "odds" / "odds.py"),
        "closing", str(today_file), str(output_file), "--min-credits", "150"
    ]
    proc = subprocess.run(command, cwd=run_dir, env=env, text=True, capture_output=True)
    print(proc.stdout.strip())
    if proc.returncode:
        print(proc.stderr[:1000])
        raise RuntimeError(f"odds.py closing exited with status {proc.returncode}.")
    if "skipped by guard:" in proc.stdout and not proc.stdout.rstrip().endswith("none"):
        print("Credit guard skipped paid calls; stopping without Supabase writes.")
        return
    match = re.search(r"credits left\s+(\d+)", proc.stdout)
    if not match:
        raise RuntimeError("Could not confirm the remaining Odds API credits; refusing database writes.")
    credits_left = int(match.group(1))
    closing = json.loads(output_file.read_text(encoding="utf-8"))
    if not isinstance(closing, dict):
        raise RuntimeError("closing_out.json is not an object.")
    closing = {str(mid): value for mid, value in closing.items() if isinstance(value, dict)}
    if not closing:
        print(f"Closing odds matched 0 games; credits left {credits_left}. No database writes.")
        return

    update_day(base, key, day, closing)

    status_row = fetch_one(base, "mp_system", key, {
        "select": "id,data", "id": "eq.status"
    })
    if status_row and isinstance(status_row.get("data"), dict):
        status = dict(status_row["data"])
        status["credits"] = credits_left
        request(
            "POST",
            table_url(base, "mp_system", {"on_conflict": "id"}),
            key,
            {"id": "status", "data": status},
            "resolution=merge-duplicates,return=minimal"
        )

    print(f"Closing odds added to {len(closing)} games; credits left {credits_left}.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}")
        sys.exit(1)
