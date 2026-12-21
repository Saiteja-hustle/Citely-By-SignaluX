#!/usr/bin/env python3
"""Add new pipeline results to the database. Run it after every pipeline run.

  python3 sync_runs.py --preview   shows what would be added, adds nothing
  python3 sync_runs.py             adds it

It only adds rows. It never edits or deletes. It is safe to run twice.
It needs load_past_runs.py and supabase.env in the same folder.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime

import load_past_runs as L

STRUCT_FIELDS = ["title", "meta_description", "canonical", "robots_meta", "headings", "lists",
                 "tables", "faq", "dates", "schema", "author", "links"]


def when(text):
    """Turn a timestamp into something comparable, whatever its number of decimals."""
    text = text.replace("Z", "+00:00")
    text = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), text)
    return datetime.fromisoformat(text)


def fetch_all(api, table, columns):
    """Read every row, 1000 at a time."""
    rows = []
    while True:
        part = api("GET", table, f"?select={columns}&order=id&limit=1000&offset={len(rows)}").json()
        rows += part
        if len(part) < 1000:
            return rows


class Sync:
    def __init__(self, api, preview):
        self.api, self.preview = api, preview
        self.added = dict.fromkeys(L.ORDER, 0)
        self.notes = []
        self.fake_id = 0

    def add(self, table, row):
        """Add one row and return its id. In preview, only count it."""
        self.added[table] += 1
        if self.preview:
            self.fake_id -= 1
            return self.fake_id
        r = self.api("POST", table, "?select=id", L.clean([row]), "return=representation")
        return r.json()[0]["id"]


def read_actions():
    """Every dated action item folder, not only the first one."""
    actions, first = [], L.ACTION_DATE
    folders = sorted(p.name for p in (L.DATA / "action_items").iterdir()
                     if p.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", p.name) and p.name >= first)
    for day in folders:
        L.ACTION_DATE = day
        actions += L.collect()[7]
    L.ACTION_DATE = first
    return actions


def sync(api, preview):
    keywords, checks, mentions, pages, _, page_checks, reasoning, _ = L.collect()
    s = Sync(api, preview)

    # keyword
    kid = {(k["report_name"], k["keyword"]): k["id"]
           for k in fetch_all(api, "keyword", "id,report_name,keyword")}
    for key, row in keywords.items():
        full = (row["report_name"], row["keyword"])
        if full not in kid:
            kid[full] = s.add("keyword", row)
    kid = {name: kid[(row["report_name"], name)] for name, row in keywords.items()}

    # checks: same keyword at the same time = already there
    have = {(c["keyword_id"], when(c["checked_at"])): c["id"]
            for c in fetch_all(api, "checks", "id,keyword_id,checked_at")}
    check_id, check_kw = {}, {}
    for name, kw, row in checks:
        if kw not in kid:
            s.notes.append(f"{name}: keyword '{kw}' is not in prompts.json, skipped")
            continue
        key = (kid[kw], when(row["checked_at"]))
        if key not in have:
            have[key] = s.add("checks", {**row, "keyword_id": kid[kw]})
        check_id[name], check_kw[name] = have[key], kw

    # competitor_mention
    have = {(m["check_id"], m["name"], m["found_by"]): m["id"]
            for m in fetch_all(api, "competitor_mention", "id,check_id,name,found_by")}
    for name, row in mentions:
        if name not in check_id:
            continue
        key = (check_id[name], row["name"], row["found_by"])
        if key not in have:
            have[key] = s.add("competitor_mention", {**row, "check_id": check_id[name]})
    mention_id = have

    # page: same url fetched at the same time = already there
    page_rows = fetch_all(api, "page", "id,url,fetched_at")
    by_time = {(p["url"], when(p["fetched_at"])): p["id"] for p in page_rows}
    latest = {}

    def remember(url, stamp, pid):
        by_time[(url, stamp)] = pid
        if url not in latest or stamp >= latest[url][0]:
            latest[url] = (stamp, pid)

    for p in page_rows:
        remember(p["url"], when(p["fetched_at"]), p["id"])
    for url, row in pages.items():
        stamp = when(row["fetched_at"])
        if (url, stamp) not in by_time:
            remember(url, stamp, s.add("page", row))

    # page_structure: add only when it differs from the last one saved for that url
    saved = {r["page_id"]: r for r in
             fetch_all(api, "page_structure", "id,page_id," + ",".join(STRUCT_FIELDS))}
    url_of = {pid: (url, stamp) for (url, stamp), pid in by_time.items()}
    structured = {}  # url -> (time, page id, contents) of its newest saved structure
    for pid, row in saved.items():
        url, stamp = url_of[pid]
        if url not in structured or stamp > structured[url][0]:
            structured[url] = (stamp, pid, {f: row[f] for f in STRUCT_FIELDS})
    for f in sorted((L.DATA / "structure").glob("*.json")):
        raw = L.read(f)
        url = raw["url"]
        if url not in latest:
            continue  # no page row, so nothing uses it
        now = L.clean(L.pick(raw, *STRUCT_FIELDS))
        if url in structured and structured[url][2] == now:
            continue
        pid, stamp = latest[url][1], latest[url][0]
        if pid in saved:  # that page row already has an older structure: make a new one
            stamp = when(raw["fetched_at"])
            pid = by_time.get((url, stamp))
            if pid in saved:
                s.notes.append(f"structure changed but has the same fetch time, not added: {url}")
                continue
            if pid is None:
                pid = s.add("page", {
                    "url": url, "resolved_url": url, "fetched_at": raw["fetched_at"], "ok": True,
                    "status_code": raw.get("http_status"), "error": None, "title": raw.get("title"),
                    "text": raw.get("text"), "word_count": len((raw.get("text") or "").split())})
                remember(url, stamp, pid)
        s.add("page_structure", {**now, "page_id": pid})
        saved[pid] = now
        structured[url] = (stamp, pid, now)

    # competitor_page_check: belongs to the page row whose structure was checked
    have = {(r["page_id"], r["keyword_id"], r["reason_id"]): (r["status"], r["value"])
            for r in fetch_all(api, "competitor_page_check",
                               "id,page_id,keyword_id,reason_id,status,value")}
    changed = 0
    for c in page_checks:
        url, kw = c["url"], c["query"]
        page = structured[url][1] if url in structured else latest.get(url, (None, None))[1]
        if page is None or kw not in kid:
            s.notes.append(f"page checks skipped, no page or unknown keyword: {url}")
            continue
        for rid, res in c["results"].items():
            key = (page, kid[kw], rid)
            row = L.pick(res, "checker_type", "use_as", "status", "value", "note")
            if key not in have:
                s.add("competitor_page_check",
                      {**row, "page_id": page, "keyword_id": kid[kw], "reason_id": rid})
            elif have[key] != (row["status"], L.clean(row["value"])):
                changed += 1
    if changed:
        s.notes.append(f"{changed} page check results changed for a page that was not re-fetched: "
                       "NOT added. Send me this line.")

    # reasoning: the same text for the same competitor and keyword = already there
    mention_info = {mid: (cid, name) for (cid, name, _), mid in mention_id.items()}
    check_keyword = {c["id"]: c["keyword_id"] for c in fetch_all(api, "checks", "id,keyword_id")}
    for name, kw in check_kw.items():
        check_keyword[check_id[name]] = kid[kw]

    def identity(row, mid):
        cid, competitor = mention_info[mid]
        if row.get("my_read"):
            return (check_keyword[cid], competitor, row["my_read"], row.get("cited_chunk_id"))
        return (mid, row.get("verdict"), row.get("skip_reason"), row.get("llm_called"),
                row.get("model"), row.get("bucket"))

    have = {identity(r, r["competitor_mention_id"]) for r in fetch_all(
        api, "reasoning", "id,competitor_mention_id,my_read,cited_chunk_id,verdict,"
                          "skip_reason,llm_called,model,bucket")}
    for name, competitor, row in reasoning:
        cid = check_id.get(name)
        mid = mention_id.get((cid, competitor, "ai")) or mention_id.get((cid, competitor, "list"))
        if mid is None:
            s.notes.append(f"reasoning skipped, no mention of {competitor} in {name}")
            continue
        key = identity(L.clean(row), mid)
        if key not in have:
            row = {k: v for k, v in row.items() if k != "created_at"}  # database fills the time
            s.add("reasoning", {**row, "competitor_mention_id": mid})
            have.add(key)
    other = sum(1 for f in (L.DATA / "reasoning").rglob("*.json")
                if L.read(f).get("pipeline") != "step6-checks-v1")

    # action_item
    def action_key(a, keyword_id):
        if a["status"] == "action":
            return (keyword_id, a["run_date"], a["based_on_chunk_id"])
        return (keyword_id, a["run_date"], a["status"], a["based_on_chunk_id"],
                a["competitors"], a["source_urls"])

    have = {action_key(a, a["keyword_id"]): a.get("task") for a in fetch_all(
        api, "action_item",
        "id,keyword_id,run_date,status,based_on_chunk_id,competitors,source_urls,task")}
    rewritten = 0
    for kw, row in read_actions():
        if kw not in kid:
            s.notes.append(f"action item skipped, unknown keyword: {kw}")
            continue
        key = action_key(row, kid[kw])
        if key not in have:
            s.add("action_item", {**row, "keyword_id": kid[kw]})
            have[key] = row["task"]
        elif row["status"] == "action" and have[key] != L.clean(row["task"]):
            rewritten += 1
    if rewritten:
        s.notes.append(f"{rewritten} action items were rewritten on the same date: "
                       "the first version is kept, the new text is NOT added.")

    print("Would add:" if preview else "Added:")
    for t in L.ORDER:
        print(f"  {s.added[t]:5}  {t}")
    print(f"Not loaded: {other} reasoning files from other pipeline versions.")
    for note in s.notes:
        print("NOTE:", note)
    return s.added


if __name__ == "__main__":
    unknown = [a for a in sys.argv[1:] if a != "--preview"]
    if unknown:
        sys.exit(f"Unknown option {unknown[0]}. Nothing was done.")
    sync(L.make_api(), "--preview" in sys.argv)
