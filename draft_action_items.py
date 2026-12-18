"""draft_action_items.py - phase 4: action items (rebuilt 2026-12-18).

Goal: per keyword, per cited competitor page, up to 3 on-page/technical
action items for our own page, each with Priority, Task, Where, Why and a
"Based on" trail back to the evidence. No "How", Effort or Ready prompt yet.

Two parts:
  Part 1 (rule-based, no LLM): fetch_own_site.py fetches our own pages and
    runs the same 84 step 5 checks on them -> data/own_checks/.
  Part 2 (this file): code finds the GAPS, one Haiku call writes the items,
    code sets priority and verifies.

Flow, per phase 2 row of one day:
  1. Gates (code, no LLM). A row gets "no action" with the reason when:
     no phase 3 record for this day/URL; phase 3 verdict FAIL; phase 3 found
     no grounded reason ("I don't know"); its bucket is on hold (discussion
     and backlink - on-page/technical only for now); no CursorClip page is
     configured for the keyword, or it was not fetched / fetch failed.
  2. Gaps (code). Candidate reasons = the reasons phase 3 used for this row
     (cited + used + sent). A gap = the competitor page PASSES the reason's
     check, the reason is usable as a cause (run_checks.is_usable_cause),
     and CursorClip's page FAILS the same check. CursorClip pass -> nothing
     to fix. CursorClip unknown -> not a gap (never guessed). No gap -> no
     action, no LLM call.
  3. Priority (code, never the LLM). For each gap reason: count DISTINCT
     cited competitor pages for this keyword that pass it (CursorClip fails
     it). 3+ pages -> P1, 2 -> P2, 1 -> P3. Pages, not rows: one roundup
     cited for 6 tools is 1 page.
  4. LLM (one Haiku forced-tool call per distinct competitor PAGE, since
     rows that share a page have identical gaps). Prompt = data (Tj's
     examples, style only) + instruction + input (phase 1 context, phase 2
     facts, phase 3 cited facts and reads, both check results per gap).
  5. Verifier (code, rule-based). Every item: task/where/why/based_on/quote
     non-empty; at most 3 items; `where` is the configured CursorClip URL or
     "site-wide"; the quote is real reason text (draft_reasoning.verify(),
     unchanged); no rule ids; every number in task/why appears in the input;
     priority equals the code's value. On FAIL: one retry with the reason
     fed back. Still FAIL -> the page's items are dropped and marked FAIL.

Usage:
  python3 fetch_own_site.py                          # part 1 first
  python3 draft_action_items.py --date 2026-12-18 --dry-run   # gaps + priorities, no LLM
  python3 draft_action_items.py --date 2026-12-18             # full run
  add --keyword "loom cheaper alternative" to limit, --show-prompt to print prompts

Output: data/action_items/<date>/action_items.json and action_items.csv
(columns ready to paste into the sheet tab).
"""
import argparse
import csv
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import check_citations
import checks_v1
import draft_reasoning as dr
import fetch_own_site
import run_checks
from fetch_structure import STRUCT_DIR, _key

BASE_DIR = Path(__file__).parent
EXAMPLES_FILE = BASE_DIR / "data" / "action_item_examples.json"
PROMPTS_FILE = BASE_DIR / "data" / "prompts.json"
OUT_DIR = BASE_DIR / "data" / "action_items"

PIPELINE = "phase4-v1"
MODEL = dr.DRAFT_MODEL  # Haiku by default (REASONING_MODEL env var overrides)
MAX_ITEMS = 3
ACTION_BUCKETS = {"article"}  # on-page/technical only; discussion + backlink on hold
SITE_WIDE = "site-wide"
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")

CSV_COLUMNS = ["Keyword", "Status", "Priority", "Task", "Where", "Why", "Based on",
               "Competitor page check", "CursorClip check", "Pages backing it",
               "Competitors", "Source URL", "Verdict", "Notes"]


# ------------------------------------------------------------------ inputs

def load_examples() -> list[dict]:
    if not EXAMPLES_FILE.exists():
        return []
    return json.loads(EXAMPLES_FILE.read_text(encoding="utf-8")).get("examples", [])


def phase1_context(keyword: str) -> dict:
    """Phase 1: the tracked prompt's own context (position, impressions).
    GSC/GA4 are not connected yet, so these are usually empty."""
    if not PROMPTS_FILE.exists():
        return {}
    for p in json.loads(PROMPTS_FILE.read_text(encoding="utf-8")):
        if p.get("keyword") == keyword:
            return {k: p.get(k) for k in ("position", "impressions") if p.get(k) is not None}
    return {}


def phase2_file_facts(date: str | None) -> dict:
    """keyword -> {overview_present, cursorclip_named, check_file}."""
    out = {}
    for path in dr.check_files(date):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        out[d.get("keyword")] = {"overview_present": d.get("overview_present"),
                                 "cursorclip_named": d.get("named"), "check_file": path.name}
    return out


def phase2_rows(date: str | None, keyword: str | None = None) -> list[dict]:
    """Phase 2 rows, de-duplicated (a competitor can be both known and
    discovered: same keyword + name + URL is one row)."""
    seen, rows = set(), []
    for r in dr.iter_all_rows(date):
        if keyword and r["keyword"] != keyword:
            continue
        k = (r["keyword"], r["competitor"].strip().lower(), r.get("source_url"))
        if k in seen:
            continue
        seen.add(k)
        rows.append(r)
    return rows


def load_phase3(row: dict) -> dict | None:
    p = dr.reasoning_cache_path(row)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def cached_checks(url: str, keyword: str, labels: dict) -> dict | None:
    """Competitor page checks, re-run (code only) from the structure phase 3
    already fetched. Never fetches: phase 4 adds no competitor network calls."""
    p = STRUCT_DIR / f"{_key(url)}.json"
    if not p.exists():
        return None
    return checks_v1.run_all(json.loads(p.read_text(encoding="utf-8")), labels, {"query": keyword})


# ------------------------------------------------------------------ gates + gaps

def gate(row: dict, rec: dict | None) -> str | None:
    """None = row can produce action items; else the plain-words reason it can't."""
    if rec is None:
        return "no phase 3 record (run draft_reasoning.py for this day)"
    if rec.get("check_file") != row.get("_found_in_file") or rec.get("source_url") != row.get("source_url"):
        return "phase 3 record is from another day or URL (re-run draft_reasoning.py for this day)"
    bucket = rec.get("bucket") or dr.resolve_bucket(row.get("source_type"))
    if bucket not in ACTION_BUCKETS:
        return f"bucket '{bucket}' is on hold (on-page and technical only for now)"
    if not str(rec.get("verdict", "")).startswith("PASS"):
        return "phase 3 reasoning FAILed the verifier - not usable"
    res = rec.get("result") or {}
    if not res.get("grounded") or (res.get("my_read") or "").lower().startswith("i don't know"):
        why = rec.get("skip_reason") or "no grounded reason"
        return f"phase 3 found no grounded reason ({why})"
    return None


def own_page_problem(own_url: str | None, own: dict | None) -> str | None:
    """None = CursorClip's page for this keyword is fetched and checked."""
    if own_url is None:
        return "no CursorClip page configured for this keyword (data/own_pages.json)"
    if own is None:
        return "CursorClip page not fetched yet (run fetch_own_site.py)"
    if own.get("url") != own_url:
        return "CursorClip page was fetched for a different URL (re-run fetch_own_site.py)"
    if not own.get("ok"):
        return f"CursorClip page fetch failed: {own.get('error')}"
    return None


def candidate_reasons(rec: dict, chunks: dict) -> list[str]:
    """Reason ids phase 3 used for this row: cited + used + sent to the LLM."""
    res = rec.get("result") or {}
    cids = [res.get("cited_chunk_id")] + list(res.get("used_chunk_ids") or [])
    ids = [chunks[c]["reason_id"] for c in cids if c in chunks and chunks[c].get("reason_id")]
    ids += [r["id"] for r in rec.get("all_passed_reasons") or [] if r.get("sent_to_llm")]
    return list(dict.fromkeys(ids))  # unique, order kept


def find_gaps(cands: list[str], theirs: dict, ours: dict, reason_chunks: dict) -> tuple[list[dict], dict]:
    """Gaps = competitor passes + usable as a cause + CursorClip fails.
    Also returns a log: reason id -> why it is or isn't a gap."""
    gaps, log = [], {}
    for rid in cands:
        t, o, meta = theirs.get(rid), ours.get(rid), reason_chunks.get(rid, {})
        if not t or t.get("status") != "pass":
            log[rid] = "competitor page does not pass it on re-check"
        elif not run_checks.is_usable_cause(t, meta):
            log[rid] = "not usable as a cause"
        elif not o:
            log[rid] = "no CursorClip result"
        elif o.get("status") == "pass":
            log[rid] = "CursorClip already passes"
        elif o.get("status") != "fail":
            log[rid] = f"CursorClip status is '{o.get('status')}' - not decided, not guessed"
        else:
            log[rid] = "GAP"
            gaps.append({"id": rid, "chunk_id": meta.get("chunk_id"), "heading": meta.get("heading", rid),
                         "reason_text": meta.get("text", ""), "confidence": meta.get("confidence", "?"),
                         "theirs": t.get("value"), "theirs_note": t.get("note"),
                         "ours": o.get("value"), "ours_note": o.get("note")})
    return gaps, log


def count_support(rid: str, page_checks: dict) -> int:
    """Distinct cited competitor pages (this keyword) that pass this reason."""
    return sum(1 for res in page_checks.values() if (res.get(rid) or {}).get("status") == "pass")


def priority_from_count(n: int) -> str:
    return "P1" if n >= 3 else "P2" if n == 2 else "P3"


# ------------------------------------------------------------------ prompt + tool

def _short(v, n: int = 220) -> str:
    t = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return t if len(t) <= n else t[: n - 1] + "…"


def build_input(job: dict) -> str:
    """The INPUT section. Also the only text numbers may come from."""
    ctx = job["phase1"]
    lines = [
        "## INPUT",
        f"Keyword: {job['keyword']}",
        "Phase 1 (tracked prompt context): "
        + (", ".join(f"{k} {v}" for k, v in ctx.items()) if ctx else "Search Console / GA4 not connected yet - no position or traffic numbers."),
        f"Phase 2: AI Overview present: {job['phase2'].get('overview_present')}; "
        f"CursorClip named in it: {job['phase2'].get('cursorclip_named')}",
        f"Cited competitor page: {job['source_url']} (source type: {job['source_type']})",
        f"Competitor(s) the AI named with this page: {', '.join(job['competitors'])}",
        f"CursorClip's own page for this keyword: {job['own_url']}",
        "",
        "Phase 3 (verified reasoning about why the competitor page was cited):",
    ]
    for p3 in job["phase3"]:
        lines.append(f"- {p3['competitor']}: cited fact \"{p3['cited_fact']}\" ({p3['cited_chunk_id']}). Read: {p3['my_read']}")
    lines += ["", "GAPS (competitor page passes the check, CursorClip's page fails it). Write items only for these:"]
    for g in job["gaps"]:
        lines += [
            f"### chunk_id: {g['chunk_id']}   priority (set by code): {g['priority']}   "
            f"cited pages passing it: {g['support']}",
            f"Competitor page check finding: {_short(g['theirs'])}" + (f" ({g['theirs_note']})" if g.get("theirs_note") else ""),
            f"CursorClip page check finding: {_short(g['ours'])}" + (f" ({g['ours_note']})" if g.get("ours_note") else ""),
            "REASON TEXT (cited_fact must be copied exactly from here):",
            g["reason_text"],
            "",
        ]
    return "\n".join(lines)


INSTRUCTION = f"""## INSTRUCTION
Write up to {MAX_ITEMS} action items that fix the GAPS for CursorClip's own page.
Base every item on the cited facts and the check findings first, then on the phase 3 read.
Rules:
- One item per gap at most. Never more than {MAX_ITEMS} items. Fewer is fine.
- task: one imperative sentence, 20 words or fewer, saying what to change on CursorClip's page.
- where: exactly one of the allowed values.
- why: 2 sentences, 3 at most. Say what the competitor page does (from its check finding or the
  phase 3 read), then what CursorClip's page does instead (from its check finding). Plain words.
- based_on_chunk_id: the chunk_id of the gap this item fixes.
- cited_fact: copied word for word from that gap's REASON TEXT. Never from the page or a check finding.
- On-page and technical only. No submissions, outreach, backlinks, Reddit or YouTube work.
- Never invent a number, date, price, title or fact that is not in the INPUT. Never name a rule id like R009.
- The EXAMPLES show style only. Never reuse their facts or numbers.
- If a fact about CursorClip that you need is not in the INPUT, write [VERIFY: what to check]."""


def build_prompt(job: dict, examples: list[dict]) -> str:
    ex = ["## EXAMPLES (Tj's own action items - style, length and specificity only; their facts are NOT inputs)"]
    for e in examples:
        ex.append(f"- Task: {e['task']}\n  Where: {e['where']}\n  Why: {e['why']}")
    return "\n".join(ex) + "\n\n" + INSTRUCTION + "\n\n" + job["input_text"]


def build_tool(gap_chunk_ids: list[str], allowed_where: list[str]) -> dict:
    return {
        "name": "write_action_items",
        "description": f"Up to {MAX_ITEMS} on-page/technical action items, each fixing one listed gap.",
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "maxItems": MAX_ITEMS,
                    "items": {
                        "type": "object",
                        "properties": {
                            "task": {"type": "string", "description": "One imperative sentence, 20 words or fewer."},
                            "where": {"type": "string", "enum": allowed_where},
                            "why": {"type": "string", "description": "2 sentences, 3 max. Only facts from the INPUT."},
                            "based_on_chunk_id": {"type": "string", "enum": gap_chunk_ids},
                            "cited_fact": {"type": "string", "description": (
                                "Copied EXACTLY, word for word, from the REASON TEXT of based_on_chunk_id. "
                                "Never from the page or a check finding; never shortened or reworded.")},
                        },
                        "required": ["task", "where", "why", "based_on_chunk_id", "cited_fact"],
                    },
                },
            },
            "required": ["items"],
        },
    }


# ------------------------------------------------------------------ verifier (rule-based)

def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUM_RE.findall(text or "")}


def verify_items(items: list[dict], job: dict) -> str:
    if not items:
        return "FAIL (no items returned although gaps exist)"
    if len(items) > MAX_ITEMS:
        return f"FAIL ({len(items)} items, max {MAX_ITEMS})"
    gap_by_cid = {g["chunk_id"]: g for g in job["gaps"]}
    text_by_id = {cid: g["reason_text"] for cid, g in gap_by_cid.items()}
    allowed_where = {job["own_url"], SITE_WIDE}
    input_numbers = _numbers(job["input_text"])
    cids = [it.get("based_on_chunk_id") for it in items]
    if len(cids) != len(set(cids)):
        return "FAIL (two items fix the same gap - one item per gap)"
    for i, it in enumerate(items, 1):
        for f in ("task", "where", "why", "based_on_chunk_id", "cited_fact", "priority"):
            if not str(it.get(f) or "").strip():
                return f"FAIL (item {i}: '{f}' is empty)"
        if it["where"] not in allowed_where:
            return f"FAIL (item {i}: where '{it['where']}' is not CursorClip's page or site-wide)"
        quote_check = dr.verify({"grounded": True, "cited_fact": it["cited_fact"],
                                 "cited_chunk_id": it["based_on_chunk_id"], "my_read": it["why"],
                                 "used_chunk_ids": [it["based_on_chunk_id"]]},
                                set(gap_by_cid), text_by_id)
        if not quote_check.startswith("PASS"):
            return f"FAIL (item {i}: {quote_check[6:-1] if quote_check.startswith('FAIL (') else quote_check})"
        if dr.RULE_ID_RE.search(f"{it['task']} {it['why']}"):
            return f"FAIL (item {i}: names a rule id)"
        invented = sorted(_numbers(f"{it['task']} {it['why']}") - input_numbers)
        if invented:
            return f"FAIL (item {i}: number(s) {invented} not in the input)"
        expected = gap_by_cid[it["based_on_chunk_id"]]["priority"]
        if it["priority"] != expected:
            return f"FAIL (item {i}: priority {it['priority']} != code's {expected})"
    return "PASS"


def attach_priority(items: list[dict], job: dict) -> list[dict]:
    gap_by_cid = {g["chunk_id"]: g for g in job["gaps"]}
    return [{**it, "priority": (gap_by_cid.get(it.get("based_on_chunk_id")) or {}).get("priority", "")} for it in items]


# ------------------------------------------------------------------ LLM call (+ one retry)

def _call(prompt: str, tool: dict) -> list[dict] | None:
    resp = check_citations._get_anthropic_client().messages.create(
        model=MODEL, max_tokens=1500, tools=[tool],
        tool_choice={"type": "tool", "name": tool["name"]},
        messages=[{"role": "user", "content": prompt}])
    block = next((b for b in resp.content if b.type == "tool_use"), None)
    return None if block is None else list(block.input.get("items") or [])


def draft_items(job: dict, examples: list[dict], show_prompt: bool = False) -> dict:
    prompt = build_prompt(job, examples)
    if show_prompt:
        print("=" * 70 + f"\n{prompt}\n" + "=" * 70)
    tool = build_tool([g["chunk_id"] for g in job["gaps"]], [job["own_url"], SITE_WIDE])
    out = {"llm_calls": 1, "retried": False, "first_attempt": None}
    items = _call(prompt, tool)
    items = attach_priority(items, job) if items is not None else None
    verdict = verify_items(items, job) if items is not None else "FAIL (no tool call returned)"
    if verdict.startswith("FAIL"):
        out["first_attempt"] = {"verdict": verdict, "items": items}
        feedback = (prompt + "\n\n## YOUR PREVIOUS ANSWER WAS REJECTED\n" + f"Reason: {verdict}\n"
                    + f"Your items: {json.dumps(items, ensure_ascii=False)}\n"
                    + "Answer again and fix exactly that. Follow every rule in the INSTRUCTION.")
        items = _call(feedback, tool)
        items = attach_priority(items, job) if items is not None else None
        verdict = verify_items(items, job) if items is not None else "FAIL (no tool call returned)"
        out.update(llm_calls=2, retried=True)
    out["verdict"] = verdict
    out["items"] = items if verdict == "PASS" else []
    return out


# ------------------------------------------------------------------ build jobs

def build_jobs(date: str | None, keyword: str | None, labels: dict, chunks: dict) -> tuple[list[dict], list[dict]]:
    """Returns (jobs, no_action_rows). A job = one distinct cited competitor
    page for one keyword that has at least one gap."""
    reason_chunks = dr.reason_chunks_by_reason_id(chunks)
    facts = phase2_file_facts(date)
    rows = phase2_rows(date, keyword)
    no_action, jobs_by_page = [], {}
    by_kw: dict[str, list[dict]] = {}
    for r in rows:
        by_kw.setdefault(r["keyword"], []).append(r)

    for kw, kw_rows in by_kw.items():
        own_url = next((u for k, u in fetch_own_site.own_targets() if k == kw), None)
        own = fetch_own_site.load_own_checks(kw) if own_url else None
        own_block = own_page_problem(own_url, own)

        # distinct cited competitor pages for this keyword (support counting)
        page_checks = {}
        for r in kw_rows:
            url = r.get("source_url")
            if (url and url not in page_checks and dr.resolve_bucket(r.get("source_type")) in ACTION_BUCKETS
                    and not (urlparse(url).hostname or "").endswith("google.com")):
                res = cached_checks(url, kw, labels)
                if res is not None:
                    page_checks[url] = res

        for r in kw_rows:
            rec = load_phase3(r)
            why_not = gate(r, rec) or own_block
            if why_not:
                no_action.append({**r, "notes": why_not})
                continue
            theirs = page_checks.get(r["source_url"])
            if theirs is None:
                no_action.append({**r, "notes": "competitor page structure not saved (re-run draft_reasoning.py)"})
                continue
            gaps, log = find_gaps(candidate_reasons(rec, chunks), theirs, own["results"], reason_chunks)
            if not gaps:
                no_action.append({**r, "notes": "no gap: " + "; ".join(f"{k}: {v}" for k, v in log.items())})
                continue
            for g in gaps:
                g["support"] = count_support(g["id"], page_checks)
                g["priority"] = priority_from_count(g["support"])
            res = rec.get("result") or {}
            p3 = {"competitor": r["competitor"], "cited_fact": res.get("cited_fact", ""),
                  "cited_chunk_id": res.get("cited_chunk_id", ""), "my_read": res.get("my_read", "")}
            key = (kw, r["source_url"])
            if key in jobs_by_page:  # same page, more competitors: identical gaps
                j = jobs_by_page[key]
                j["competitors"].append(r["competitor"])
                j["phase3"].append(p3)
                continue
            jobs_by_page[key] = {
                "keyword": kw, "source_url": r["source_url"], "source_type": r.get("source_type"),
                "competitors": [r["competitor"]], "own_url": own_url, "gaps": gaps, "gap_log": log,
                "phase1": phase1_context(kw), "phase2": facts.get(kw, {}), "phase3": [p3],
                "check_file": r.get("_found_in_file"),
            }
    jobs = list(jobs_by_page.values())
    for j in jobs:
        j["input_text"] = build_input(j)
    return jobs, no_action


# ------------------------------------------------------------------ output

def item_rows(job: dict) -> list[dict]:
    gap_by_cid = {g["chunk_id"]: g for g in job["gaps"]}
    out, seen = [], set()
    for it in job.get("items") or []:
        k = re.sub(r"\W+", " ", it["task"].lower()).strip()
        if k in seen:
            continue
        seen.add(k)
        g = gap_by_cid[it["based_on_chunk_id"]]
        out.append({"Keyword": job["keyword"], "Status": "action", "Priority": it["priority"],
                    "Task": it["task"], "Where": it["where"], "Why": it["why"],
                    "Based on": f"{g['heading']}: \"{it['cited_fact']}\"",
                    "Competitor page check": _short(g["theirs"]), "CursorClip check": _short(g["ours"]),
                    "Pages backing it": g["support"], "Competitors": ", ".join(job["competitors"]),
                    "Source URL": job["source_url"], "Verdict": job["verdict"], "Notes": ""})
    if not out:
        out.append({"Keyword": job["keyword"], "Status": "no action", "Priority": "", "Task": "", "Where": "",
                    "Why": "", "Based on": "", "Competitor page check": "", "CursorClip check": "",
                    "Pages backing it": "", "Competitors": ", ".join(job["competitors"]),
                    "Source URL": job["source_url"], "Verdict": job.get("verdict", ""),
                    "Notes": "items failed the verifier twice - dropped, not shipped"})
    return out


def no_action_row(r: dict) -> dict:
    return {c: "" for c in CSV_COLUMNS} | {"Keyword": r["keyword"], "Status": "no action",
                                           "Competitors": r["competitor"], "Source URL": r.get("source_url") or "",
                                           "Notes": r["notes"]}


def save(date_label: str, jobs: list[dict], no_action: list[dict]) -> Path:
    d = OUT_DIR / date_label
    d.mkdir(parents=True, exist_ok=True)
    (d / "action_items.json").write_text(json.dumps(
        {"pipeline": PIPELINE, "model": MODEL, "jobs": jobs, "no_action": no_action},
        indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    order = {"P1": 0, "P2": 1, "P3": 2, "": 3}
    rows = [x for j in jobs for x in item_rows(j)]
    rows.sort(key=lambda x: (x["Keyword"], order.get(x["Priority"], 3)))
    rows += sorted((no_action_row(r) for r in no_action), key=lambda x: x["Keyword"])
    with (d / "action_items.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return d


# ------------------------------------------------------------------ CLI

def main() -> None:
    ap = argparse.ArgumentParser(description="Phase 4: action items from phase 2 + 3 + own-page checks")
    ap.add_argument("--date", help="phase 2 run date, e.g. 2026-12-18 (default: newest per prompt)")
    ap.add_argument("--keyword", help="limit to one keyword")
    ap.add_argument("--dry-run", action="store_true", help="show gaps and priorities; no LLM calls, nothing saved")
    ap.add_argument("--show-prompt", action="store_true")
    args = ap.parse_args()

    labels = run_checks.load_labels()
    chunks = dr.load_chunks()
    jobs, no_action = build_jobs(args.date, args.keyword, labels, chunks)
    print(f"{len(jobs)} competitor page(s) with gaps -> {len(jobs)} LLM call(s) (+1 retry each at most); "
          f"{len(no_action)} row(s) with no action.\n")
    for j in jobs:
        print(f"  [{j['keyword']}] {j['source_url']}  ({', '.join(j['competitors'])})")
        for g in j["gaps"]:
            print(f"      {g['priority']}  {g['id']} {g['heading'][:60]}  ({g['support']} page(s))")
    if args.dry_run:
        print("\nNo action:")
        for r in no_action:
            print(f"  [{r['keyword']}] {r['competitor']}: {r['notes'][:110]}")
        print("\nDry run: no LLM calls, nothing saved.")
        return

    check_citations.load_env(dr.ENV_FILE)
    examples = load_examples()
    calls = 0
    print()
    for j in jobs:
        j.update(draft_items(j, examples, args.show_prompt))
        calls += j["llm_calls"]
        print(f"  {j['verdict'][:60]:60s} {len(j['items'])} item(s){'  [retried]' if j['retried'] else ''}  "
              f"[{j['keyword']}] {', '.join(j['competitors'])}")
    d = save(args.date or "latest", jobs, no_action)
    print(f"\n{calls} LLM call(s). Saved {d.relative_to(BASE_DIR)}/action_items.csv and .json")


if __name__ == "__main__":
    main()
