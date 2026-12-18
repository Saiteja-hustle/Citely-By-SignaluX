"""
Phase 3, stage 3.4: draft the reasoning for why a citation happened.

This is the first stage in the chain that actually calls an LLM (Claude)
to write something, rather than just doing arithmetic. Everything before
this (3.1-3.3) only prepared material; this stage uses it.

What goes into one call, for one real citation row:
  1. The row's own facts: competitor, source URL, source type, keyword
     - pulled from your real Phase 2 check files (data/checks/prompt*.json),
       not made up.
  2. The real fetched page content for that URL (fetch_page.py, cached).
  3. The reasons (from source-of-truth/v3.md's 84-reason catalogue) that
     ACTUALLY PASS their "Check on page" test on this specific URL - step
     5's work (checks_v1.py / run_checks.py) - ranked by cause-usability
     and confidence, top few only. See the v6 change below.
  4. Rubric-v1's WHY bar (rubric-v1::why-bar) - always included regardless
     of which reasons fired, since it governs HOW every answer should be
     written, not just this one's topic.
  5. The classified bucket - article/discussion/backlink (now resolved
     from source_type directly; see resolve_bucket() below).

v2 change (2026-12-11): the first version asked Claude for one free-text
"reasoning" paragraph and only verified that it referenced a real
chunk_id. That's too weak - a model can reference a real chunk and still
make a claim that chunk doesn't actually say, and the verifier would
never catch it, because "cited a real chunk_id" and "the claim is true
of that chunk" are different things.

So the output is now split into two fields, and the verifier checks a
different, stronger thing:
  - cited_fact: a literal quote, copied verbatim from one specific
    chunk. Checked in code: this string must actually appear (after
    whitespace/punctuation normalization) inside that chunk's real text.
    If it doesn't, the call FAILS - this is what catches a claim that
    sounds sourced but isn't.
  - my_read: the interpretation built on top of the quote. Allowed to
    go beyond the quote, but not checked against it, since judging an
    interpretation isn't something code can verify - that's still
    yours to read and judge, which is the point of the "I don't know"
    fallback below and the exit-gate rule (3.7) that you score this,
    not the agent.

One more thing this version adds, as a NOTE rather than a FAIL: if the
reasoning names a specific platform (reddit, youtube, a forum, etc.)
that this row's own source_type/source_url don't mention, that's
flagged for you to look at - it can be a genuine mismatch, or it can be
an earlier/different AI Overview snapshot of the same competitor+keyword.
Code can't tell which; you can.

v3/v4/v5 changes (2026-12-11, 2026-12-15): rubric retrieval history and
the page-content-in-query fix - see git history. Superseded by v6 below,
which drops embedding retrieval for chunk SELECTION entirely (the page-
fetch-before-building-the-prompt behavior stays, just feeds the LLM's
reading, not a similarity ranking anymore).

v6 change (2026-12-18, step 6): this is the step 6 the 9-step plan in
gaps.md pointed at - "run every reason's Check on page against each
fetched page (step 5), then have the LLM write 2-3 plain lines from the
checks that fired." Embedding similarity search (rank_all_chunks /
retrieve_top_chunks / corpus_index.json / SentenceTransformer) is REMOVED
from this file entirely. Chunk selection is now deterministic: load this
URL's step-5 check results (data/checks/<url-hash>.json, produced by
run_checks.py / checks_v1.py - generated live if missing), keep only the
reasons whose check actually PASSED on this page, rank them the same way
run_checks.py's contrast() already ranks cause-candidates (usable as a
cause - Direction starts "helps" - first, then by Confidence), and send
only the top MAX_REASONS_IN_PROMPT to the LLM. Every reason that passed
(not just the top few) is still logged in the saved record, matching the
rubric's "all are logged in a checks table, only the top 2-3 go into the
written reason" rule. cited_fact/cited_chunk_id/verify() are UNCHANGED -
step 7 - a reason's full text still comes from data/corpus_chunks.json
(no embeddings needed for that lookup either, just a dict by chunk_id),
and the verifier still checks cited_fact is a real substring of that
text. Needs: data/checks/<url-hash>.json (step 5's output, built via
run_checks.load_structure() + checks_v1.run_all() if not already cached)
and data/corpus_chunks.json (chunk_corpus.py's output, no embed step
required).

NOTE (flagged, not fixed - out of scope for step 6): bucket classification
previously went through classify_citation.classify(), which votes on a
chunk's bucket (article/discussion/backlink) by reading a leading "1."/
"2."/"3." off its heading. source-of-truth/v3.md's headings are "R001.",
"R002." etc - no leading bucket digit - so that vote has silently
returned "unknown" for every non-Reddit/YouTube row since the Dec 17 SOT
replacement (confirms what the Dec 15/17 review sheet already shows: every
row's Bucket column is "unknown" except the direct-source-type ones).
resolve_bucket() below keeps the same direct-source-type shortcut
(discussion_thread/youtube_video -> "discussion") and defaults everything
else to "article", since the 84-reason catalogue is on-page/technical
only (no backlink-pillar reasons exist in it - see gaps.md). Flag this to
Tj before trusting old saved "unknown" bucket values.

Needs: data/corpus_chunks.json (chunk_corpus.py), data/checks/ (step 5),
ANTHROPIC_API_KEY in .env (same as check_citations.py), and ideally a
real data/checks/prompt*.json file to pull a real citation row from
(falls back to a stand-in row, flagged clearly, if none is found).

Every run (single-row or --all) now also SAVES its result to
data/reasoning/<keyword-slug>/<competitor-slug>__<source_type>.json -
this is stage 3.5's phase-3 input: it needs every citation's reasoning
for a keyword, not just whichever one you happened to test last.
Saving is idempotent, same rule as fetch_page.py's cache: a second run
of the same row overwrites its own file, never duplicates it.

Usage:
  python3 draft_reasoning.py --list
      Lists every (competitor, keyword, source_type) found in your real
      data/checks/prompt*.json files, so you can pick one to test.

  python3 draft_reasoning.py
      Runs the original hardcoded example (OBS Studio / best screen
      recorder for mac) - a vendor_blog self-citation that source-of-
      truth-v3 may or may not explain, depending what actually passes on
      that page.

  python3 draft_reasoning.py "<competitor>" "<keyword>"
      Runs a specific real row instead.

  python3 draft_reasoning.py --all
      Runs every real (competitor, keyword) row found in data/checks/ -
      skipping any whose data/reasoning/ file already exists, same
      skip-if-cached rule as fetch_page.py - and prints one short line
      per row instead of the full prompt dump. Add --refresh to re-run
      rows that already have a saved file too.
"""

import json
import os
import re
import sys
from pathlib import Path

import check_citations  # reuse load_env() and its .env-loading convention
import run_checks  # step 5: load_structure() / check_page() - reused live if a page's checks aren't cached yet
from classify_citation import DIRECT_BUCKET_BY_SOURCE_TYPE
from fetch_page import fetch_page_cached
from fetch_structure import _key as url_key

BASE_DIR = Path(__file__).parent
CHUNKS_FILE = BASE_DIR / "data" / "corpus_chunks.json"  # chunk text by chunk_id - no embeddings needed for step 6
CHECKS_DIR = BASE_DIR / "data" / "checks"  # shared with check_citations.py (prompt*.json) and run_checks.py (<url-hash>.json) - different filename shapes, no actual collision, see note above
PAGE_CHECKS_DIR = BASE_DIR / "data" / "checks"  # same dir, named separately here for clarity of intent (step 5's url-keyed files)
REASONING_DIR = BASE_DIR / "data" / "reasoning"
ENV_FILE = BASE_DIR / ".env"
LABELS_FILE = BASE_DIR / "source-of-truth" / "labels-v1.json"

STYLE_CHUNK_ID_SUBSTRING = "why-bar"  # rubric-v1::why-bar (Part 2 rubric, 2026-12-15)
SOURCE_OF_TRUTH_FILE = "source-of-truth/v3.md"  # citation source; rubric-v1 is injected separately (style_chunk), never cited
FETCHED_PAGE_WORD_LIMIT = 600
MAX_REASONS_IN_PROMPT = 3  # rubric: "all are logged in a checks table, and only the top 2-3 go into the written reason"
DRAFT_MODEL = os.environ.get("REASONING_MODEL", "claude-haiku-5-5")  # switched to Haiku for step 6, 2026-12-18 (was claude-sonnet-5)

# Same cause-usability + confidence ranking run_checks.py's contrast() uses, so
# step 6 agrees with step 5's own "usable as a cause" calls instead of inventing
# a second ranking rule.
CONF_RANK = {"High": 0, "Medium-High": 1, "Medium": 2, "Low-Medium": 3, "Low": 4}

# Platform names worth flagging if they show up in the reasoning but not
# in the row's own source_type/source_url. Not an exhaustive list - just
# the ones that show up in the corpus.
PLATFORM_TERMS = [
    "reddit", "youtube", "quora", "microsoft community",
    "stack exchange", "stackexchange", "forum", "discord", "tiktok",
]

# Same running example as 3.2/3.3 - looked up for real in data/checks/prompt*.json
# below; this is only the fallback if no real check file is found.
FALLBACK_ROW = {
    "competitor": "OBS Studio",
    "source_url": None,
    "source_type": "discussion_thread",
    "keyword": "best screen recorder for mac",
}

REASONING_TOOL = {
    "name": "draft_reasoning",
    "description": (
        "Write the reasoning for why this citation happened, grounded only in "
        "the reasons given below that actually passed their check on this page. "
        "Never invent a reason that isn't traceable to one of them. If the "
        "reference material describes a different historical example of this "
        "same competitor+keyword than the source_type/source_url given above, "
        "say so in my_read rather than silently merging the two. Keep the whole "
        "answer tight and readable - this is read by a person checking it "
        "makes sense, not a report. 2-3 short lines, never more."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "grounded": {
                "type": "boolean",
                "description": (
                    "true only if at least one of the passed checks below actually "
                    "explains this citation. false if nothing given to you genuinely "
                    "accounts for it - in that case cited_fact/cited_chunk_id must be "
                    "empty strings and my_read must be exactly \"I don't know\"."
                ),
            },
            "cited_fact": {
                "type": "string",
                "description": (
                    "A short quote (a sentence or two), copied EXACTLY as written "
                    "from ONE of the reason chunks below - not paraphrased, not "
                    "reworded. This is the one piece of evidence your reasoning "
                    "rests on. Empty string if grounded is false."
                ),
            },
            "cited_chunk_id": {
                "type": "string",
                "description": (
                    "The chunk_id that cited_fact was copied from. Empty string "
                    "if grounded is false."
                ),
            },
            "my_read": {
                "type": "string",
                "description": (
                    "Your interpretation, in 2-3 short lines, plain language, no "
                    "filler, never naming a rule/reason id (R-ids are structured "
                    "data, never prose). Lead with the actual insight, tying "
                    "together what the page itself passed and what that means for "
                    "this specific citation. If grounded is false, this must be "
                    "exactly: I don't know"
                ),
            },
            "used_chunk_ids": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Every chunk_id your cited_fact and my_read together actually "
                    "draw from (usually includes cited_chunk_id plus any others "
                    "my_read leans on). Must be non-empty if grounded is true. "
                    "Empty if grounded is false."
                ),
            },
        },
        "required": ["grounded", "cited_fact", "cited_chunk_id", "my_read", "used_chunk_ids"],
    },
}


def find_citation_row(keyword: str, competitor_name: str):
    """Look up a real citation row from your own Phase 2 check files.
    Returns None if no matching file/competitor is found (data/checks/
    is gitignored, so it only exists on your Mac, not in a fresh clone)."""
    if not CHECKS_DIR.exists():
        return None
    for path in sorted(CHECKS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if data.get("keyword") != keyword:
            continue
        candidates = (data.get("competitors") or []) + (data.get("known_competitors_named") or [])
        for c in candidates:
            if (c.get("name") or "").strip().lower() == competitor_name.strip().lower():
                return {
                    "competitor": c["name"],
                    "source_url": c.get("source_url"),
                    "source_type": c.get("source_type"),
                    "keyword": keyword,
                    "recurring": c.get("recurring"),
                    "_found_in_file": path.name,
                }
    return None


def iter_all_rows():
    """Yield one row dict (same shape find_citation_row returns) for
    every (competitor, keyword) this script can pick up from
    data/checks/*.json. Shared by --list (prints them) and --all (runs
    them) so there's one place that knows how to read a check file.
    run_checks.py's url-hash-named files in the same dir have no
    "keyword" key and are silently skipped here (see module docstring)."""
    if not CHECKS_DIR.exists():
        return
    for path in sorted(CHECKS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        keyword = data.get("keyword")
        candidates = (data.get("competitors") or []) + (data.get("known_competitors_named") or [])
        for c in candidates:
            name = c.get("name")
            if not name:
                continue
            yield {
                "competitor": name,
                "source_url": c.get("source_url"),
                "source_type": c.get("source_type"),
                "keyword": keyword,
                "recurring": c.get("recurring"),
                "_found_in_file": path.name,
            }


def list_all_rows():
    """Print every (competitor, keyword, source_type) this script could
    pick up from data/checks/*.json, so you can choose a row to test
    instead of always re-testing the hardcoded default. Run:
      python3 draft_reasoning.py --list"""
    if not CHECKS_DIR.exists():
        print(f"No {CHECKS_DIR} folder found - nothing to list (it's gitignored, only exists on your Mac).")
        return
    for row in iter_all_rows():
        print(
            f"  {row['_found_in_file']:30s}  keyword={row['keyword']!r:45s}  "
            f"competitor={row['competitor']!r:25s}  source_type={row['source_type']!r}"
        )


def _slug(text: str) -> str:
    """Filesystem-safe slug for a cache filename - lowercase, spaces and
    anything non alnum/dash/underscore collapsed to a single '-'."""
    text = (text or "unknown").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-") or "unknown"


def reasoning_cache_path(row: dict) -> Path:
    keyword_dir = REASONING_DIR / _slug(row["keyword"])
    filename = f"{_slug(row['competitor'])}__{_slug(row.get('source_type'))}.json"
    return keyword_dir / filename


def save_reasoning(row: dict, bucket: str, page: dict | None, result: dict, verdict: str, all_fired: list) -> Path:
    """Persist one row's full phase-3 output - this is what stage 3.5
    (action items) reads later, across every citation for a keyword, not
    just whichever single row you happened to test. Idempotent: re-running
    the same row overwrites its own file, same rule as fetch_page.py's
    cache.

    all_fired (new, step 6): every reason that passed on this page, not
    just the top MAX_REASONS_IN_PROMPT shown to the LLM - the rubric's
    "all are logged in a checks table" requirement, kept here instead of
    a separate table since there isn't one yet."""
    path = reasoning_cache_path(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "competitor": row["competitor"],
        "keyword": row["keyword"],
        "source_type": row.get("source_type"),
        "source_url": row.get("source_url"),
        "bucket": bucket,
        "page_fetch_ok": bool(page and page.get("ok")),
        "page_fetch_error": None if (page and page.get("ok")) else (page or {}).get("error"),
        "verdict": verdict,
        "result": result,
        "all_fired_reasons": [
            {"id": r["id"], "reason": r["reason"], "confidence": r["confidence"], "usable_as_cause": r["usable_as_cause"]}
            for r in all_fired
        ],
    }
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def resolve_bucket(source_type: str | None) -> str:
    """article / discussion / backlink, resolved from source_type alone
    (no embedding vote - see the NOTE in the module docstring about why
    classify_citation.classify()'s heading-number vote is dead against
    source-of-truth/v3.md). Reddit/YouTube are bucket 2's own definition;
    everything else defaults to "article" since the 84-reason catalogue
    (v3) is on-page/technical only - it has no backlink-pillar reasons
    (see gaps.md: "Off-page causes ... are not in it")."""
    return DIRECT_BUCKET_BY_SOURCE_TYPE.get(source_type, "article")


def load_reason_chunks() -> dict:
    """chunk_id -> chunk dict, straight from chunk_corpus.py's output -
    no corpus_index.json / embeddings needed for step 6, since chunks are
    now selected by which check passed, not by similarity."""
    if not CHUNKS_FILE.exists():
        raise SystemExit(f"Missing {CHUNKS_FILE}. Run chunk_corpus.py first.")
    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))
    return {c["chunk_id"]: c for c in chunks}


def find_style_chunk(chunks_by_id: dict):
    for chunk_id, c in chunks_by_id.items():
        if STYLE_CHUNK_ID_SUBSTRING in chunk_id:
            return c
    return None


def reason_chunks_by_reason_id(chunks_by_id: dict) -> dict:
    """reason_id ("R001") -> chunk dict. chunks_by_id (load_reason_chunks()'s
    return value) is keyed by chunk_id ("source-of-truth-v3::r001") - that's
    what verify()/cited_chunk_id need, but run_checks.py's check results and
    labels-v1.json are keyed by reason_id, so this is the lookup
    select_fired_reasons()/build_prompt() actually need. Caught by the offline
    smoke test before this ever hit a real run (2026-12-18)."""
    return {c["reason_id"]: c for c in chunks_by_id.values() if c.get("kind") == "reason"}


def get_page_checks(url: str, query: str | None) -> dict:
    """This URL's step-5 check results (run_checks.py's output):
    {reason_id: {"status", "value", "note", ...}, ...}. Reused from cache
    (data/checks/<url-hash>.json) if run_checks.py or fetch_structure.py
    already ran for this page; generated live otherwise, same
    cache-or-fetch pattern as fetch_page_cached()."""
    key = url_key(url)
    cached = PAGE_CHECKS_DIR / f"{key}.json"
    if cached.exists():
        data = json.loads(cached.read_text(encoding="utf-8"))
        return data.get("results", {})
    structure = run_checks.load_structure(url)
    labels = run_checks.load_labels()
    results = run_checks.check_page(structure, labels, query)
    run_checks.save(url, query, results)
    return results


def select_fired_reasons(check_results: dict, reason_meta: dict) -> list:
    """Every reason whose check PASSED on this page, ranked the same way
    run_checks.py's contrast() ranks cause-candidates: usable-as-a-cause
    (Direction starts "helps") first, then by Confidence. Returns the
    full ranked list - callers slice [:MAX_REASONS_IN_PROMPT] for what
    goes in the prompt and keep the rest for the saved audit log."""
    rows = []
    for reason_id, r in check_results.items():
        if r.get("status") != "pass":
            continue
        m = reason_meta.get(reason_id, {})
        usable = (m.get("direction") or "").lower().startswith("helps")
        rows.append({
            "id": reason_id,
            "reason": r.get("reason", reason_id),
            "value": r.get("value"),
            "note": r.get("note"),
            "usable_as_cause": usable,
            "confidence": m.get("confidence", "?"),
            "direction": m.get("direction", "?"),
        })
    rows.sort(key=lambda r: (not r["usable_as_cause"], CONF_RANK.get(r["confidence"], 5), r["id"]))
    return rows


def build_prompt(row: dict, bucket: str, page: dict | None, fired: list, reason_chunks: dict, style_chunk: dict | None) -> str:
    lines = []
    lines.append("## Citation to explain")
    lines.append(f"- Competitor: {row['competitor']}")
    lines.append(f"- Keyword: {row['keyword']}")
    lines.append(f"- Source type: {row.get('source_type') or 'unknown'}")
    lines.append(f"- Source URL: {row.get('source_url') or '(none)'}")
    lines.append(f"- Classified pattern (resolved from source type, stage 3.3): {bucket}")
    lines.append("")

    lines.append("## The actual cited page")
    if page is None:
        lines.append("(No source URL was available, so the page was never fetched.)")
    elif not page.get("ok"):
        lines.append(f"(Fetch failed: {page.get('error')}. No real page text is available.)")
    else:
        text = page.get("text") or ""
        words = text.split()
        excerpt = " ".join(words[:FETCHED_PAGE_WORD_LIMIT])
        lines.append(f"Title: {page.get('title')}")
        lines.append(f"Text (first {min(len(words), FETCHED_PAGE_WORD_LIMIT)} of {len(words)} words):")
        lines.append(excerpt)
    lines.append("")

    lines.append(
        f"## Reasons whose check on page PASSED here (ranked: usable-as-cause "
        f"first, then confidence - top {MAX_REASONS_IN_PROMPT} of {len(fired)} shown)"
    )
    if not fired:
        lines.append("(No reason's check passed on this page - nothing to ground a reason in.)")
    for r in fired[:MAX_REASONS_IN_PROMPT]:
        chunk = reason_chunks.get(r["id"])
        lines.append(f"### chunk_id: {chunk['chunk_id'] if chunk else r['id']}  (confidence {r['confidence']}, direction: {r['direction']})")
        lines.append(f"What the check found on this page: {r['value']}" + (f" ({r['note']})" if r.get("note") else ""))
        if chunk:
            lines.append(chunk["text"])
        lines.append("")

    if style_chunk and style_chunk["chunk_id"] not in {r["id"] for r in fired[:MAX_REASONS_IN_PROMPT]}:
        lines.append(f"### chunk_id: {style_chunk['chunk_id']}  (always included - governs HOW to write, not what)")
        lines.append(style_chunk["text"])
        lines.append("")

    return "\n".join(lines)


def normalize(text: str) -> str:
    """Forgiving normalization for substring-matching a quote against a
    chunk's real text: collapses whitespace, lowercases, and flattens a
    few punctuation variants a model commonly swaps when "copying" text
    (curly quotes, em/en dashes) so those don't cause a false FAIL."""
    text = text.replace("“", '"').replace("”", '"')
    text = text.replace("‘", "'").replace("’", "'")
    text = text.replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def flag_platform_mismatch(row: dict, text: str) -> list:
    """Soft check, NOT a fail: does the reasoning name a source platform
    the row's own source_type/source_url don't mention? Returned as a
    list of the mismatched terms found, for main() to print as a NOTE.
    This is deliberately not auto-failed - it can be a real mismatch, or
    it can be the rubric describing a different/earlier AI Overview
    snapshot of the same competitor+keyword. Code can't tell which;
    that's for you to judge, same as the exit-gate rule that you score
    the output, not the agent."""
    known_context = f"{(row.get('source_url') or '')} {(row.get('source_type') or '')}".lower()
    text_lower = text.lower()
    return [term for term in PLATFORM_TERMS if term in text_lower and term not in known_context]


def verify(result: dict, allowed_ids: set, chunks_by_id: dict) -> str:
    """The verifier, enforced in code rather than just asked for in the
    prompt. UNCHANGED since v2 - step 7 of the 9-step plan is "verifier
    unchanged" and this is it. Returns a human-readable verdict string
    starting with PASS or FAIL.

    Key check (v2): cited_fact must be an actual substring of the chunk
    it claims to be quoted from - not just a reference to a real
    chunk_id. That's what catches a claim that sounds sourced but isn't:
    citing a real chunk is easy to fake, quoting it verbatim and having
    that quote actually be checkable in code is much harder to fake."""
    grounded = result.get("grounded")
    cited_fact = (result.get("cited_fact") or "").strip()
    cited_chunk_id = (result.get("cited_chunk_id") or "").strip()
    my_read = (result.get("my_read") or "").strip()
    used_ids = result.get("used_chunk_ids") or []

    if grounded is False:
        if my_read.lower().startswith("i don't know"):
            return "PASS"
        return 'FAIL (grounded=false but my_read isn\'t "I don\'t know")'

    # grounded == True from here
    if not cited_fact:
        return "FAIL (grounded=true but cited_fact is empty)"
    if cited_chunk_id not in allowed_ids:
        return f"FAIL (cited_chunk_id '{cited_chunk_id}' was never shown to it)"

    chunk_text = chunks_by_id.get(cited_chunk_id, "")
    if normalize(cited_fact) not in normalize(chunk_text):
        return "FAIL (cited_fact is not an actual quote from cited_chunk_id - likely fabricated)"

    if not used_ids:
        return "FAIL (grounded=true but used_chunk_ids is empty)"
    bad = [cid for cid in used_ids if cid not in allowed_ids]
    if bad:
        return f"FAIL (referenced chunk_id(s) never shown to it: {bad})"

    return "PASS"


def _run_one_row(row: dict, style_chunk, reason_chunks: dict, refresh_page: bool):
    """Shared by main()'s single-row path and run_all() - fetch the page,
    get/compute this URL's step-5 checks, pick the fired reasons, call
    Claude, verify, save. Returns (result, verdict, bucket, page, fired)."""
    page = None
    if row.get("source_url"):
        page = fetch_page_cached(row["source_url"], refresh=refresh_page)

    fired = []
    if row.get("source_url"):
        try:
            check_results = get_page_checks(row["source_url"], row.get("keyword"))
            fired = select_fired_reasons(check_results, reason_chunks)
        except Exception as e:  # noqa: BLE001 - step 5 needs network fetch_structure can't always do; don't crash the row
            fired = []
            print(f"  (could not get step-5 checks for this URL: {type(e).__name__}: {e})")

    bucket = resolve_bucket(row.get("source_type"))
    prompt_text = build_prompt(row, bucket, page, fired, reason_chunks, style_chunk)

    client = check_citations._get_anthropic_client()
    response = client.messages.create(
        model=DRAFT_MODEL,
        max_tokens=1024,
        tools=[REASONING_TOOL],
        tool_choice={"type": "tool", "name": "draft_reasoning"},
        messages=[{"role": "user", "content": prompt_text}],
    )
    tool_block = next(b for b in response.content if b.type == "tool_use")
    result = tool_block.input

    allowed_ids = {reason_chunks[r["id"]]["chunk_id"] for r in fired[:MAX_REASONS_IN_PROMPT] if r["id"] in reason_chunks}
    chunks_text_by_id = {reason_chunks[r["id"]]["chunk_id"]: reason_chunks[r["id"]]["text"] for r in fired[:MAX_REASONS_IN_PROMPT] if r["id"] in reason_chunks}
    if style_chunk:
        allowed_ids.add(style_chunk["chunk_id"])
        chunks_text_by_id[style_chunk["chunk_id"]] = style_chunk["text"]

    verdict = verify(result, allowed_ids, chunks_text_by_id)
    return result, verdict, bucket, page, fired, prompt_text


def main():
    if len(sys.argv) == 2 and sys.argv[1] in ("--list", "-l"):
        list_all_rows()
        return

    check_citations.load_env(ENV_FILE)

    chunks_by_id = load_reason_chunks()
    style_chunk = find_style_chunk(chunks_by_id)
    style_note = f"always-included style chunk: {style_chunk['chunk_id']}" if style_chunk else "WARNING: no style chunk found (check STYLE_CHUNK_ID_SUBSTRING)"
    reason_chunks = reason_chunks_by_reason_id(chunks_by_id)
    reason_meta = reason_chunks  # same dict - chunk_corpus.py already attached direction/confidence to each reason chunk
    print(f"Loaded {len(reason_chunks)} source-of-truth reason chunks ({style_note}). Model: {DRAFT_MODEL}\n")

    # Usage: python3 draft_reasoning.py [--refresh] ["<competitor>" "<keyword>"]
    # No competitor/keyword -> the original hardcoded example (OBS Studio /
    # best screen recorder for mac). Run --list first to see what's
    # actually in your check files and pick a different one to test.
    rest = [a for a in sys.argv[1:] if a != "--refresh"]
    refresh_page = "--refresh" in sys.argv[1:]

    if rest and rest[0] == "--all":
        run_all(reason_chunks, style_chunk, refresh_page=refresh_page)
        return

    if len(rest) >= 2:
        target_competitor, target_keyword = rest[0], rest[1]
    else:
        target_competitor, target_keyword = FALLBACK_ROW["competitor"], FALLBACK_ROW["keyword"]

    row = find_citation_row(target_keyword, target_competitor)
    if row is None:
        row = {**FALLBACK_ROW, "competitor": target_competitor, "keyword": target_keyword, "source_url": None, "source_type": None}
        print(f"NOTE: no matching real row found in data/checks/ for {target_competitor!r} / {target_keyword!r} - using a stand-in (no real URL, page fetch will be skipped).\n")
    else:
        print(f"Using real row from {row['_found_in_file']}\n")

    print(f"Row: {row}\n")

    if row.get("source_url"):
        print(f"Fetching page: {row['source_url']}{' (--refresh, ignoring cache)' if refresh_page else ''}")

    result, verdict, bucket, page, fired, prompt_text = _run_one_row(row, style_chunk, reason_chunks, refresh_page)

    if page is not None:
        if page.get("ok"):
            print(f"  fetched ok, {page['word_count']} words{' (from cache)' if page.get('_from_cache') else ''}")
        else:
            print(f"  fetch failed: {page.get('error')}")
    print()

    print(f"Reasons that passed on this page ({len(fired)} total, top {MAX_REASONS_IN_PROMPT} sent to the LLM):")
    for i, r in enumerate(fired):
        mark = "*" if i < MAX_REASONS_IN_PROMPT else " "
        print(f"  {mark} [{r['confidence']:12}] {r['id']}  {r['reason'][:70]}")
    print()

    print("=" * 70)
    print("PROMPT SENT TO CLAUDE")
    print("=" * 70)
    print(prompt_text)
    print("=" * 70)
    print()

    print("RAW MODEL OUTPUT:")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print()

    print(f"VERIFIER: {verdict}")
    print()
    print("Cited fact (verbatim quote):")
    print(f"  \"{result.get('cited_fact') or ''}\"")
    print(f"  (from {result.get('cited_chunk_id') or '(none)'})")
    print()
    print("My read:")
    print(f"  {(result.get('my_read') or '').strip()}")
    print(f"Used chunks: {result.get('used_chunk_ids') or []}")

    mismatch_terms = flag_platform_mismatch(
        row, f"{result.get('cited_fact', '')} {result.get('my_read', '')}"
    )
    if mismatch_terms:
        print()
        print(
            f"NOTE: this reasoning mentions {mismatch_terms}, which this citation's "
            f"own source_type ('{row.get('source_type')}') / source_url "
            f"('{row.get('source_url')}') don't show. Could be a different, earlier "
            f"snapshot of the same competitor+keyword - worth checking before trusting "
            f"this as-is, not auto-failed."
        )

    saved_path = save_reasoning(row, bucket, page, result, verdict, fired)
    print(f"\nSaved: {saved_path.relative_to(BASE_DIR)}")


def run_all(reason_chunks: dict, style_chunk: dict | None, refresh_page: bool = False, refresh_reasoning: bool = False) -> None:
    """Batch mode: run every real (competitor, keyword) row found in
    data/checks/prompt*.json through the same pipeline as the single-row
    path above, skipping any row whose data/reasoning/ file already
    exists (unless refresh_reasoning), same skip-if-cached idea as
    fetch_page.py. Prints one compact line per row instead of the
    single-row path's full prompt dump."""
    rows = list(iter_all_rows())
    if not rows:
        print(f"No rows found in {CHECKS_DIR} - nothing to run.")
        return

    ran, skipped, failed = 0, 0, 0

    for row in rows:
        cache_path = reasoning_cache_path(row)
        if cache_path.exists() and not refresh_reasoning:
            skipped += 1
            print(f"  skip (already saved)   {row['keyword']!r:45s} {row['competitor']!r}")
            continue

        try:
            result, verdict, bucket, page, fired, _ = _run_one_row(row, style_chunk, reason_chunks, refresh_page)
            save_reasoning(row, bucket, page, result, verdict, fired)
            ran += 1
            fetch_note = "no url" if not row.get("source_url") else ("fetched" if (page and page.get("ok")) else "fetch FAILED")
            print(f"  {verdict:60s} [{bucket:<10}] ({fetch_note:11s}) {row['keyword']!r:45s} {row['competitor']!r}  ({len(fired)} reasons fired)")
        except Exception as e:
            failed += 1
            print(f"  ERROR: {type(e).__name__}: {e}   {row['keyword']!r:45s} {row['competitor']!r}")

    print(f"\n{len(rows)} rows: {ran} run, {skipped} already saved, {failed} errored.")
    print(f"Saved under {REASONING_DIR.relative_to(BASE_DIR)}/")


if __name__ == "__main__":
    main()
