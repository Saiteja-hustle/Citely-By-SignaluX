#!/usr/bin/env python3
"""Load Citely's past runs (phases 1-4) into Supabase. It only adds rows.

  python3 load_past_runs.py          dry run: reads the files, prints counts, sends nothing
  python3 load_past_runs.py --load   adds the rows, then counts them in the database

  python3 load_past_runs.py --top-pick --dry-run   Top 5 only: reads keyword_top5.csv,
                                                    prints rows per keyword, sends nothing
  python3 load_past_runs.py --top-pick --load      Top 5 only: adds them to keyword_top_pick

  python3 load_past_runs.py --map-to-report 1          dry run: reads the database only, prints
                                                        per keyword what would be copied, adds nothing
  python3 load_past_runs.py --map-to-report 1 --load   copies the Dec 18 keyword_top_pick and action_item
                                                        rows to the same keywords in report 1 (exact match)

The secret key is read from supabase.env, in the same folder as this script:
  SUPABASE_SECRET_KEY=...
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

URL = "https://piavzgwvdrhcpzvknvaq.supabase.co/rest/v1/"
DATA = Path.home() / "Citely-By-SignaluX" / "data"
ACTION_DATE = "2026-12-18"
ORDER = ["keyword", "checks", "competitor_mention", "page", "page_structure",
         "competitor_page_check", "reasoning", "action_item"]


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def clean(value):
    """Postgres cannot store the zero byte, so drop it from any text."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    return value


def pick(source, *names):
    return {n: source.get(n) for n in names}


# ---------- one check result -> rows (also used by worker.py) ----------

def check_row(c):
    """A check_citations.py result -> one checks row (keyword_id added by the caller)."""
    return pick(c, "checked_at", "status_code", "status_message", "cost", "overview_present",
                "asynchronous_ai_overview", "named", "raw_response")


def mention_rows(c):
    """A check_citations.py result -> its competitor_mention rows (check_id added by the caller)."""
    rows = []
    for found_by, key in (("ai", "competitors"), ("list", "known_competitors_named")):
        for m in c[key]:
            row = pick(m, "name", "source_name", "source_title", "source_url", "source_type",
                       "has_citation", "is_search_keyword", "recurring", "recurrence_days",
                       "recurrence_checked_days")
            row["found_by"] = found_by
            rows.append(row)
    return rows


# ---------- one fetched page / checked page / reasoning file -> rows (also used by worker.py) ----------

STRUCT_FIELDS = ["title", "meta_description", "canonical", "robots_meta", "headings", "lists",
                 "tables", "faq", "dates", "schema", "author", "links"]


def page_row(p):
    """A saved data/pages file -> one page row."""
    return pick(p, "url", "resolved_url", "fetched_at", "ok", "status_code",
                "error", "title", "text", "word_count")


def page_row_from_structure(s):
    """A fetch_structure.py result with no saved page file -> one page row."""
    return {"url": s["url"], "resolved_url": s["url"], "fetched_at": s["fetched_at"], "ok": True,
            "status_code": s.get("http_status"), "error": None, "title": s.get("title"),
            "text": s.get("text"), "word_count": len((s.get("text") or "").split())}


def structure_row(s):
    """A fetch_structure.py result -> one page_structure row (page_id added by the caller)."""
    return pick(s, *STRUCT_FIELDS)


def page_check_row(res):
    """One reason's check result -> one competitor_page_check row
    (page_id, keyword_id and reason_id added by the caller)."""
    return pick(res, "checker_type", "use_as", "status", "value", "note")


def reasoning_row(r):
    """A draft_reasoning.py record -> one reasoning row (competitor_mention_id added by the caller)."""
    result = r.get("result") or {}
    row = pick(r, "bucket", "page_fetch_ok", "page_fetch_error", "llm_called", "skip_reason",
               "model", "pipeline", "verdict", "notes")
    row.update(pick(result, "grounded", "cited_fact", "cited_chunk_id", "used_chunk_ids", "my_read"))
    row.update({"passed_reasons": r.get("all_passed_reasons"), "created_at": None,
                "rubric_version": r.get("rubric_version"),  # empty for runs before this was recorded
                "source_version": r.get("source_version")})
    return row


# ---------- phase 4 rows: one mapping, used for files (below) and by worker.py ----------

def _num(v):
    v = str(v if v is not None else "").strip()
    return int(v) if v else None


def action_row(a, facts, run_date):
    """One action_items.csv row (draft_action_items.item_rows / no_action_row) -> one
    action_item row (keyword_id added by the caller). facts: {(keyword, chunk id): cited_fact}."""
    rid = (a["Based on"] or "").split(".")[0].strip().lower()
    chunk = f"source-of-truth-v3::{rid}" if rid.startswith("r") else None
    return {
        "run_date": run_date, "status": a["Status"], "priority": a["Priority"] or None,
        "task": a["Task"] or None, "why": a["Why"] or None, "where_to_fix": a["Where"] or None,
        "based_on_chunk_id": chunk, "cited_fact": facts.get((a["Keyword"], chunk)),
        "pages_backing": _num(a["Pages backing it"]), "scope": a["Scope"] or None,
        "competitors": a["Competitors"] or None, "source_urls": a["Source URLs"] or None,
        "verdict": a["Verdict"] or None, "notes": a["Notes"] or None}


def top_pick_row(t, run_date):
    """One keyword_top5.csv row (draft_action_items.keyword_top5) -> one keyword_top_pick row
    (keyword_id added by the caller)."""
    return {
        "run_date": run_date, "rank": _num(t["Rank"]), "priority": t["Priority"] or None,
        "type": (t["Type"] or "").strip().lower(), "task": t["Task"] or None,
        "why": t["Why"] or None, "where_to_fix": t["Where"] or None,
        "based_on": t["Based on"] or None, "pages_backing": _num(t.get("Pages backing it", t.get("Pages backing"))),
        "scope": t["Scope"] or None, "competitors": t["Competitors"] or None,
        "source_urls": t["Source URLs"] or None}


# ---------- read the files into rows (links are still names, not ids) ----------

def collect():
    checks, mentions, keywords = [], [], {}
    for p in read(DATA / "prompts.json"):
        keywords[p["keyword"]] = {"report_name": p["report_id"], "keyword": p["keyword"],
                                  "impressions": p.get("impressions"), "position": p.get("position")}

    for f in sorted((DATA / "checks").glob("prompt*.json")):
        c = read(f)
        checks.append((f.name, c["keyword"], check_row(c)))
        for row in mention_rows(c):
            mentions.append((f.name, row))

    pages = {}
    for f in sorted((DATA / "pages").glob("*.json")):
        p = read(f)
        pages[p["url"]] = page_row(p)

    page_checks = []
    for f in sorted((DATA / "checks").glob("*.json")):
        if not f.name.startswith("prompt"):
            page_checks.append(read(f))
    checked_urls = {c["url"] for c in page_checks}

    structures = []
    for f in sorted((DATA / "structure").glob("*.json")):
        s = read(f)
        url = s["url"]
        if url not in pages:
            if url not in checked_urls:
                continue  # no saved page and no checks: nothing links to it
            pages[url] = page_row_from_structure(s)
        structures.append((url, structure_row(s)))

    reasoning = []
    for f in sorted((DATA / "reasoning").rglob("*.json")):
        r = read(f)
        if r.get("pipeline") != "step6-checks-v1":
            continue  # older versions are not loaded
        reasoning.append((r["check_file"], r["competitor"], reasoning_row(r)))

    folder = DATA / "action_items" / ACTION_DATE
    facts = {}
    for job in read(folder / "action_items.json")["jobs"]:
        for item in job.get("items") or []:
            facts[(job["keyword"], item["based_on_chunk_id"])] = item.get("cited_fact")
    actions = []
    with open(folder / "action_items.csv", newline="", encoding="utf-8-sig") as fh:
        for a in csv.DictReader(fh):
            actions.append((a["Keyword"], action_row(a, facts, ACTION_DATE)))

    return keywords, checks, mentions, pages, structures, page_checks, reasoning, actions


# ---------- the keyword Top 5 (keyword_top5.csv) -> keyword_top_pick ----------

TOP5_FILE = "keyword_top5.csv"


def keyword_names():
    """prompts.json -> {keyword: report_name}, the same list action_item rows are matched against."""
    return {p["keyword"]: p["report_id"] for p in read(DATA / "prompts.json")}


def top_pick_rows(folder, run_date=ACTION_DATE):
    """keyword_top5.csv -> [(keyword, row)] (keyword_id added by the caller)."""
    with open(Path(folder) / TOP5_FILE, newline="", encoding="utf-8-sig") as fh:
        return [(t["Keyword"], top_pick_row(t, run_date)) for t in csv.DictReader(fh)]


def check_top_pick(rows, keywords):
    """Every row must match a keyword, have a rank and a valid type, and appear once."""
    problems, seen = [], set()
    for kw, t in rows:
        if kw not in keywords:
            problems.append(f"top pick: unknown keyword {kw}")
        if t["rank"] is None:
            problems.append(f"top pick: {kw}: no rank")
        if t["type"] not in ("content", "technical"):
            problems.append(f"top pick: {kw} rank {t['rank']}: type must be content or technical")
        if (kw, t["rank"]) in seen:
            problems.append(f"top pick: {kw} rank {t['rank']} is in the file twice")
        seen.add((kw, t["rank"]))
    return problems


def top_pick_counts(rows):
    counts = {}
    for kw, _ in rows:
        counts[kw] = counts.get(kw, 0) + 1
    return dict(sorted(counts.items()))


def load_top_pick(api, rows, keywords, run_date=ACTION_DATE):
    """Adds the Top 5 rows. Stops, adding nothing, if this run date is already loaded
    or a keyword is not in the database."""
    r = api("GET", "keyword_top_pick", f"?select=id&run_date=eq.{run_date}&limit=1",
            prefer="count=exact")
    have = int(r.headers["content-range"].split("/")[1])
    if have:
        sys.exit(f"STOPPED: keyword_top_pick already has {have} rows for {run_date}. Nothing was added.")
    kid = {k["keyword"]: k["id"] for k in api("GET", "keyword", "?select=id,report_name,keyword").json()
           if keywords.get(k["keyword"]) == k["report_name"]}
    missing = sorted({kw for kw, _ in rows if kw not in kid})
    if missing:
        sys.exit("STOPPED: these keywords are not in the database, nothing was added:\n  "
                 + "\n  ".join(missing))
    return add(api, "keyword_top_pick", [{**t, "keyword_id": kid[kw]} for kw, t in rows])


def main_top_pick():
    folder = DATA / "action_items" / ACTION_DATE
    keywords = keyword_names()
    rows = top_pick_rows(folder)
    print(f"Found in {folder / TOP5_FILE}: {len(rows)} rows, {len(top_pick_counts(rows))} keywords")
    for kw, n in top_pick_counts(rows).items():
        print(f"  {n:3}  {kw}")
    problems = check_top_pick(rows, keywords)
    if problems:
        sys.exit("\nSTOPPED: problems, nothing sent:\n  " + "\n  ".join(problems[:20]))
    print("All rows match a keyword.")
    if "--load" not in sys.argv or "--dry-run" in sys.argv:
        print("\nDry run: nothing was sent. To add the rows: python3 load_past_runs.py --top-pick --load")
        return
    api = make_api()
    print("\nAdding rows:")
    load_top_pick(api, rows, keywords)
    n = int(api("GET", "keyword_top_pick", f"?select=id&run_date=eq.{ACTION_DATE}&limit=1",
                prefer="count=exact").headers["content-range"].split("/")[1])
    print(f"\nNow in the database for {ACTION_DATE}: {n}  keyword_top_pick"
          + ("" if n == len(rows) else f"   <- file had {len(rows)}. Send me this output."))


# ---------- copy the Dec 18 rows to the same keywords in a report (--map-to-report N) ----------
# The past runs were loaded under the prompts.json keywords (report_name 'cursorclip-golden-pair',
# no report_id), which the app cannot read. This adds copies under the keyword with exactly the
# same text in report N. Existing rows are never changed. Keywords with no exact match are skipped.

MAP_TABLES = ["keyword_top_pick", "action_item"]


def map_plan(keywords, rows, report_id, source_names, run_date=ACTION_DATE):
    """keywords: keyword rows (id, report_name, report_id, keyword).
    rows: {table: rows of that table for run_date}.
    Returns (pairs, skipped, copies, busy):
      pairs   [(keyword, from_id, to_id, {table: n})]  keywords that will be copied
      skipped [(keyword, from_id, {table: n})]          no exact keyword in the report
      copies  {table: [new rows]}                       id dropped, keyword_id set to the report's
      busy    [(keyword, to_id, {table: n})]            the report keyword already has rows for run_date"""
    target = {k["keyword"]: k["id"] for k in keywords if k.get("report_id") == report_id}
    sources = sorted((k for k in keywords if k["report_name"] in source_names and k.get("report_id") is None),
                     key=lambda k: k["id"])
    pairs, skipped, busy = [], [], []
    copies = {t: [] for t in MAP_TABLES}
    for k in sources:
        mine = {t: [r for r in rows[t] if r["keyword_id"] == k["id"] and r["run_date"] == run_date]
                for t in MAP_TABLES}
        counts = {t: len(mine[t]) for t in MAP_TABLES}
        if not any(counts.values()):
            continue  # nothing saved for this run date
        to = target.get(k["keyword"])
        if to is None:
            skipped.append((k["keyword"], k["id"], counts))
            continue
        pairs.append((k["keyword"], k["id"], to, counts))
        have = {t: sum(1 for r in rows[t] if r["keyword_id"] == to and r["run_date"] == run_date)
                for t in MAP_TABLES}
        if any(have.values()):
            busy.append((k["keyword"], to, have))
        for t in MAP_TABLES:
            copies[t] += [{**{c: v for c, v in r.items() if c != "id"}, "keyword_id": to} for r in mine[t]]
    return pairs, skipped, copies, busy


def print_map_plan(pairs, skipped, copies, report_id, run_date=ACTION_DATE):
    print(f"Copy the {run_date} rows to report {report_id} (exact keyword match only):")
    print(f"  {'keyword':40} {'from id':>7} {'to id':>6} {'keyword_top_pick':>17} {'action_item':>12}")
    for kw, frm, to, n in pairs:
        print(f"  {kw:40} {frm:7} {to:6} {n['keyword_top_pick']:17} {n['action_item']:12}")
    print(f"  {'total to add':40} {'':7} {'':6} {len(copies['keyword_top_pick']):17} {len(copies['action_item']):12}")
    if skipped:
        print(f"\nSkipped, no keyword with exactly this text in report {report_id} (nothing copied):")
        for kw, frm, n in skipped:
            print(f"  {kw:40} {frm:7} {'':6} {n['keyword_top_pick']:17} {n['action_item']:12}")


def main_map_to_report():
    i = sys.argv.index("--map-to-report")
    try:
        report_id = int(sys.argv[i + 1])
    except (IndexError, ValueError):
        sys.exit("Usage: python3 load_past_runs.py --map-to-report <report id> [--load]")
    source_names = set(keyword_names().values())
    api = make_api()  # the dry run reads the database too, it never writes
    keywords = api("GET", "keyword", "?select=id,report_name,report_id,keyword").json()
    rows = {t: api("GET", t, f"?select=*&run_date=eq.{ACTION_DATE}&order=id").json() for t in MAP_TABLES}
    pairs, skipped, copies, busy = map_plan(keywords, rows, report_id, source_names)
    print_map_plan(pairs, skipped, copies, report_id)
    if busy:
        sys.exit("\nSTOPPED: these report keywords already have rows for " + ACTION_DATE
                 + ". Nothing was added:\n  " + "\n  ".join(
                     f"{kw} (id {to}): {n['keyword_top_pick']} keyword_top_pick, {n['action_item']} action_item"
                     for kw, to, n in busy))
    if not pairs:
        sys.exit("\nSTOPPED: nothing to copy. Nothing was added.")
    if "--load" not in sys.argv or "--dry-run" in sys.argv:
        print(f"\nDry run: nothing was added. To add the rows: python3 load_past_runs.py --map-to-report {report_id} --load")
        return
    print("\nAdding rows:")
    for t in MAP_TABLES:
        if copies[t]:
            add(api, t, copies[t])
    print("\nNow in the database for the report keywords:")
    ids = ",".join(str(to) for _, _, to, _ in pairs)
    wrong = False
    for t in MAP_TABLES:
        got = api("GET", t, f"?select=id&run_date=eq.{ACTION_DATE}&keyword_id=in.({ids})&limit=1",
                  prefer="count=exact")
        n = int(got.headers["content-range"].split("/")[1])
        wrong = wrong or n != len(copies[t])
        print(f"  {n:5}  {t}" + ("" if n == len(copies[t]) else f"   <- expected {len(copies[t])}"))
    print("\nSome counts differ. Send me this output." if wrong else "\nAll counts match.")


def check_links(data):
    """Every link must resolve before anything is sent."""
    keywords, checks, mentions, pages, structures, page_checks, reasoning, actions = data
    problems = []
    for name, kw, _ in checks:
        if kw not in keywords:
            problems.append(f"{name}: unknown keyword {kw}")
    for c in page_checks:
        if c["url"] not in pages:
            problems.append(f"page check: no saved page for {c['url']}")
        if c["query"] not in keywords:
            problems.append(f"page check: unknown keyword {c['query']}")
    found = {(f, m["name"]) for f, m in mentions}
    for f, competitor, _ in reasoning:
        if (f, competitor) not in found:
            problems.append(f"reasoning: no mention of {competitor} in {f}")
    for kw, _ in actions:
        if kw not in keywords:
            problems.append(f"action item: unknown keyword {kw}")
    return problems


def expected(data):
    keywords, checks, mentions, pages, structures, page_checks, reasoning, actions = data
    return dict(zip(ORDER, [len(keywords), len(checks), len(mentions), len(pages), len(structures),
                            sum(len(c["results"]) for c in page_checks), len(reasoning), len(actions)]))


# ---------- talk to Supabase ----------

def make_api(stop_on_error=True):
    """stop_on_error=False (worker.py) raises an error instead of exiting.
    SUPABASE_URL and SUPABASE_SECRET_KEY set in the environment win over the file."""
    import os

    import requests

    env = Path(__file__).with_name("supabase.env")
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    url = os.environ.get("SUPABASE_URL", "")
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("SUPABASE_SECRET_KEY=") and not key:
                key = line.split("=", 1)[1].strip().strip("\"'")
            if line.startswith("SUPABASE_URL=") and not url:
                url = line.split("=", 1)[1].strip().strip("\"'")
    if not key:
        sys.exit(f"No SUPABASE_SECRET_KEY found in {env}")
    base = url.rstrip("/") + "/rest/v1/" if url else URL
    headers = {"apikey": key}
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"  # older style keys need this too

    def api(method, table, query="", rows=None, prefer=None):
        h = dict(headers)
        if prefer:
            h["Prefer"] = prefer
        r = requests.request(method, base + table + query, headers=h, json=rows, timeout=120)
        if not r.ok and not stop_on_error:
            raise RuntimeError(f"{table}: {r.status_code} {r.text[:300]}")
        if not r.ok:
            sys.exit(f"\nSTOPPED at table '{table}': {r.status_code} {r.text[:600]}\n"
                     "Send me this message. Do not run it again yet.")
        return r

    return api


def count(api, table):
    r = api("GET", table, "?select=id&limit=1", prefer="count=exact")
    return int(r.headers["content-range"].split("/")[1])


def add(api, table, rows, back="id", size=200):
    saved = []
    for i in range(0, len(rows), size):
        r = api("POST", table, f"?select={back}", clean(rows[i:i + size]), "return=representation")
        saved += r.json()
    print(f"  added {len(saved):5}  {table}")
    return saved


def load(api, data):
    keywords, checks, mentions, pages, structures, page_checks, reasoning, actions = data

    busy = [t for t in ORDER[1:] if count(api, t)]
    if busy:
        sys.exit(f"STOPPED: these tables already have rows: {', '.join(busy)}. Nothing was added.")

    old = api("GET", "keyword", "?select=id,report_name,keyword").json()
    have = {(k["report_name"], k["keyword"]) for k in old}
    new = [k for k in keywords.values() if (k["report_name"], k["keyword"]) not in have]
    old += add(api, "keyword", new, "id,report_name,keyword")
    kid = {k["keyword"]: k["id"] for k in old
           if k["keyword"] in keywords and k["report_name"] == keywords[k["keyword"]]["report_name"]}

    check_id = {}
    for name, kw, row in checks:  # one at a time: raw responses are large
        r = api("POST", "checks", "?select=id", clean([{**row, "keyword_id": kid[kw]}]),
                "return=representation")
        check_id[name] = r.json()[0]["id"]
    print(f"  added {len(check_id):5}  checks")

    saved = add(api, "competitor_mention",
                [{**m, "check_id": check_id[f]} for f, m in mentions], "id,check_id,name,found_by")
    mention_id = {(m["check_id"], m["name"], m["found_by"]): m["id"] for m in saved}

    page_id = {p["url"]: p["id"] for p in add(api, "page", list(pages.values()), "id,url", 10)}
    add(api, "page_structure", [{**s, "page_id": page_id[u]} for u, s in structures], size=10)

    add(api, "competitor_page_check", [
        {"page_id": page_id[c["url"]], "keyword_id": kid[c["query"]], "reason_id": rid,
         **page_check_row(res)}
        for c in page_checks for rid, res in c["results"].items()])

    rows = []
    for f, competitor, row in reasoning:
        cid = check_id[f]
        mid = mention_id.get((cid, competitor, "ai")) or mention_id[(cid, competitor, "list")]
        rows.append({**row, "competitor_mention_id": mid})
    add(api, "reasoning", rows)

    add(api, "action_item", [{**a, "keyword_id": kid[kw]} for kw, a in actions])


def main():
    if "--top-pick" in sys.argv:
        return main_top_pick()
    if "--map-to-report" in sys.argv:
        return main_map_to_report()
    data = collect()
    want = expected(data)
    print("Found in your files:")
    for t in ORDER:
        print(f"  {want[t]:5}  {t}")
    problems = check_links(data)
    if problems:
        sys.exit("\nSTOPPED: broken links, nothing sent:\n  " + "\n  ".join(problems[:20]))
    print("All links resolve.")
    if "--load" not in sys.argv or "--dry-run" in sys.argv:
        print("\nDry run: nothing was sent. To add the rows: python3 load_past_runs.py --load")
        return

    api = make_api()
    print("\nAdding rows:")
    load(api, data)
    print("\nNow in the database:")
    wrong = False
    for t in ORDER:
        n = count(api, t)
        wrong = wrong or n != want[t]
        print(f"  {n:5}  {t}" + ("" if n == want[t] else f"   <- files had {want[t]}"))
    print("\nSome counts differ. Send me this output." if wrong else "\nAll counts match.")


if __name__ == "__main__":
    main()
