#!/usr/bin/env python3
"""Citely worker: runs the checks the app asks for.

  python3 worker.py            keeps running: picks up queued runs and checks them
  python3 worker.py --dry-run  shows what the oldest queued run would cost, then stops

The app and this worker only talk through Supabase:
  1. "Check now" in the app adds a row to run with status queued.
  2. This worker takes the oldest queued run, sets it to running, checks each
     tracked keyword of that report one at a time, and writes checks and
     competitor_mention rows (only adds rows, never edits or deletes them).
  3. It sets the run to done, or to failed with a short error, and waits for the next one.

Settings (read from the environment first, then from these gitignored files):
  db/supabase.env  SUPABASE_URL, SUPABASE_SECRET_KEY
  .env             DATAFORSEO_AUTH_B64 (or DATAFORSEO_LOGIN + DATAFORSEO_PASSWORD), ANTHROPIC_API_KEY
  WORKER_POLL_SECONDS  how often to look for a queued run (default 5)
On a server, set the same names as environment variables. No code change needed.
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).parent
sys.path.insert(0, str(BASE_DIR / "db"))

import check_citations as C  # noqa: E402
import load_past_runs as L  # noqa: E402


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def short(err: Exception) -> str:
    """A short error message for run.error. Never contains a key."""
    text = f"{type(err).__name__}: {err}".replace("\n", " ")
    return text[:300]


# ---------- reading from the database ----------

def oldest_queued(api) -> dict | None:
    rows = api("GET", "run", "?select=id,report_id,requested_at&status=eq.queued"
                             "&order=requested_at.asc,id.asc&limit=1").json()
    return rows[0] if rows else None


def load_report(api, report_id: int) -> dict:
    rows = api("GET", "report", f"?select=id,brand_name,competitors&id=eq.{report_id}").json()
    if not rows:
        raise RuntimeError(f"report {report_id} not found")
    return rows[0]


def tracked_keywords(api, report_id: int) -> list[dict]:
    return api("GET", "keyword",
               f"?select=id,keyword&report_id=eq.{report_id}&tracked=is.true&order=id").json()


def prior_days(api, keyword_id: int) -> dict:
    """The same history check_citations.py reads from data/checks/, but from the database:
    {date: {competitor names, lower case}} for each of the 7 days before today that has a check."""
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=C.RECURRENCE_WINDOW_DAYS)
    checks = api("GET", "checks", f"?select=id,checked_at&keyword_id=eq.{keyword_id}"
                                  f"&checked_at=gte.{start}&checked_at=lt.{today}").json()
    if not checks:
        return {}
    day_of = {c["id"]: utc_date(c["checked_at"]) for c in checks}
    by_day = {d: set() for d in day_of.values()}
    ids = ",".join(str(i) for i in day_of)
    for m in api("GET", "competitor_mention", f"?select=check_id,name&check_id=in.({ids})").json():
        by_day[day_of[m["check_id"]]].add(m["name"].lower())
    return by_day


def utc_date(stamp: str):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(timezone.utc).date()


# ---------- writing to the database ----------

def set_run(api, run_id: int, query_extra: str, fields: dict) -> list:
    return api("PATCH", "run", f"?id=eq.{run_id}{query_extra}&select=id", fields,
               "return=representation").json()


def save_result(api, keyword_id: int, result: dict) -> int:
    """Same rows as db/sync_runs.py writes, using the same mapping (load_past_runs.check_row/mention_rows)."""
    row = {**L.check_row(result), "keyword_id": keyword_id}
    check_id = api("POST", "checks", "?select=id", L.clean([row]), "return=representation").json()[0]["id"]
    mentions = [{**m, "check_id": check_id} for m in L.mention_rows(result)]
    if mentions:
        api("POST", "competitor_mention", "", L.clean(mentions))
    return check_id


# ---------- the work ----------

def print_plan(keywords: list[dict]) -> None:
    n = len(keywords)
    print(f"  {n} tracked keyword(s) will be checked, one at a time.")
    print(f"  Paid calls: {n} DataForSEO call(s), and up to {n} LLM call(s) "
          f"(one per keyword that has an AI Overview).")


def run_one(api, run: dict) -> None:
    run_id = run["id"]
    claimed = set_run(api, run_id, "&status=eq.queued", {"status": "running", "started_at": now_iso()})
    if not claimed:
        print(f"Run {run_id}: already taken, skipped.")
        return
    try:
        report = load_report(api, run["report_id"])
        keywords = tracked_keywords(api, report["id"])
        print(f"\nRun {run_id} for report {report['id']} ({report['brand_name']}):")
        if not keywords:
            raise RuntimeError("no tracked prompts")
        print_plan(keywords)
        for i, kw in enumerate(keywords, 1):
            result = C.check_keyword(
                {"prompt_id": kw["id"], "keyword": kw["keyword"]},
                brand_name=report["brand_name"],
                known_competitors=report.get("competitors") or [],
                prior_days=prior_days(api, kw["id"]),
            )
            save_result(api, kw["id"], result)
            print(f"  [{i}/{len(keywords)}] {kw['keyword']}: overview={result['overview_present']} "
                  f"named={result['named']} cost=${result['cost']}")
        set_run(api, run_id, "", {"status": "done", "finished_at": now_iso()})
        print(f"Run {run_id}: done.")
    except (Exception, SystemExit) as e:
        message = short(e)
        print(f"Run {run_id}: failed: {message}")
        try:
            set_run(api, run_id, "", {"status": "failed", "finished_at": now_iso(), "error": message})
        except Exception as e2:
            print(f"Run {run_id}: could not mark it failed: {short(e2)}")


def reset_stuck(api) -> None:
    """A run left 'running' means the worker stopped in the middle. Mark it failed so new checks can start."""
    stuck = api("PATCH", "run", "?status=eq.running&select=id",
                {"status": "failed", "finished_at": now_iso(), "error": "worker restarted"},
                "return=representation").json()
    if stuck:
        print(f"Marked {len(stuck)} unfinished run(s) as failed: worker restarted.")


def check_settings() -> None:
    """Stop at start-up, not in the middle of a run, if a paid-service key is missing."""
    missing = []
    if not (os.environ.get("DATAFORSEO_AUTH_B64")
            or (os.environ.get("DATAFORSEO_LOGIN") and os.environ.get("DATAFORSEO_PASSWORD"))):
        missing.append("DATAFORSEO_AUTH_B64 (or DATAFORSEO_LOGIN + DATAFORSEO_PASSWORD)")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        missing.append("ANTHROPIC_API_KEY")
    if missing:
        sys.exit("Missing settings: " + ", ".join(missing) + ". Add them to .env. Nothing was run.")


def main() -> None:
    unknown = [a for a in sys.argv[1:] if a != "--dry-run"]
    if unknown:
        sys.exit(f"Unknown option {unknown[0]}. Nothing was done.")
    dry_run = "--dry-run" in sys.argv

    C.load_env(BASE_DIR / ".env")
    C.load_env(BASE_DIR / "db" / "supabase.env")
    api = L.make_api(stop_on_error=False)

    if dry_run:
        run = oldest_queued(api)
        if not run:
            print("Dry run: no queued run. Nothing to check.")
            return
        report = load_report(api, run["report_id"])
        print(f"Dry run: oldest queued run is {run['id']} for report {report['id']} ({report['brand_name']}).")
        print_plan(tracked_keywords(api, report["id"]))
        print("Dry run: nothing was changed and no paid call was made.")
        return

    check_settings()
    reset_stuck(api)
    poll = float(os.environ.get("WORKER_POLL_SECONDS", "5"))
    print(f"Worker started. Looking for queued runs every {poll:g} seconds. Stop with Ctrl+C.")
    while True:
        try:
            run = oldest_queued(api)
            if run:
                run_one(api, run)
                continue
        except Exception as e:
            print(f"Could not read runs: {short(e)}. Trying again.")
        time.sleep(poll)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nWorker stopped.")
