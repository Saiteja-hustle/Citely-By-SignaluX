"""
Phase 3, stage 3.4: draft the reasoning for why a citation happened.

This is the first stage in the chain that actually calls an LLM (Claude)
to write something, rather than just doing arithmetic. Everything before
this (3.1-3.3) only prepared material; this stage uses it.

What goes into one call, for one real citation row:
  1. The row's own facts: competitor, source URL, source type, keyword
     - pulled from your real Phase 2 check files (data/checks/*.json),
       not made up.
  2. The real fetched page content for that URL (fetch_page.py, cached).
  3. The top-5 retrieved rubric/source-of-truth chunks (3.2's work),
     full text, not just headings.
  4. Rubric-v1's style section (section 4) - always included regardless
     of similarity ranking, since it governs HOW every answer should be
     written, not just this one's topic.
  5. The classified bucket - article/discussion/backlink (3.3's work).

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

v3 change (2026-12-11, same day): dropped rubric-v1 from retrieval
entirely for now. It's basic/incomplete, and a real run showed it can
describe an older snapshot that conflicts with the row's own real data
(see the NOTE above) - confusing when it's the only source, mixed in
with the much more thorough source-of-truth-v1. So for now, cited_fact
can only come from source-of-truth-v1. Rubric-v1 stays in the corpus
file and comes back later once it's built out, to govern judgment -
this is a retrieval-time filter, not a deletion.

v4 change (2026-12-15): rubric-v1.md was rewritten (Part 2 - WHY/TASK
judgment bars, built from Tj's real PASS/FAIL examples) - the v3
exclusion was about the OLD rubric's quality, not a standing rule
against rubric-v1 generally. Re-enabled, but narrowly: only the WHY
bar section (rubric-v1::why-bar) comes back in, as the always-included
style_chunk (same mechanism as before - governs HOW grounded/cited_fact/
my_read should be judged, never itself eligible to be cited_chunk_id).
source-of-truth-v1 stays the only file in the ranked/citeable pool.
TASK bar isn't relevant here - that's phase 3's (draft_action_items.py)
job, not phase 2's.

Claude is forced (via a tool call, not free text) to answer with:
  - grounded: true/false - did the retrieved material actually explain
    this citation, or not?
  - cited_fact / cited_chunk_id: the literal quote and which chunk it's
    from. Empty if grounded is false.
  - my_read: the interpretation. If grounded is false, this MUST be
    "I don't know" - never a free-floating claim.
  - used_chunk_ids: every chunk the reasoning (quote + read together)
    actually draws from - may be more than just cited_chunk_id.

Needs: data/corpus_index.json (embed_corpus.py), ANTHROPIC_API_KEY in
.env (same as check_citations.py), and ideally a real data/checks/*.json
file to pull a real row from (falls back to a stand-in row, flagged
clearly, if none is found).

Every run (single-row or --all) now also SAVES its result to
data/reasoning/<keyword-slug>/<competitor-slug>__<source_type>.json -
this is stage 3.5's phase-3 input: it needs every citation's reasoning
for a keyword, not just whichever one you happened to test last.
Saving is idempotent, same rule as fetch_page.py's cache: a second run
of the same row overwrites its own file, never duplicates it.

Usage:
  python3 draft_reasoning.py --list
      Lists every (competitor, keyword, source_type) found in your real
      data/checks/*.json files, so you can pick one to test.

  python3 draft_reasoning.py
      Runs the original hardcoded example (OBS Studio / best screen
      recorder for mac) - a vendor_blog self-citation that source-of-
      truth-v1 doesn't explain, so this one always comes back ungrounded.
      Good for testing the "I don't know" path, not for judging the
      reasoning's format/readability.

  python3 draft_reasoning.py "<competitor>" "<keyword>"
      Runs a specific real row instead - e.g. one that was cited via a
      Reddit thread, YouTube video or review platform, where source-of-
      truth-v1 actually has material to ground an answer in.

  python3 draft_reasoning.py --all
      Runs every real (competitor, keyword) row found in data/checks/ -
      skipping any whose data/reasoning/ file already exists, same
      skip-if-cached rule as fetch_page.py - and prints one short line
      per row instead of the full prompt dump. This is what actually
      builds up enough phase-3 data for stage 3.5 (action items) to read
      across a whole keyword, instead of one hand-picked row at a time.
      Add --refresh to re-run rows that already have a saved file too.
"""

import json
import os
import re
import sys
from pathlib import Path

from classify_citation import bucket_for_chunk, classify, cosine_similarity
from fetch_page import fetch_page_cached
import check_citations  # reuse load_env() and its .env-loading convention

BASE_DIR = Path(__file__).parent
INDEX_FILE = BASE_DIR / "data" / "corpus_index.json"
CHECKS_DIR = BASE_DIR / "data" / "checks"
REASONING_DIR = BASE_DIR / "data" / "reasoning"
ENV_FILE = BASE_DIR / ".env"

TOP_K = 8  # was 5 - a real run showed the right chunk (1.4) missed top-5 by one slot (0.203 vs 0.213 cutoff)
STYLE_CHUNK_ID_SUBSTRING = "why-bar"  # rubric-v1::why-bar (new Part 2 rubric, 2026-12-15) - see v4 note above
SOURCE_OF_TRUTH_FILE = "source-of-truth/v3.md"  # retrieval/citation source; rubric-v1 is injected separately (style_chunk), never ranked/cited
FETCHED_PAGE_WORD_LIMIT = 600
DRAFT_MODEL = os.environ.get("REASONING_MODEL", "claude-sonnet-5")

# Platform names worth flagging if they show up in the reasoning but not
# in the row's own source_type/source_url. Not an exhaustive list - just
# the ones that show up in the corpus.
PLATFORM_TERMS = [
    "reddit", "youtube", "quora", "microsoft community",
    "stack exchange", "stackexchange", "forum", "discord", "tiktok",
]

# Same running example as 3.2/3.3 - looked up for real in data/checks/*.json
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
        "the retrieved source-of-truth material you were given below. Never "
        "invent a reason that isn't traceable to it. If the reference material "
        "describes a different historical example of this same "
        "competitor+keyword than the source_type/source_url given above, say "
        "so in my_read rather than silently merging the two. Keep the whole "
        "answer tight and readable - this is read by a person checking it "
        "makes sense, not a report."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "grounded": {
                "type": "boolean",
                "description": (
                    "true only if the retrieved material actually explains this "
                    "citation. false if nothing given to you genuinely accounts "
                    "for it - in that case cited_fact/cited_chunk_id must be "
                    "empty strings and my_read must be exactly \"I don't know\"."
                ),
            },
            "cited_fact": {
                "type": "string",
                "description": (
                    "A short quote (a sentence or two), copied EXACTLY as written "
                    "from ONE of the retrieved source-of-truth-v1 chunks below - "
                    "not paraphrased, not reworded. This is the one piece of "
                    "evidence your reasoning rests on. Empty string if grounded "
                    "is false."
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
                    "Your interpretation, in 2-4 short sentences, plain language, "
                    "no filler. Lead with the actual insight/claim, not a restated "
                    "fact. Explicitly connect three things: what the fetched page "
                    "itself actually is/shows, what cited_fact says, and your own "
                    "read tying them to this specific citation. If grounded is "
                    "false, this must be exactly: I don't know"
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
    them) so there's one place that knows how to read a check file."""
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


def save_reasoning(row: dict, bucket: str, page: dict | None, result: dict, verdict: str) -> Path:
    """Persist one row's full phase-3 output - this is what stage 3.5
    (action items) reads later, across every citation for a keyword, not
    just whichever single row you happened to test. Idempotent: re-running
    the same row overwrites its own file, same rule as fetch_page.py's
    cache."""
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
    }
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def row_to_query_sentence(row: dict) -> str:
    source_label = (row.get("source_type") or "unknown").replace("_", " ")
    return f"{row['competitor']}, cited via {source_label}, for the keyword {row['keyword']}"


def build_query_text(row: dict, page: dict | None) -> str:
    """The text actually embedded to rank source-of-truth chunks against.

    v5 fix (2026-12-15): this used to just be row_to_query_sentence() -
    metadata only (competitor name, source_type, keyword), e.g. "OBS
    Studio, cited via vendor blog, for the keyword best screen recorder
    for mac". Retrieval never saw the real cited page's content, only
    this metadata sentence. That's why Pillar 1 (Articles) - the pillar
    about content patterns like list structure, self-contained claims,
    query-intent matching - consistently ranked near the bottom even for
    a plain vendor-blog citation that pillar is clearly about: there was
    nothing content-shaped in the query for a content-shaped chunk to
    match against. Confirmed on the OBS Studio / "best screen recorder
    for mac" row: Pillar 1: Articles ranked -0.064, the lowest score of
    all 44 chunks, for a citation that is an article.

    Fix: when the page fetched successfully, fold its title + opening
    text into the query, so content-pattern chunks have something to
    match against. Falls back to the metadata-only sentence when there's
    no URL or the fetch failed - nothing else to embed in that case, and
    this is exactly when a human should expect weaker retrieval (see
    gaps.md).
    """
    base = row_to_query_sentence(row)
    if page and page.get("ok") and page.get("text"):
        title = page.get("title") or ""
        # ~100-120 words - enough for the embedding model to pick up
        # topic/structure signal without drowning the short metadata
        # sentence it's appended to.
        snippet = page["text"][:600]
        return f"{base}. Page title: {title}. Page content: {snippet}"
    return base


def rank_all_chunks(chunks: list, query_vector: list):
    """Score every chunk, not just the top-k. Separated out from
    retrieve_top_chunks so main() can print the full ranking - the only
    way to actually see whether a relevant chunk missed the top-k, versus
    just ranking imprecisely within it (two different problems)."""
    scored = [(cosine_similarity(query_vector, c["embedding"]), c) for c in chunks]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored


def retrieve_top_chunks(chunks: list, query_vector: list, k: int):
    return rank_all_chunks(chunks, query_vector)[:k]


def find_style_chunk(chunks: list):
    for c in chunks:
        if STYLE_CHUNK_ID_SUBSTRING in c["chunk_id"]:
            return c
    return None


def build_prompt(row: dict, bucket: str, page: dict | None, top_chunks: list, style_chunk: dict | None) -> str:
    lines = []
    lines.append("## Citation to explain")
    lines.append(f"- Competitor: {row['competitor']}")
    lines.append(f"- Keyword: {row['keyword']}")
    lines.append(f"- Source type: {row.get('source_type') or 'unknown'}")
    lines.append(f"- Source URL: {row.get('source_url') or '(none)'}")
    lines.append(f"- Classified pattern (rule-based, stage 3.3): {bucket}")
    lines.append(
        "- Note: the source type and URL above are this citation's own real "
        "facts. If the reference material below describes a different "
        "source path for the same competitor+keyword (a different platform "
        "than the source type/URL above), that's likely a different, "
        "earlier snapshot - say so in my_read, don't merge it in silently."
    )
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

    lines.append("## Retrieved reference material (rank them by relevance yourself - order below is similarity-ranked but imperfect)")
    for score, chunk in top_chunks:
        lines.append(f"### chunk_id: {chunk['chunk_id']}  (similarity {score:.3f})")
        lines.append(chunk["text"])
        lines.append("")

    if style_chunk and style_chunk["chunk_id"] not in [c["chunk_id"] for _, c in top_chunks]:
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
    prompt. Returns a human-readable verdict string starting with PASS
    or FAIL.

    Key check (new in v2): cited_fact must be an actual substring of the
    chunk it claims to be quoted from - not just a reference to a real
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


def main():
    if len(sys.argv) == 2 and sys.argv[1] in ("--list", "-l"):
        list_all_rows()
        return

    if not INDEX_FILE.exists():
        raise SystemExit(f"Missing {INDEX_FILE}. Run embed_corpus.py first.")

    check_citations.load_env(ENV_FILE)

    all_chunks = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    # kind == "reason": only the R001-R084 chunks are ranked/citeable. Summary, Sources and Gaps
    # (kind "meta") sit in the same file but are never in the pool (Dec 17, 2026).
    chunks = [c for c in all_chunks if c["file"] == SOURCE_OF_TRUTH_FILE and c.get("kind") == "reason"]
    style_chunk = find_style_chunk(all_chunks)
    style_note = f"always-included style chunk: {style_chunk['chunk_id']}" if style_chunk else "WARNING: no style chunk found (check STYLE_CHUNK_ID_SUBSTRING)"
    print(f"Using {len(chunks)} source-of-truth reason chunks ({style_note}).\n")

    # Usage: python3 draft_reasoning.py [--refresh] ["<competitor>" "<keyword>"]
    # No competitor/keyword -> the original hardcoded example (OBS Studio /
    # best screen recorder for mac). Run --list first to see what's
    # actually in your check files and pick a different one to test.
    # --refresh re-fetches the page instead of using data/pages/'s cache -
    # needed once, after the fetch_page.py Reddit fix, for any row whose
    # page was already cached as a failed fetch before the fix.
    rest = [a for a in sys.argv[1:] if a != "--refresh"]
    refresh_page = "--refresh" in sys.argv[1:]

    if rest and rest[0] == "--all":
        run_all(chunks, style_chunk, refresh_page=refresh_page)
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

    from sentence_transformers import SentenceTransformer

    # v5 fix (2026-12-15): fetch the page BEFORE ranking chunks, not after.
    # Retrieval needs the real page content to match content-pattern
    # chunks against - see build_query_text(). Printed in the same place
    # the old fetch block was, just moved earlier.
    page = None
    if row.get("source_url"):
        print(f"Fetching page: {row['source_url']}{' (--refresh, ignoring cache)' if refresh_page else ''}")
        page = fetch_page_cached(row["source_url"], refresh=refresh_page)
        if page.get("ok"):
            print(f"  fetched ok, {page['word_count']} words{' (from cache)' if page.get('_from_cache') else ''}")
        else:
            print(f"  fetch failed: {page.get('error')}")
    print()

    model = SentenceTransformer("all-MiniLM-L6-v2")
    query_sentence = build_query_text(row, page)
    query_vector = model.encode([query_sentence])[0].tolist()

    ranked = rank_all_chunks(chunks, query_vector)
    print(f"Full ranking, all {len(ranked)} source-of-truth reason chunks (top {TOP_K} go to the prompt, marked *):")
    for i, (score, c) in enumerate(ranked):
        mark = "*" if i < TOP_K else " "
        print(f"  {mark} {score:.3f}  {c['heading']}")
    print()

    top_chunks = ranked[:TOP_K]
    bucket, totals, _ = classify(top_chunks, source_type=row.get("source_type"))
    # style_chunk computed once above (right after all_chunks loads) - not reassigned here, see v4 note

    prompt_text = build_prompt(row, bucket, page, top_chunks, style_chunk)

    print("=" * 70)
    print("PROMPT SENT TO CLAUDE")
    print("=" * 70)
    print(prompt_text)
    print("=" * 70)
    print()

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

    print("RAW MODEL OUTPUT:")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print()

    allowed_ids = {c["chunk_id"] for _, c in top_chunks}
    chunks_by_id = {c["chunk_id"]: c["text"] for _, c in top_chunks}
    if style_chunk:
        allowed_ids.add(style_chunk["chunk_id"])
        chunks_by_id[style_chunk["chunk_id"]] = style_chunk["text"]

    verdict = verify(result, allowed_ids, chunks_by_id)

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

    saved_path = save_reasoning(row, bucket, page, result, verdict)
    print(f"\nSaved: {saved_path.relative_to(BASE_DIR)}")


def run_all(chunks: list, style_chunk: dict | None, refresh_page: bool = False, refresh_reasoning: bool = False) -> None:
    """Batch mode: run every real (competitor, keyword) row found in
    data/checks/ through the same pipeline as the single-row path above,
    skipping any row whose data/reasoning/ file already exists (unless
    refresh_reasoning), same skip-if-cached idea as fetch_page.py. Prints
    one compact line per row instead of the single-row path's full prompt
    dump - this is meant to be run across dozens of rows, not read dump
    by dump.

    Kept as its own function rather than folded into the single-row path
    in main(): that path is already real-tested against your live Mac
    setup, and reshaping it risked breaking something that already works
    for an untestable (in this sandbox) change. This duplicates a little
    plumbing instead."""
    from sentence_transformers import SentenceTransformer

    rows = list(iter_all_rows())
    if not rows:
        print(f"No rows found in {CHECKS_DIR} - nothing to run.")
        return

    model = SentenceTransformer("all-MiniLM-L6-v2")
    ran, skipped, failed = 0, 0, 0

    for row in rows:
        cache_path = reasoning_cache_path(row)
        if cache_path.exists() and not refresh_reasoning:
            skipped += 1
            print(f"  skip (already saved)   {row['keyword']!r:45s} {row['competitor']!r}")
            continue

        try:
            # v5 fix (2026-12-15): fetch before ranking, same reason as
            # main() - see build_query_text().
            page = None
            if row.get("source_url"):
                page = fetch_page_cached(row["source_url"], refresh=refresh_page)

            query_vector = model.encode([build_query_text(row, page)])[0].tolist()
            ranked = rank_all_chunks(chunks, query_vector)
            top_chunks = ranked[:TOP_K]
            bucket, _, _ = classify(top_chunks, source_type=row.get("source_type"))

            prompt_text = build_prompt(row, bucket, page, top_chunks, style_chunk)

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

            allowed_ids = {c["chunk_id"] for _, c in top_chunks}
            chunks_by_id = {c["chunk_id"]: c["text"] for _, c in top_chunks}
            if style_chunk:
                allowed_ids.add(style_chunk["chunk_id"])
                chunks_by_id[style_chunk["chunk_id"]] = style_chunk["text"]
            verdict = verify(result, allowed_ids, chunks_by_id)

            save_reasoning(row, bucket, page, result, verdict)
            ran += 1
            fetch_note = "no url" if not row.get("source_url") else ("fetched" if (page and page.get("ok")) else "fetch FAILED")
            print(f"  {verdict:60s} [{bucket:<10}] ({fetch_note:11s}) {row['keyword']!r:45s} {row['competitor']!r}")
        except Exception as e:
            failed += 1
            print(f"  ERROR: {type(e).__name__}: {e}   {row['keyword']!r:45s} {row['competitor']!r}")

    print(f"\n{len(rows)} rows: {ran} run, {skipped} already saved, {failed} errored.")
    print(f"Saved under {REASONING_DIR.relative_to(BASE_DIR)}/")


if __name__ == "__main__":
    main()
