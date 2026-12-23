"""draft_action_items.py - phase 4: action items (v2, 2026-12-18).

Goal: per keyword, on-page/technical action items built ONLY from what the
cited competitor pages do. No input from CursorClip's own page: phase 4 is
unbiased, so every keyword gets items, even for a client with no page yet.
Comparing items against the client's own page (already done / needs edit /
needs a new page) is phase 5 (parked; fetch_own_site.py is kept for it).

Flow, per keyword of one day:
  1. Gates (code, no LLM). A phase 2 row gets "no action" with the reason when:
     no phase 3 record for this day/URL; phase 3 verdict FAIL; no grounded
     reason; bucket on hold (discussion and backlink - on-page/technical only);
     the competitor page structure was not saved.
  2. Signals (code). Candidate reasons = the reasons phase 3 used for the row
     (cited + used + sent). A signal = the competitor page PASSES the reason's
     check and the reason is usable as a cause (run_checks.is_usable_cause).
     Thin-page rule: a page with fewer than MIN_SECTIONS H2 sections (with a
     paragraph under them) can't count as passing a section-based check
     (R009-style "most H2s open short" passes vacuously on a 1-H2 page).
  3. Merge (code). One signal per keyword + reason, backed by every cited page
     that passes it. So one item per reason per keyword, not one per page.
  4. Priority (code, never the LLM). Distinct cited competitor pages for this
     keyword passing the reason: 3+ -> P1, 2 -> P2, 1 -> P3. Technical reasons
     (site structure + technical AEO, R050-R084) are always P3: we don't yet
     know whether tags and site structure move the needle (Tj, 2026-12-19).
  5. LLM (Haiku, forced tool). One call per keyword per batch of up to 3
     signals (highest priority first), so no signal is dropped. Prompt = data
     (Tj's examples, style only) + instruction + input (phase 1 context,
     phase 2 facts, phase 3 cited facts/reads, check findings per backing page).
  6. Verifier (code, rule-based). Every item: fields non-empty; at most 3; one
     item per signal; `where` is "page targeting: <keyword>" or "site-wide";
     the quote is real text from the reason's Explanation line
     (draft_reasoning.verify(), unchanged); no rule ids; every number in
     task/why appears in the input; priority equals the code's value.
     Checked per item: passing items are kept. If any item fails, one retry
     with the failures fed back; the retry can only fill signals still
     missing. An item that fails twice is dropped and its signal is shown as
     "no action" with the failure reason. Other items in the batch stay.

Usage:
  python3 draft_action_items.py --date 2026-12-18 --dry-run   # signals + priorities + call count, no LLM
  python3 draft_action_items.py --date 2026-12-18             # full run
  add --keyword "loom cheaper alternative" to limit, --show-prompt to print prompts

  7. Scope (code). Each item is "this page only" (one cited page backs it) or
     "shared (N pages)". In a per-row view a row shows only its page-only
     items; shared items show up in the keyword top 5.
  8. Keyword top 5 (code, no LLM call). Per keyword, picked from the items
     already written: content items first, then technical; within each group
     by priority, then by the number of cited pages backing it. Fewer than 5
     items -> the keyword shows what it has.

Output: data/action_items/<date>/action_items.json + .csv,
        keyword_top5.json + .csv
"""
import argparse
import csv
import inspect
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import check_citations
import checks_v1
import draft_reasoning as dr
import run_checks
from fetch_structure import STRUCT_DIR, _key

BASE_DIR = Path(__file__).parent
EXAMPLES_FILE = BASE_DIR / "data" / "action_item_examples.json"
PROMPTS_FILE = BASE_DIR / "data" / "prompts.json"
OUT_DIR = BASE_DIR / "data" / "action_items"

PIPELINE = "phase4-v2"
MODEL = dr.DRAFT_MODEL  # Haiku by default (REASONING_MODEL env var overrides)
MAX_ITEMS = 3            # per LLM call (= per batch of signals)
MAX_P3_PER_SIGNAL = 4    # phase 3 lines shown per signal in the prompt
MIN_SECTIONS = 3         # thin-page rule: H2s with a paragraph under them
ACTION_BUCKETS = {"article"}  # on-page/technical only; discussion + backlink on hold
SITE_WIDE = "site-wide"
TOP_N = 5                # keyword top picks
TECH_FIRST, TECH_LAST = 50, 84  # R050-R084 = site structure + technical AEO -> always P3


TECHNICAL_REASONS = {f"R{i:03d}" for i in range(TECH_FIRST, TECH_LAST + 1)}


def is_technical(rid: str) -> bool:
    return rid in TECHNICAL_REASONS
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def where_for(keyword: str) -> str:
    return f"page targeting: {keyword}"


def _section_reasons() -> set[str]:
    """Reasons whose check reads the page's sections (headings / first paragraphs)."""
    out = set()
    for name, fn in inspect.getmembers(checks_v1, inspect.isfunction):
        if re.fullmatch(r"r\d{3}", name):
            src = inspect.getsource(fn)
            if "headings" in src or "h2_h3" in src or "first_para" in src:
                out.add(name.upper())
    return out


SECTION_REASONS = _section_reasons()

CSV_COLUMNS = ["Keyword", "Status", "Priority", "Task", "Where", "Why", "Based on",
               "Pages backing it", "Scope", "Competitors", "Source URLs", "Competitor page checks",
               "Verdict", "Notes"]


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


def dedupe_rows(all_rows, keyword: str | None = None) -> list[dict]:
    """Phase 2 rows, de-duplicated (same keyword + name + URL is one row)."""
    seen, rows = set(), []
    for r in all_rows:
        if keyword and r["keyword"] != keyword:
            continue
        k = (r["keyword"], r["competitor"].strip().lower(), r.get("source_url"))
        if k in seen:
            continue
        seen.add(k)
        rows.append(r)
    return rows


def phase2_rows(date: str | None, keyword: str | None = None) -> list[dict]:
    """Phase 2 rows from the check files, de-duplicated."""
    return dedupe_rows(dr.iter_all_rows(date), keyword)


def load_phase3(row: dict) -> dict | None:
    p = dr.reasoning_cache_path(row)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def h2_sections(structure: dict) -> int:
    return sum(1 for h in structure.get("headings") or [] if h.get("level") == 2 and h.get("first_para_words"))


def cached_page(url: str, keyword: str, labels: dict) -> dict | None:
    """Competitor page checks, re-run (code only) from the structure phase 3
    already fetched. Never fetches. Returns {checks, sections, thin}."""
    p = STRUCT_DIR / f"{_key(url)}.json"
    if not p.exists():
        return None
    s = json.loads(p.read_text(encoding="utf-8"))
    n = h2_sections(s)
    return {"checks": checks_v1.run_all(s, labels, {"query": keyword}), "sections": n, "thin": n < MIN_SECTIONS}


# ------------------------------------------------------------------ gates + signals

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


def candidate_reasons(rec: dict, chunks: dict) -> list[str]:
    """Reason ids phase 3 used for this row: cited + used + sent to the LLM."""
    res = rec.get("result") or {}
    cids = [res.get("cited_chunk_id")] + list(res.get("used_chunk_ids") or [])
    ids = [chunks[c]["reason_id"] for c in cids if c in chunks and chunks[c].get("reason_id")]
    ids += [r["id"] for r in rec.get("all_passed_reasons") or [] if r.get("sent_to_llm")]
    return list(dict.fromkeys(ids))  # unique, order kept


def counts_as_pass(rid: str, page: dict) -> bool:
    """Page passes the reason, and the pass is not a thin-page (vacuous) pass."""
    if (page["checks"].get(rid) or {}).get("status") != "pass":
        return False
    return not (page["thin"] and rid in SECTION_REASONS)


def signal_status(rid: str, page: dict, meta: dict) -> str:
    """'SIGNAL' or the plain-words reason it isn't one."""
    t = page["checks"].get(rid)
    if not t or t.get("status") != "pass":
        return "competitor page does not pass it on re-check"
    if not run_checks.is_usable_cause(t, meta):
        return "not usable as a cause"
    if not counts_as_pass(rid, page):
        return f"thin page ({page['sections']} H2 section(s), need {MIN_SECTIONS}) - pass is vacuous"
    return "SIGNAL"


def count_support(rid: str, pages: dict) -> int:
    """Distinct cited competitor pages (this keyword) that really pass this reason."""
    return sum(1 for pg in pages.values() if counts_as_pass(rid, pg))


def priority_from_count(n: int, rid: str | None = None) -> str:
    if rid and is_technical(rid):
        return "P3"
    return "P1" if n >= 3 else "P2" if n == 2 else "P3"


def scope_label(support: int) -> str:
    return "this page only" if support <= 1 else f"shared ({support} pages)"


def explanation_text(reason_text: str) -> str:
    """The reason's Explanation line: the only text a quote may come from.
    Falls back to the whole reason text if the line is missing."""
    m = re.search(r"\*\*Explanation:\*\*\s*(.+)", reason_text or "")
    return m.group(1).strip() if m else (reason_text or "")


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
        "",
        "SIGNALS (what the cited competitor pages do that helped them get cited). Write items only for these:",
    ]
    for g in job["signals"]:
        lines += [f"### chunk_id: {g['chunk_id']}   priority (set by code): {g['priority']}   "
                  f"cited pages passing it: {g['support']}"]
        for pg in g["pages"]:
            lines.append(f"- Page {pg['url']} ({', '.join(pg['competitors'])}): check finding {_short(pg['finding'])}"
                         + (f" ({pg['note']})" if pg.get("note") else ""))
        for p3 in g["phase3"][:MAX_P3_PER_SIGNAL]:
            lines.append(f"- Phase 3 on {p3['competitor']}: cited fact \"{p3['cited_fact']}\". Read: {p3['my_read']}")
        lines += ["REASON (for context):", g["reason_text"],
                  "QUOTE TEXT (cited_fact must be copied exactly from here):", g["quote_text"], ""]
    return "\n".join(lines)


INSTRUCTION = f"""## INSTRUCTION
Write one action item per SIGNAL (up to {MAX_ITEMS}) for CursorClip's page that targets this keyword.
Items come only from what the cited competitor pages do. CursorClip's own page was NOT checked:
never say what CursorClip's page has, lacks or does. The item must work whether that page exists or not.
Base every item on the check findings and phase 3 cited facts first, then on the phase 3 reads.
Rules:
- One item per signal at most. Never more than {MAX_ITEMS} items.
- task: one imperative sentence, 20 words or fewer, saying what CursorClip's page should have or do.
- where: exactly one of the allowed values.
- why: 2 sentences, 3 at most. Say what the cited pages do (name at least one), then why that gets
  pages cited (from the QUOTE TEXT). Plain words.
- based_on_chunk_id: the chunk_id of the signal this item comes from.
- cited_fact: copied word for word from that signal's QUOTE TEXT.
  Never from the reason title, the page or a check finding.
- On-page and technical only. No submissions, outreach, backlinks, Reddit or YouTube work.
- Never invent a number, date, price, title or fact that is not in the INPUT. Never name a rule id like R009.
- The EXAMPLES show style only. Never reuse their facts or numbers."""


def build_prompt(job: dict, examples: list[dict]) -> str:
    ex = ["## EXAMPLES (Tj's own action items - style, length and specificity only; their facts are NOT inputs)"]
    for e in examples:
        ex.append(f"- Task: {e['task']}\n  Where: {e['where']}\n  Why: {e['why']}")
    return "\n".join(ex) + "\n\n" + INSTRUCTION + "\n\n" + job["input_text"]


def build_tool(signal_chunk_ids: list[str], allowed_where: list[str]) -> dict:
    return {
        "name": "write_action_items",
        "description": f"Up to {MAX_ITEMS} on-page/technical action items, one per listed signal.",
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
                            "based_on_chunk_id": {"type": "string", "enum": signal_chunk_ids},
                            "cited_fact": {"type": "string", "description": (
                                "Copied EXACTLY, word for word, from the QUOTE TEXT of based_on_chunk_id. "
                                "Never the reason title, the page or a check finding.")},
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


def allowed_where(job: dict) -> list[str]:
    return [where_for(job["keyword"]), SITE_WIDE]


def verify_item(it: dict, job: dict) -> str:
    """'PASS' or 'FAIL (reason)' for one item."""
    by_cid = {g["chunk_id"]: g for g in job["signals"]}
    for f in ("task", "where", "why", "based_on_chunk_id", "cited_fact", "priority"):
        if not str(it.get(f) or "").strip():
            return f"FAIL ('{f}' is empty)"
    if it["where"] not in set(allowed_where(job)):
        return f"FAIL (where '{it['where']}' is not an allowed value)"
    if it["based_on_chunk_id"] not in by_cid:
        return "FAIL (chunk id is not one of the signals)"
    quote_check = dr.verify({"grounded": True, "cited_fact": it["cited_fact"],
                             "cited_chunk_id": it["based_on_chunk_id"], "my_read": it["why"],
                             "used_chunk_ids": [it["based_on_chunk_id"]]},
                            set(by_cid), {cid: g["quote_text"] for cid, g in by_cid.items()})
    if not quote_check.startswith("PASS"):
        detail = quote_check[6:-1] if quote_check.startswith("FAIL (") else quote_check
        return f"FAIL ({detail} - quote must come from the QUOTE TEXT, the Explanation line)"
    if dr.RULE_ID_RE.search(f"{it['task']} {it['why']}"):
        return "FAIL (names a rule id)"
    invented = sorted(_numbers(f"{it['task']} {it['why']}") - _numbers(job["input_text"]))
    if invented:
        return f"FAIL (number(s) {invented} not in the input)"
    expected = by_cid[it["based_on_chunk_id"]]["priority"]
    if it["priority"] != expected:
        return f"FAIL (priority {it['priority']} != code's {expected})"
    return "PASS"


def verify_items(items: list[dict], job: dict) -> tuple[list[dict], dict]:
    """Per-item check. Returns (passing items, {chunk_id or '#n': failure}).
    Only the first MAX_ITEMS items and the first item per signal are considered."""
    kept, failed = [], {}
    if not items:
        return [], {"_batch": "FAIL (no items returned although signals exist)"}
    for i, it in enumerate(items, 1):
        key = it.get("based_on_chunk_id") or f"#{i}"
        if i > MAX_ITEMS:
            failed[f"#{i}"] = f"FAIL (more than {MAX_ITEMS} items)"
            continue
        if any(k.get("based_on_chunk_id") == key for k in kept):
            failed[f"#{i}"] = "FAIL (second item for the same signal)"
            continue
        v = verify_item(it, job)
        if v == "PASS":
            kept.append(it)
        else:
            failed[key] = v
    return kept, failed


def attach_priority(items: list[dict], job: dict) -> list[dict]:
    by_cid = {g["chunk_id"]: g for g in job["signals"]}
    return [{**it, "priority": (by_cid.get(it.get("based_on_chunk_id")) or {}).get("priority", "")} for it in items]


# ------------------------------------------------------------------ LLM call (+ one retry)

def _call(prompt: str, tool: dict) -> list[dict] | None:
    resp = check_citations._get_anthropic_client().messages.create(
        model=MODEL, max_tokens=1500, tools=[tool],
        tool_choice={"type": "tool", "name": tool["name"]},
        messages=[{"role": "user", "content": prompt}])
    block = next((b for b in resp.content if b.type == "tool_use"), None)
    return None if block is None else list(block.input.get("items") or [])


def _verdict(kept: list[dict], failed: dict, job: dict) -> str:
    missing = len(job["signals"]) - len(kept)
    if not failed:
        return "PASS" if not missing else f"PASS ({missing} signal(s) without an item)"
    return f"PARTIAL ({len(kept)} kept, {len(failed)} failed)" if kept else "FAIL (" + "; ".join(failed.values()) + ")"


def draft_items(job: dict, examples: list[dict], show_prompt: bool = False) -> dict:
    prompt = build_prompt(job, examples)
    if show_prompt:
        print("=" * 70 + f"\n{prompt}\n" + "=" * 70)
    tool = build_tool([g["chunk_id"] for g in job["signals"]], allowed_where(job))
    out = {"llm_calls": 1, "retried": False, "first_attempt": None}
    items = _call(prompt, tool)
    items = attach_priority(items, job) if items is not None else None
    kept, failed = verify_items(items, job) if items is not None else ([], {"_batch": "FAIL (no tool call returned)"})
    if any(not k.startswith("#") for k in failed):
        out["first_attempt"] = {"items": items, "failed": failed}
        done = {k["based_on_chunk_id"] for k in kept}
        todo = [g["chunk_id"] for g in job["signals"] if g["chunk_id"] not in done]
        feedback = (prompt + "\n\n## SOME ITEMS WERE REJECTED\n"
                    + "".join(f"- {k}: {v}\n" for k, v in failed.items())
                    + f"Your items: {json.dumps(items, ensure_ascii=False)}\n"
                    + f"Kept already: {sorted(done) or 'none'}. Write items again ONLY for: {todo}. "
                    + "Fix exactly what was rejected. Follow every rule in the INSTRUCTION.")
        retry = _call(feedback, tool)
        retry = attach_priority(retry, job) if retry is not None else None
        retry = [r for r in retry or [] if r.get("based_on_chunk_id") not in done]
        kept2, failed2 = verify_items(retry, job) if retry else ([], {})
        kept += kept2
        # a failure stands only if the signal is still missing after the retry
        have = {k["based_on_chunk_id"] for k in kept}
        failed = {k: v for k, v in {**failed, **failed2}.items() if k not in have and not k.startswith("#")}
        if not kept and not failed:
            failed = {"_batch": "FAIL (no usable items after retry)"}
        out.update(llm_calls=2, retried=True)
    out["items"] = kept
    out["failed"] = {k: v for k, v in failed.items() if not k.startswith("#")}
    out["verdict"] = _verdict(kept, out["failed"], job)
    return out


# ------------------------------------------------------------------ build jobs

def action_page_urls(kw_rows: list[dict]) -> list[str]:
    """Distinct cited competitor page URLs of one keyword that count for support:
    on-page bucket only, never google.com."""
    urls = []
    for r in kw_rows:
        url = r.get("source_url")
        if (url and url not in urls and dr.resolve_bucket(r.get("source_type")) in ACTION_BUCKETS
                and not (urlparse(url).hostname or "").endswith("google.com")):
            urls.append(url)
    return urls


def keyword_jobs(kw: str, kw_rows: list[dict], pages: dict, load_rec, chunks: dict,
                 reason_chunks: dict, phase1: dict, phase2: dict) -> tuple[list[dict], list[dict]]:
    """One keyword: gates, signals, merge, priority, batches. The same for files
    (build_jobs) and the database (worker.py). pages = {url: cached_page(...)} for the
    keyword's action_page_urls that have saved checks; load_rec(row) = its phase 3 record or None.
    Returns (jobs, no_action_rows); jobs carry input_text."""
    jobs, no_action = [], []
    signals: dict[str, dict] = {}
    for r in kw_rows:
        rec = load_rec(r)
        why_not = gate(r, rec)
        if why_not:
            no_action.append({**r, "notes": why_not})
            continue
        pg = pages.get(r["source_url"])
        if pg is None:
            no_action.append({**r, "notes": "competitor page structure not saved (re-run draft_reasoning.py)"})
            continue
        res = rec.get("result") or {}
        p3 = {"competitor": r["competitor"], "cited_fact": res.get("cited_fact", ""),
              "cited_chunk_id": res.get("cited_chunk_id", ""), "my_read": res.get("my_read", "")}
        log, hit = {}, False
        for rid in candidate_reasons(rec, chunks):
            meta = reason_chunks.get(rid, {})
            st = signal_status(rid, pg, meta)
            log[rid] = st
            if st != "SIGNAL":
                continue
            hit = True
            g = signals.setdefault(rid, {
                "id": rid, "chunk_id": meta.get("chunk_id"), "heading": meta.get("heading", rid),
                "reason_text": meta.get("text", ""), "quote_text": explanation_text(meta.get("text", "")),
                "confidence": meta.get("confidence", "?"), "pages": [], "phase3": [], "rows": []})
            page_entry = next((x for x in g["pages"] if x["url"] == r["source_url"]), None)
            if page_entry is None:
                t = pg["checks"][rid]
                g["pages"].append({"url": r["source_url"], "competitors": [r["competitor"]],
                                   "finding": t.get("value"), "note": t.get("note")})
            elif r["competitor"] not in page_entry["competitors"]:
                page_entry["competitors"].append(r["competitor"])
            if not any(x["competitor"] == p3["competitor"] for x in g["phase3"]):
                g["phase3"].append(p3)
            g["rows"].append(r["competitor"])
        if not hit:
            no_action.append({**r, "notes": "no usable reason: " + "; ".join(f"{k}: {v}" for k, v in log.items())})

    for g in signals.values():
        g["support"] = count_support(g["id"], pages)
        g["priority"] = priority_from_count(g["support"], g["id"])
    ordered = sorted(signals.values(), key=lambda g: (-g["support"], g["id"]))
    for i in range(0, len(ordered), MAX_ITEMS):
        jobs.append({"keyword": kw, "batch": i // MAX_ITEMS + 1, "signals": ordered[i:i + MAX_ITEMS],
                     "phase1": phase1, "phase2": phase2})
    for j in jobs:
        j["input_text"] = build_input(j)
    return jobs, no_action


def build_jobs(date: str | None, keyword: str | None, labels: dict, chunks: dict) -> tuple[list[dict], list[dict]]:
    """Returns (jobs, no_action_rows). A job = one keyword's batch of up to
    MAX_ITEMS merged signals (one signal per keyword + reason). Reads the pipeline files."""
    reason_chunks = dr.reason_chunks_by_reason_id(chunks)
    facts = phase2_file_facts(date)
    no_action, jobs = [], []
    by_kw: dict[str, list[dict]] = {}
    for r in phase2_rows(date, keyword):
        by_kw.setdefault(r["keyword"], []).append(r)

    for kw, kw_rows in by_kw.items():
        # distinct cited competitor pages for this keyword (support counting)
        pages = {}
        for url in action_page_urls(kw_rows):
            pg = cached_page(url, kw, labels)
            if pg is not None:
                pages[url] = pg
        j, na = keyword_jobs(kw, kw_rows, pages, load_phase3, chunks, reason_chunks,
                             phase1_context(kw), facts.get(kw, {}))
        jobs += j
        no_action += na
    return jobs, no_action


# ------------------------------------------------------------------ output

def _signal_cols(g: dict) -> dict:
    comps = list(dict.fromkeys(c for pg in g["pages"] for c in pg["competitors"]))
    return {"Pages backing it": g["support"], "Scope": scope_label(g["support"]), "Competitors": ", ".join(comps),
            "Source URLs": "\n".join(pg["url"] for pg in g["pages"]),
            "Competitor page checks": "\n".join(f"{pg['url']}: {_short(pg['finding'], 120)}" for pg in g["pages"])}


def item_rows(job: dict) -> list[dict]:
    by_cid = {g["chunk_id"]: g for g in job["signals"]}
    out = []
    for it in job.get("items") or []:
        g = by_cid[it["based_on_chunk_id"]]
        out.append({"Keyword": job["keyword"], "Status": "action", "Priority": it["priority"],
                    "Task": it["task"], "Where": it["where"], "Why": it["why"],
                    "Based on": f"{g['heading']}: \"{it['cited_fact']}\"", **_signal_cols(g),
                    "Verdict": job["verdict"], "Notes": ""})
    drafted = {it["based_on_chunk_id"] for it in job.get("items") or []}
    for g in job["signals"]:
        if g["chunk_id"] in drafted:
            continue
        f = job.get("failed") or {}
        why = f.get(g["chunk_id"]) or f.get("_batch")
        note = (f"failed the verifier twice - dropped, not shipped: {why}" if why
                else "model wrote no item for this signal")
        out.append({c: "" for c in CSV_COLUMNS} | {"Keyword": job["keyword"], "Status": "no action",
                                                   "Priority": g["priority"], "Based on": g["heading"],
                                                   **_signal_cols(g), "Verdict": job.get("verdict", ""),
                                                   "Notes": note})
    return out


def no_action_row(r: dict) -> dict:
    return {c: "" for c in CSV_COLUMNS} | {"Keyword": r["keyword"], "Status": "no action",
                                           "Competitors": r["competitor"], "Source URLs": r.get("source_url") or "",
                                           "Notes": r["notes"]}


TOP5_COLUMNS = ["Keyword", "Rank", "Priority", "Type", "Task", "Where", "Why", "Based on",
                "Pages backing it", "Scope", "Competitors", "Source URLs"]
_PRI = {"P1": 0, "P2": 1, "P3": 2}


def keyword_top5(jobs: list[dict], n: int = TOP_N) -> list[dict]:
    """Per keyword: the top n items already written (no LLM). Content before
    technical; then priority; then cited pages backing it; then reason id."""
    by_kw: dict[str, list[tuple]] = {}
    for j in jobs:
        by_cid = {g["chunk_id"]: g for g in j["signals"]}
        for it in j.get("items") or []:
            g = by_cid[it["based_on_chunk_id"]]
            key = (is_technical(g["id"]), _PRI.get(it["priority"], 3), -g["support"], g["id"])
            by_kw.setdefault(j["keyword"], []).append((key, it, g))
    out = []
    for kw in sorted(by_kw):
        for rank, (_, it, g) in enumerate(sorted(by_kw[kw], key=lambda x: x[0])[:n], 1):
            c = _signal_cols(g)
            out.append({"Keyword": kw, "Rank": rank, "Priority": it["priority"],
                        "Type": "technical" if is_technical(g["id"]) else "content",
                        "Task": it["task"], "Where": it["where"], "Why": it["why"],
                        "Based on": f"{g['heading']}: \"{it['cited_fact']}\"",
                        "Pages backing it": c["Pages backing it"], "Scope": c["Scope"],
                        "Competitors": c["Competitors"], "Source URLs": c["Source URLs"]})
    return out


def save(date_label: str, jobs: list[dict], no_action: list[dict]) -> Path:
    d = OUT_DIR / date_label
    d.mkdir(parents=True, exist_ok=True)
    (d / "action_items.json").write_text(json.dumps(
        {"pipeline": PIPELINE, "model": MODEL, "jobs": jobs, "no_action": no_action},
        indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    order = {"P1": 0, "P2": 1, "P3": 2, "": 3}
    rows = [x for j in jobs for x in item_rows(j)]
    rows.sort(key=lambda x: (x["Keyword"], x["Status"] != "action", order.get(x["Priority"], 3)))
    rows += sorted((no_action_row(r) for r in no_action), key=lambda x: x["Keyword"])
    with (d / "action_items.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    top = keyword_top5(jobs)
    (d / "keyword_top5.json").write_text(json.dumps(top, indent=2, ensure_ascii=False), encoding="utf-8")
    with (d / "keyword_top5.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=TOP5_COLUMNS)
        w.writeheader()
        w.writerows(top)
    return d


# ------------------------------------------------------------------ CLI

def main() -> None:
    ap = argparse.ArgumentParser(description="Phase 4: action items from phase 2 + 3 (no own-page input)")
    ap.add_argument("--date", help="phase 2 run date, e.g. 2026-12-18 (default: newest per prompt)")
    ap.add_argument("--keyword", help="limit to one keyword")
    ap.add_argument("--dry-run", action="store_true", help="show signals and priorities; no LLM calls, nothing saved")
    ap.add_argument("--show-prompt", action="store_true")
    args = ap.parse_args()

    labels = run_checks.load_labels()
    chunks = dr.load_chunks()
    jobs, no_action = build_jobs(args.date, args.keyword, labels, chunks)
    n_sig = sum(len(j["signals"]) for j in jobs)
    print(f"{n_sig} signal(s) across {len({j['keyword'] for j in jobs})} keyword(s) -> {len(jobs)} LLM call(s) "
          f"(+1 retry each at most); {len(no_action)} row(s) with no action.\n")
    for j in jobs:
        print(f"  [{j['keyword']}] batch {j['batch']}")
        for g in j["signals"]:
            comps = ", ".join(dict.fromkeys(c for pg in g["pages"] for c in pg["competitors"]))
            print(f"      {g['priority']}  {g['id']} {g['heading'][:55]}  ({g['support']} page(s); {comps})")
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
              f"[{j['keyword']}] batch {j['batch']}")
    d = save(args.date or "latest", jobs, no_action)
    print(f"\n{calls} LLM call(s). Saved {d.relative_to(BASE_DIR)}/action_items.csv + .json "
          f"and keyword_top5.csv + .json")


if __name__ == "__main__":
    main()
