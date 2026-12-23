#!/usr/bin/env python3
"""Citely worker: runs the checks the app asks for.

  python3 worker.py            keeps running: picks up queued runs and checks them
  python3 worker.py --dry-run  shows what the oldest queued run would cost, then stops
  python3 worker.py --reasoning-only [--report N] [--dry-run]
      only the reasoning step, on the latest saved check of each tracked prompt of one
      report: no DataForSEO call, no run row. Competitors that already have a reasoning
      row are skipped. --report is needed only when the database has more than one report.

The app and this worker only talk through Supabase:
  1. "Check now" in the app adds a row to run with status queued.
  2. This worker takes the oldest queued run, sets it to running, checks each
     tracked keyword of that report one at a time, and writes checks and
     competitor_mention rows (only adds rows, never edits or deletes them).
  3. Phase 3: when every keyword's citation results are saved, it explains each
     competitor cited from a vendor blog page in the new checks (up to 5 per
     keyword), with draft_reasoning.py as it is: fetch the page, run the 84 checks,
     draft the reasoning. It writes page, page_structure, competitor_page_check
     and reasoning rows. A problem with one competitor is printed and skipped;
     it never fails the run or touches the citation results.
  4. Phase 4: action items from the new checks and their reasoning, with
     draft_action_items.py's gates, verifier and priority rules as they are (Haiku,
     1 call per keyword per 3 signals, plus 1 retry only if an item fails). It writes
     action_item and keyword_top_pick rows for the check's date. A problem with one
     keyword is printed and skipped; it never fails the run.
  5. It sets the run to done, or to failed with a short error, and waits for the next one.

Settings (read from the environment first, then from these gitignored files):
  db/supabase.env  SUPABASE_URL, SUPABASE_SECRET_KEY
  .env             DATAFORSEO_AUTH_B64 (or DATAFORSEO_LOGIN + DATAFORSEO_PASSWORD), ANTHROPIC_API_KEY
  WORKER_POLL_SECONDS  how often to look for a queued run (default 5)
On a server, set the same names as environment variables. No code change needed.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).parent
sys.path.insert(0, str(BASE_DIR / "db"))

import check_citations as C  # noqa: E402
import load_past_runs as L  # noqa: E402

# Phase 3: which competitors get a reason. Only mentions with a citation, that are
# not the searched word itself, and whose cited page is one of these source types.
# The one list, shared with the app: web/lib/reason-source-types.json
# (to add roundups later: ["vendor_blog", "third_party_roundup"]).
REASON_SOURCE_TYPES = set(json.loads((BASE_DIR / "web" / "lib" / "reason-source-types.json").read_text()))
MAX_REASONS_PER_KEYWORD = 5  # same top 5 and ranking as the Citations tab

# The worker keeps its own copies of fetched pages and check files here (gitignored),
# so they never mix with the pipeline's data/ folders that load_past_runs.py reads.
WORKER_DATA = BASE_DIR / "data" / "worker"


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


# ---------- phase 3: reasoning ----------

def competitor_key(name: str) -> str:
    """Same as competitorKey in web/lib/results.ts."""
    return name.strip().lower()


def is_eligible(m: dict) -> bool:
    return (m.get("has_citation") is True and m.get("is_search_keyword") is not True
            and m.get("source_type") in REASON_SOURCE_TYPES)


def fetch_chunked(api, table: str, columns: str, field: str, ids: list) -> list:
    rows = []
    for i in range(0, len(ids), 200):
        part = ",".join(str(x) for x in ids[i:i + 200])
        offset = 0
        while True:
            got = api("GET", table, f"?select={columns}&{field}=in.({part})&order=id"
                                    f"&limit=1000&offset={offset}").json()
            rows += got
            offset += len(got)
            if len(got) < 1000:
                break
    return rows


def eligible_competitors(api, keyword_id: int, check_id: int) -> list[dict]:
    """The competitors of this check that get a reason, best first, at most 5.
    One per competitor: a name found by 'ai' and 'list' is merged, 'ai' first.
    Ranked like the Citations tab: days seen, then checks, then name."""
    mentions = api("GET", "competitor_mention",
                   "?select=id,check_id,name,source_url,source_type,found_by,has_citation,is_search_keyword"
                   f"&check_id=eq.{check_id}&order=id").json()
    picked = {}
    for m in mentions:
        if not is_eligible(m):
            continue
        key = competitor_key(m["name"])
        have = picked.get(key)
        if have is None or (have["found_by"] != "ai" and m["found_by"] == "ai"):
            picked[key] = m
    if not picked:
        return []
    for key, m in picked.items():  # every mention of this competitor in this check (ai and list)
        m["_ids"] = [x["id"] for x in mentions if competitor_key(x["name"]) == key]

    checks = fetch_chunked(api, "checks", "id,checked_at", "keyword_id", [keyword_id])
    day_of = {c["id"]: utc_date(c["checked_at"]) for c in checks}
    days, seen = {}, {}
    for m in fetch_chunked(api, "competitor_mention", "id,check_id,name,is_search_keyword",
                           "check_id", list(day_of)):
        if m.get("is_search_keyword") is True:
            continue
        key = competitor_key(m["name"])
        days.setdefault(key, set()).add(day_of[m["check_id"]])
        seen.setdefault(key, set()).add(m["check_id"])
    ranked = sorted(picked.items(), key=lambda kv: (-len(days.get(kv[0], ())), -len(seen.get(kv[0], ())),
                                                   kv[1]["name"].casefold(), kv[1]["name"]))
    return [m for _, m in ranked[:MAX_REASONS_PER_KEYWORD]]


def load_reasoner():
    """draft_reasoning.py as it is, with its file output pointed at data/worker/."""
    import draft_reasoning as DR
    import fetch_structure as FS
    import run_checks as RC

    FS.HTML_DIR, FS.STRUCT_DIR, FS.TEXT_DIR = (WORKER_DATA / "html", WORKER_DATA / "structure",
                                               WORKER_DATA / "text")
    RC.STRUCT_DIR, RC.OUT_DIR = WORKER_DATA / "structure", WORKER_DATA / "checks"
    DR.REASONING_DIR = WORKER_DATA / "reasoning"
    chunks = DR.load_chunks()
    return {"DR": DR, "RC": RC, "FS": FS, "labels": RC.load_labels(),
            "reason_chunks": DR.reason_chunks_by_reason_id(chunks), "style": DR.find_style_chunk(chunks)}


def reason_row_for(R, keyword: str, m: dict) -> dict:
    return {"competitor": m["name"], "keyword": keyword, "source_type": m["source_type"],
            "source_url": m["source_url"], "_found_in_file": None}


def explain_one(api, R, keyword_id: int, keyword: str, m: dict) -> dict:
    """One competitor: draft_reasoning.run_one_row as it is, then its rows, written with
    the loader's mapping (load_past_runs.py). Returns the LLM calls made and what was saved.
    If run_one_row raises (an LLM error), nothing is written, like the pipeline's --all."""
    DR, RC, FS = R["DR"], R["RC"], R["FS"]
    row = reason_row_for(R, keyword, m)
    url = row["source_url"]
    out = DR.run_one_row(row, R["labels"], R["reason_chunks"], R["style"], refresh=True)

    if out["page_ok"]:
        structure = RC.load_structure(url)  # the file run_one_row's fetch just wrote
        page_id = api("POST", "page", "?select=id", L.clean([L.page_row_from_structure(structure)]),
                      "return=representation").json()[0]["id"]
        api("POST", "page_structure", "", L.clean([{**L.structure_row(structure), "page_id": page_id}]))
        saved = L.read(RC.OUT_DIR / f"{FS._key(url)}.json")  # the checks run_one_row just ran
        if saved.get("url") == url and saved.get("query") == keyword:
            api("POST", "competitor_page_check", "", L.clean([
                {**L.page_check_row(res), "page_id": page_id, "keyword_id": keyword_id, "reason_id": rid}
                for rid, res in saved["results"].items()]))

    record = L.read(DR.save_reasoning(row, out))
    reasoning = {k: v for k, v in L.reasoning_row(record).items() if k != "created_at"}  # database fills the time
    api("POST", "reasoning", "", L.clean([{**reasoning, "competitor_mention_id": m["id"]}]))
    print(f"    {keyword!r} / {m['name']}: {out['verdict'][:60]}"
          + (f" (no LLM: {out['skip_reason']})" if out["skip_reason"] else ""))
    return {"llm": (1 + int(bool(out.get("retried")))) if out["llm_called"] else 0}


def plan_reasoning(api, new_checks: list[tuple[dict, int]], skip_done: bool) -> tuple[list, list]:
    """(to do, already done): the eligible competitors of these checks, at most 5 per keyword.
    With skip_done, a competitor whose mention (ai or list) already has a reasoning row is set aside."""
    plan = [(kw, m) for kw, check_id in new_checks for m in eligible_competitors(api, kw["id"], check_id)]
    if not skip_done or not plan:
        return plan, []
    ids = [i for _, m in plan for i in m["_ids"]]
    have = {r["competitor_mention_id"] for r in
            fetch_chunked(api, "reasoning", "id,competitor_mention_id", "competitor_mention_id", ids)}
    done = [(kw, m) for kw, m in plan if have & set(m["_ids"])]
    return [(kw, m) for kw, m in plan if not have & set(m["_ids"])], done


def print_reasoning_plan(R, plan: list) -> None:
    DR = R["DR"]
    fetches = sum(DR.skip_reason_before_fetch(reason_row_for(R, kw["keyword"], m),
                                              DR.resolve_bucket(m["source_type"])) is None
                  for kw, m in plan)
    print(f"  Reasons: {len(plan)} eligible competitor(s) (vendor blog pages, at most "
          f"{MAX_REASONS_PER_KEYWORD} per keyword), {fetches} page fetch(es), "
          f"up to {2 * fetches} LLM call(s) (1 each, plus 1 retry only if a quote fails).")


def explain_all(api, R, plan: list) -> None:
    n_llm = n_saved = n_problems = 0
    for kw, m in plan:
        try:
            n_llm += explain_one(api, R, kw["id"], kw["keyword"], m)["llm"]
            n_saved += 1
        except (Exception, SystemExit) as e:
            n_problems += 1
            print(f"    PROBLEM {kw['keyword']!r} / {m['name']}: {short(e)}. Nothing saved for it.")
    print(f"  Reasons: {n_saved} saved, {n_problems} problem(s), {n_llm} LLM call(s) counted "
          f"(a call that errored is not counted).")


def run_reasoning(api, new_checks: list[tuple[dict, int]]) -> None:
    """Phase 3 step of Check now. Never raises: every problem is printed and the run still ends done."""
    try:
        R = load_reasoner()
        plan, _ = plan_reasoning(api, new_checks, skip_done=False)
    except (Exception, SystemExit) as e:
        print(f"  Reasons: skipped, could not start: {short(e)}")
        return
    print_reasoning_plan(R, plan)
    explain_all(api, R, plan)


# ---------- phase 4: action items ----------

def load_drafter():
    """draft_action_items.py as it is: its gates, verifier and priority rules. Inputs come
    from the database below, never from the pipeline's files."""
    import draft_action_items as DAI
    import draft_reasoning as DR

    chunks = DR.load_chunks()
    return {"DAI": DAI, "chunks": chunks, "reason_chunks": DR.reason_chunks_by_reason_id(chunks),
            "examples": DAI.load_examples()}


def q(value) -> str:
    """A value inside a query string (URLs carry ?, &, # and commas)."""
    from urllib.parse import quote
    return quote(str(value), safe=":/")


def phase3_record(r: dict, mention: dict, check_tag: str) -> dict:
    """A reasoning row -> the phase 3 record draft_action_items.gate() reads. The row is
    linked to a mention of this check, so check_file is this check; source_url is the URL
    of the mention the reasoning was made for."""
    return {"check_file": check_tag, "source_url": mention.get("source_url"), "bucket": r.get("bucket"),
            "verdict": r.get("verdict"), "skip_reason": r.get("skip_reason"),
            "result": {k: r.get(k) for k in ("grounded", "cited_fact", "cited_chunk_id", "used_chunk_ids", "my_read")},
            "all_passed_reasons": r.get("passed_reasons") or []}


def saved_page(api, DAI, url: str, keyword_id: int) -> dict | None:
    """draft_action_items.cached_page from the database: the newest saved page of this URL
    that has competitor_page_check rows for this keyword. The checks are read as saved
    (the reasoning step ran them), not re-run. None if there are none."""
    pages = api("GET", "page", f"?select=id&url=eq.{q(url)}&order=id.desc").json()
    for pg in pages:
        rows = api("GET", "competitor_page_check", "?select=reason_id,checker_type,use_as,status,value,note"
                   f"&page_id=eq.{pg['id']}&keyword_id=eq.{keyword_id}").json()
        if not rows:
            continue
        st = api("GET", "page_structure", f"?select=headings&page_id=eq.{pg['id']}").json()
        n = DAI.h2_sections({"headings": (st[0].get("headings") if st else None) or []})
        checks = {r["reason_id"]: {k: r.get(k) for k in ("checker_type", "use_as", "status", "value", "note")}
                  for r in rows}
        return {"checks": checks, "sections": n, "thin": n < DAI.MIN_SECTIONS}
    return None


def action_jobs(api, A, kw: dict, check: dict) -> tuple[list, list]:
    """draft_action_items.keyword_jobs on one keyword's check, read from the database."""
    DAI = A["DAI"]
    tag = f"check {check['id']}"
    mentions = api("GET", "competitor_mention", "?select=id,name,source_url,source_type,found_by"
                   f"&check_id=eq.{check['id']}&order=id").json()
    mentions.sort(key=lambda m: (m.get("found_by") != "ai", m["id"]))  # like the check file: ai, then list
    by_id = {m["id"]: m for m in mentions}
    rows = DAI.dedupe_rows({"keyword": kw["keyword"], "competitor": m["name"], "source_url": m.get("source_url"),
                            "source_type": m.get("source_type"), "_found_in_file": tag} for m in mentions)

    # phase 3 records, keyed like the pipeline's files: competitor + source type (newest row wins)
    recs = {}
    if by_id:
        for r in fetch_chunked(api, "reasoning", "*", "competitor_mention_id", list(by_id)):
            m = by_id[r["competitor_mention_id"]]
            recs[(competitor_key(m["name"]), m.get("source_type"))] = phase3_record(r, m, tag)

    pages = {}
    for url in DAI.action_page_urls(rows):
        pg = saved_page(api, DAI, url, kw["id"])
        if pg is not None:
            pages[url] = pg
    phase1 = {k: kw.get(k) for k in ("position", "impressions") if kw.get(k) is not None}
    phase2 = {"overview_present": check.get("overview_present"), "cursorclip_named": check.get("named"),
              "check_file": tag}
    return DAI.keyword_jobs(kw["keyword"], rows, pages,
                            lambda r: recs.get((competitor_key(r["competitor"]), r.get("source_type"))),
                            A["chunks"], A["reason_chunks"], phase1, phase2)


def has_rows(api, table: str, keyword_id: int, run_date: str) -> bool:
    return bool(api("GET", table, f"?select=id&keyword_id=eq.{keyword_id}&run_date=eq.{run_date}&limit=1").json())


def plan_actions(api, A, checks: list[tuple[dict, int]]) -> list[dict]:
    """One entry per keyword: its check's run date, and its jobs, or why it is skipped."""
    plan = []
    for kw, check_id in checks:
        e = {"kw": kw, "jobs": [], "no_action": [], "skip": None}
        try:
            c = api("GET", "checks", f"?select=id,checked_at,overview_present,named&id=eq.{check_id}").json()[0]
            e["run_date"] = str(utc_date(c["checked_at"]))
            done = [t for t in ("action_item", "keyword_top_pick") if has_rows(api, t, kw["id"], e["run_date"])]
            if done:
                e["skip"] = f"already has {' and '.join(done)} rows for {e['run_date']}"
            else:
                full = api("GET", "keyword", f"?select=id,keyword,impressions,position&id=eq.{kw['id']}").json()
                e["jobs"], e["no_action"] = action_jobs(api, A, {**kw, **(full[0] if full else {})}, c)
        except (Exception, SystemExit) as err:
            e["skip"] = f"PROBLEM: {short(err)}"
        plan.append(e)
    return plan


def action_counts(A, e: dict) -> dict:
    """Exact counts before any LLM call. Items and Top 5 rows are the most the calls can give:
    one item per signal; a signal left without an item becomes one more no-action row."""
    n_sig = sum(len(j["signals"]) for j in e["jobs"])
    return {"signals": n_sig, "calls": len(e["jobs"]), "items": n_sig, "no_action": len(e["no_action"]),
            "top5": min(A["DAI"].TOP_N, n_sig)}


def print_action_plan(A, plan: list[dict]) -> None:
    tot = {"signals": 0, "calls": 0, "items": 0, "no_action": 0, "top5": 0}
    for e in plan:
        name = e["kw"]["keyword"]
        if e["skip"]:
            print(f"  Actions {name!r}: skipped, {e['skip']}.")
            continue
        n = action_counts(A, e)
        for k in tot:
            tot[k] += n[k]
        print(f"  Actions {name!r} (run date {e['run_date']}): {n['signals']} signal(s), "
              f"{n['calls']} LLM call(s) (+ at most {n['calls']} retry), up to {n['items']} item(s), "
              f"{n['no_action']} no-action row(s) (+1 for each signal left without an item), "
              f"up to {n['top5']} Top 5 row(s).")
        for j in e["jobs"]:
            for g in j["signals"]:
                print(f"      {g['priority']}  {g['id']} {g['heading'][:55]}  ({g['support']} page(s))")
        for r in e["no_action"]:
            print(f"      no action  {r['competitor']}: {r['notes'][:100]}")
    print(f"  Actions total: {tot['signals']} signal(s), {tot['calls']} LLM call(s) (+ at most "
          f"{tot['calls']} retry), up to {tot['items']} item(s), {tot['no_action']} no-action row(s), "
          f"up to {tot['top5']} Top 5 row(s). No DataForSEO call.")


def action_rows(A, e: dict) -> tuple[list[dict], list[dict]]:
    """(action_item rows, keyword_top_pick rows) for one keyword, with the loader's mapping
    (load_past_runs.action_row / top_pick_row), keyword_id straight from the check's keyword."""
    DAI, kid, day = A["DAI"], e["kw"]["id"], e["run_date"]
    facts = {(j["keyword"], it["based_on_chunk_id"]): it.get("cited_fact")
             for j in e["jobs"] for it in j.get("items") or []}
    csv_rows = [x for j in e["jobs"] for x in DAI.item_rows(j)] + [DAI.no_action_row(r) for r in e["no_action"]]
    items = [{**L.action_row(a, facts, day), "keyword_id": kid} for a in csv_rows]
    top = [{**L.top_pick_row(t, day), "keyword_id": kid} for t in DAI.keyword_top5(e["jobs"])]
    return items, top


def draft_one(api, A, e: dict) -> int:
    """LLM calls for one keyword, then its rows. Nothing is written if a call raises."""
    calls = 0
    for j in e["jobs"]:
        j.update(A["DAI"].draft_items(j, A["examples"]))
        calls += j["llm_calls"]
    items, top = action_rows(A, e)
    if items:
        api("POST", "action_item", "", L.clean(items))
    if top:
        api("POST", "keyword_top_pick", "", L.clean(top))
    n_act = sum(r["status"] == "action" for r in items)
    print(f"    {e['kw']['keyword']!r} ({e['run_date']}): {n_act} item(s), {len(items) - n_act} no-action row(s), "
          f"{len(top)} Top 5 row(s), {calls} LLM call(s)")
    return calls


def draft_all(api, A, plan: list[dict]) -> None:
    n_llm = n_saved = n_problems = 0
    for e in plan:
        if e["skip"]:
            continue
        if not e["jobs"] and not e["no_action"]:
            print(f"    {e['kw']['keyword']!r} ({e['run_date']}): no competitor rows, nothing to save.")
            continue
        try:
            n_llm += draft_one(api, A, e)
            n_saved += 1
        except (Exception, SystemExit) as err:
            n_problems += 1
            print(f"    PROBLEM actions {e['kw']['keyword']!r}: {short(err)}. Nothing saved for it.")
    print(f"  Actions: {n_saved} keyword(s) saved, {n_problems} problem(s), {n_llm} LLM call(s) counted.")


def run_actions(api, new_checks: list[tuple[dict, int]]) -> None:
    """Phase 4 step of Check now. Never raises: every problem is printed and the run still ends done."""
    try:
        A = load_drafter()
        plan = plan_actions(api, A, new_checks)
        print_action_plan(A, plan)
        draft_all(api, A, plan)
    except (Exception, SystemExit) as e:
        print(f"  Actions: skipped, could not run: {short(e)}")


def latest_checks(api, report: dict) -> list[tuple[dict, int]]:
    latest = []
    for kw in tracked_keywords(api, report["id"]):
        rows = api("GET", "checks", f"?select=id,checked_at&keyword_id=eq.{kw['id']}"
                                    "&order=checked_at.desc,id.desc&limit=1").json()
        if rows:
            latest.append((kw, rows[0]["id"]))
        else:
            print(f"  {kw['keyword']!r}: not checked yet, skipped.")
    return latest


def actions_only(api, report_id: int | None, dry_run: bool) -> None:
    """Only the action items step, on the latest saved check (and its reasoning) of each tracked
    prompt. No DataForSEO call, no run row, only adds rows."""
    report = pick_report(api, report_id)
    tag = "Dry run, actions only" if dry_run else "Actions only"
    print(f"{tag}: report {report['id']} ({report['brand_name']}). No DataForSEO call, no run row.")
    busy = api("GET", "run", f"?select=id&report_id=eq.{report['id']}&status=in.(queued,running)").json()
    if busy:
        sys.exit("A check is queued or running for this report. Try again when it is done. Nothing was done.")
    latest = latest_checks(api, report)
    if not latest:
        print("  No saved checks. Nothing to do.")
        return
    A = load_drafter()
    plan = plan_actions(api, A, latest)
    print_action_plan(A, plan)
    if dry_run:
        print("Dry run: nothing was changed and no paid call was made.")
        return
    if all(e["skip"] or not (e["jobs"] or e["no_action"]) for e in plan):
        print("  Nothing to do.")
        return
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Missing settings: ANTHROPIC_API_KEY. Add it to .env. Nothing was run.")
    draft_all(api, A, plan)
    print("Actions only: done.")


def pick_report(api, report_id: int | None) -> dict:
    if report_id is not None:
        return load_report(api, report_id)
    reports = api("GET", "report", "?select=id,brand_name,competitors&order=id").json()
    if len(reports) == 1:
        return reports[0]
    names = ", ".join(f"{r['id']} ({r['brand_name']})" for r in reports) or "none"
    sys.exit(f"Reports in the database: {names}. Add --report <id> to choose one. Nothing was done.")


def reasoning_only(api, report_id: int | None, dry_run: bool) -> None:
    """Only the reasoning step, on the latest saved check of each tracked prompt. No DataForSEO
    call, no run row, only adds rows. Competitors that already have reasoning are skipped."""
    report = pick_report(api, report_id)
    tag = "Dry run, reasoning only" if dry_run else "Reasoning only"
    print(f"{tag}: report {report['id']} ({report['brand_name']}). No DataForSEO call, no run row.")
    busy = api("GET", "run", f"?select=id&report_id=eq.{report['id']}&status=in.(queued,running)").json()
    if busy:
        sys.exit("A check is queued or running for this report. Try again when it is done. Nothing was done.")
    latest = []
    for kw in tracked_keywords(api, report["id"]):
        rows = api("GET", "checks", f"?select=id,checked_at&keyword_id=eq.{kw['id']}"
                                    "&order=checked_at.desc,id.desc&limit=1").json()
        if rows:
            latest.append((kw, rows[0]["id"]))
        else:
            print(f"  {kw['keyword']!r}: not checked yet, skipped.")
    if not latest:
        print("  No saved checks. Nothing to do.")
        return
    R = load_reasoner()
    plan, done = plan_reasoning(api, latest, skip_done=True)
    for kw, m in done:
        print(f"  skip (already has reasoning)  {kw['keyword']!r} / {m['name']}")
    for kw, m in plan:
        print(f"  to do  {kw['keyword']!r} / {m['name']}  {m['source_url']}")
    print_reasoning_plan(R, plan)
    if dry_run:
        print("Dry run: nothing was changed and no paid call was made.")
        return
    if not plan:
        print("  Nothing to do.")
        return
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Missing settings: ANTHROPIC_API_KEY. Add it to .env. Nothing was run.")
    explain_all(api, R, plan)
    print("Reasoning only: done.")


# ---------- the work ----------

def print_plan(keywords: list[dict]) -> None:
    n = len(keywords)
    print(f"  {n} tracked keyword(s) will be checked, one at a time.")
    print(f"  Paid calls: {n} DataForSEO call(s), and up to {n} LLM call(s) "
          f"(one per keyword that has an AI Overview).")
    print(f"  Then reasons: up to {MAX_REASONS_PER_KEYWORD * n} page fetch(es) and up to "
          f"{2 * MAX_REASONS_PER_KEYWORD * n} LLM call(s) ({MAX_REASONS_PER_KEYWORD} vendor blog "
          f"pages per keyword, 1 call each plus 1 retry only if a quote fails).")
    print("  Then action items: 1 LLM call per keyword per 3 signals found (plus 1 retry only if an "
          "item fails); the exact count is printed once the reasons are saved.")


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
        new_checks = []
        for i, kw in enumerate(keywords, 1):
            result = C.check_keyword(
                {"prompt_id": kw["id"], "keyword": kw["keyword"]},
                brand_name=report["brand_name"],
                known_competitors=report.get("competitors") or [],
                prior_days=prior_days(api, kw["id"]),
            )
            new_checks.append((kw, save_result(api, kw["id"], result)))
            print(f"  [{i}/{len(keywords)}] {kw['keyword']}: overview={result['overview_present']} "
                  f"named={result['named']} cost=${result['cost']}")
        run_reasoning(api, new_checks)  # never raises; the run stays 'running' meanwhile
        run_actions(api, new_checks)    # never raises either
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
    args = sys.argv[1:]
    report_id = None
    if "--report" in args:
        i = args.index("--report")
        if (i + 1 >= len(args) or not args[i + 1].isdigit()
                or not ({"--reasoning-only", "--actions-only"} & set(args))):
            sys.exit("Use --report <id> together with --reasoning-only or --actions-only. Nothing was done.")
        report_id = int(args[i + 1])
        args = args[:i] + args[i + 2:]
    unknown = [a for a in args if a not in ("--dry-run", "--reasoning-only", "--actions-only")]
    if unknown:
        sys.exit(f"Unknown option {unknown[0]}. Nothing was done.")
    if "--reasoning-only" in args and "--actions-only" in args:
        sys.exit("Use --reasoning-only or --actions-only, not both. Nothing was done.")
    dry_run = "--dry-run" in args

    C.load_env(BASE_DIR / ".env")
    C.load_env(BASE_DIR / "db" / "supabase.env")
    api = L.make_api(stop_on_error=False)

    if "--reasoning-only" in args:
        reasoning_only(api, report_id, dry_run)
        return
    if "--actions-only" in args:
        actions_only(api, report_id, dry_run)
        return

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
