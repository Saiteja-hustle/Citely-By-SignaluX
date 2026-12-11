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

Claude is then forced (via a tool call, not free text) to answer with:
  - grounded: true/false - did the retrieved material actually explain
    this citation, or not?
  - reasoning: one paragraph. If grounded is false, this MUST be
    "I don't know" - never a free-floating claim.
  - used_chunk_ids: which specific chunk(s) the reasoning draws from.

The verifier is enforced IN CODE after the call, not just asked for in
the prompt: if grounded is true, used_chunk_ids must be non-empty and
every id in it must be one of the chunks actually given to Claude (no
inventing a source that was never shown to it). If grounded is false,
the reasoning text must actually say "I don't know".

Needs: data/corpus_index.json (embed_corpus.py), ANTHROPIC_API_KEY in
.env (same as check_citations.py), and ideally a real data/checks/*.json
file to pull a real row from (falls back to a stand-in row, flagged
clearly, if none is found).

Usage:
  python3 draft_reasoning.py
"""

import json
import os
from pathlib import Path

from classify_citation import bucket_for_chunk, classify, cosine_similarity
from fetch_page import fetch_page_cached
import check_citations  # reuse load_env() and its .env-loading convention

BASE_DIR = Path(__file__).parent
INDEX_FILE = BASE_DIR / "data" / "corpus_index.json"
CHECKS_DIR = BASE_DIR / "data" / "checks"
ENV_FILE = BASE_DIR / ".env"

TOP_K = 5
STYLE_CHUNK_ID_SUBSTRING = "how-the-reasoning-itself-should"  # rubric-v1's section 4
FETCHED_PAGE_WORD_LIMIT = 600
DRAFT_MODEL = os.environ.get("REASONING_MODEL", "claude-sonnet-5")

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
        "the retrieved material you were given below. Never invent a reason "
        "that isn't traceable to it."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "grounded": {
                "type": "boolean",
                "description": (
                    "true only if the retrieved material actually explains this "
                    "citation. false if nothing given to you genuinely accounts "
                    "for it - in that case 'reasoning' must be exactly \"I don't know\"."
                ),
            },
            "reasoning": {
                "type": "string",
                "description": (
                    "One paragraph. Lead with the insight/claim, then the sourced "
                    "evidence backing it (per rubric-v1 section 4's style rules). "
                    "If grounded is false, this field must be exactly: I don't know"
                ),
            },
            "used_chunk_ids": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Which of the chunk_ids you were given this reasoning actually "
                    "draws from. Must be non-empty if grounded is true. Empty if "
                    "grounded is false."
                ),
            },
        },
        "required": ["grounded", "reasoning", "used_chunk_ids"],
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


def row_to_query_sentence(row: dict) -> str:
    source_label = (row.get("source_type") or "unknown").replace("_", " ")
    return f"{row['competitor']}, cited via {source_label}, for the keyword {row['keyword']}"


def retrieve_top_chunks(chunks: list, query_vector: list, k: int):
    scored = [(cosine_similarity(query_vector, c["embedding"]), c) for c in chunks]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[:k]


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


def verify(result: dict, allowed_ids: set) -> str:
    """The verifier, enforced in code rather than just asked for in the
    prompt. Returns a human-readable verdict string starting with PASS
    or FAIL."""
    grounded = result.get("grounded")
    reasoning = (result.get("reasoning") or "").strip()
    used_ids = result.get("used_chunk_ids") or []

    if grounded is False:
        if reasoning.lower().startswith("i don't know"):
            return "PASS"
        return 'FAIL (grounded=false but reasoning isn\'t "I don\'t know")'

    if not used_ids:
        return "FAIL (grounded=true but used_chunk_ids is empty)"
    bad = [cid for cid in used_ids if cid not in allowed_ids]
    if bad:
        return f"FAIL (referenced chunk_id(s) never shown to it: {bad})"
    return "PASS"


def main():
    if not INDEX_FILE.exists():
        raise SystemExit(f"Missing {INDEX_FILE}. Run embed_corpus.py first.")

    check_citations.load_env(ENV_FILE)

    chunks = json.loads(INDEX_FILE.read_text(encoding="utf-8"))

    row = find_citation_row(FALLBACK_ROW["keyword"], FALLBACK_ROW["competitor"])
    if row is None:
        row = dict(FALLBACK_ROW)
        print("NOTE: no matching real row found in data/checks/ - using the stand-in row (no real URL, page fetch will be skipped).\n")
    else:
        print(f"Using real row from {row['_found_in_file']}\n")

    print(f"Row: {row}\n")

    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer("all-MiniLM-L6-v2")
    query_sentence = row_to_query_sentence(row)
    query_vector = model.encode([query_sentence])[0].tolist()

    top_chunks = retrieve_top_chunks(chunks, query_vector, TOP_K)
    bucket, totals, _ = classify(top_chunks)
    style_chunk = find_style_chunk(chunks)

    page = None
    if row.get("source_url"):
        print(f"Fetching page: {row['source_url']}")
        page = fetch_page_cached(row["source_url"])
        if page.get("ok"):
            print(f"  fetched ok, {page['word_count']} words{' (from cache)' if page.get('_from_cache') else ''}")
        else:
            print(f"  fetch failed: {page.get('error')}")
    print()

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
    if style_chunk:
        allowed_ids.add(style_chunk["chunk_id"])
    verdict = verify(result, allowed_ids)

    print(f"VERIFIER: {verdict}")
    print()
    print("Reasoning:")
    print(f"  {(result.get('reasoning') or '').strip()}")
    print(f"Used chunks: {result.get('used_chunk_ids') or []}")


if __name__ == "__main__":
    main()
