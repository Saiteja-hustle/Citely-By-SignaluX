"""
Phase 3, stage 3.3: classify why a citation happened.

Takes one real citation row (same as retrieve_test.py), retrieves the
nearest chunks, and sorts this citation into exactly one bucket:
"article" (on-page/technical), "discussion" (community/Reddit/YouTube),
or "backlink" (authority/off-page).

How: every chunk's heading already starts with its own bucket number -
"1.x" (article), "2.x" (discussion), "3.x" (backlink) - in both
source-of-truth-v1.md and rubric-v1.md. A few chunks have no number
(TL;DR, Caveats, rubric's style section) and are skipped, since they're
not about *why* a citation happens. For the retrieved chunks that do
have a bucket number, their similarity scores are added up per bucket -
not just counted - so one strong match can outweigh several weak ones.
Whichever bucket's total is highest is the classification.

This is a plain rule, not an LLM call: free, instant, and testable
without re-running the embedding model.

BUG, found and fixed 2026-12-18: bucket_for_chunk() read the bucket off a
leading "1."/"2."/"3." in the chunk's own heading - that was true of
source-of-truth-v1.md's old pillar-numbered headings, but source-of-
truth/v3.md (the 84-reason catalogue that replaced it on 2026-12-17) has
headings like "R001.", "R002." - no leading bucket digit at all. So this
vote has silently returned "unknown" for every citation since the Dec 17
swap, except the ones hitting the DIRECT_BUCKET_BY_SOURCE_TYPE shortcut
below (confirms what the Dec 15/17 review sheet's Bucket column already
showed: "unknown" everywhere except direct Reddit/YouTube rows). Fixed by
falling back to each v3 reason chunk's own `category` field (Article
writing / Content structure / Keywords and queries / Site structure /
Technical AEO - see CATEGORY_TO_BUCKET below) when the heading has no
leading number. Every one of those five categories maps to "article":
the 84-reason catalogue is on-page/technical only - it has no
discussion- or backlink-pillar reasons (see gaps.md), so under v3 the
similarity vote can only ever land on "article"; discussion citations
are still caught correctly by the direct source_type shortcut above.

Needs data/corpus_index.json (run embed_corpus.py first, on your Mac).

Usage:
  python3 classify_citation.py

Bug found 2026-12-11: summing similarity across every retrieved chunk in
a bucket (not taking the best one) means a bucket with several medium
matches can outscore a bucket with one highly specific match. Real case:
a Reddit discussion_thread citation retrieved one spot-on "discussion"
chunk (2.1, score 0.329) plus three weaker "article" chunks (summing to
1.047) - "article" won despite the citation being, literally, a Reddit
thread. Fix: when the citation's own real source_type is one bucket 2 is
*defined* to cover (discussion_thread, youtube_video - see this file's
own docstring above), skip the vote and classify straight from that
fact. Every other source_type (vendor_blog, third_party_roundup,
unknown, or none given) still falls back to the similarity vote, since
those genuinely can land in more than one bucket depending on how the
page itself is built.
"""

import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).parent
INDEX_FILE = BASE_DIR / "data" / "corpus_index.json"

# Same test row as retrieve_test.py - swap for any other real row.
TEST_ROW = {
    "competitor": "OBS Studio",
    "source_type": "discussion_thread",
    "source_label": "a reddit discussion thread",
    "keyword": "best screen recorder for mac",
}

TOP_K = 5
BUCKET_NAMES = {"1": "article", "2": "discussion", "3": "backlink"}
HEADING_NUMBER_RE = re.compile(r"^(\d+)\.")

# These source_types ARE bucket 2's own definition ("discussion -
# community/Reddit/YouTube") - no need to guess from similarity when we
# already know the real platform. Every other source_type (vendor_blog,
# third_party_roundup, unknown) stays on the similarity vote below,
# since those can genuinely land in more than one bucket.
DIRECT_BUCKET_BY_SOURCE_TYPE = {
    "discussion_thread": "discussion",
    "youtube_video": "discussion",
}

# source-of-truth/v3.md's 84 reasons (the Dec 17 catalogue) carry a
# `category` field instead of a numbered heading - every one of these five
# is on-page/technical, so every one maps to "article". If a discussion- or
# backlink-pillar category is ever added to the catalogue, add it here
# rather than assuming "article" by default.
CATEGORY_TO_BUCKET = {
    "Article writing": "article",
    "Content structure": "article",
    "Keywords and queries": "article",
    "Site structure": "article",
    "Technical AEO": "article",
}


def row_to_query_sentence(row: dict) -> str:
    return f"{row['competitor']}, cited via {row['source_label']}, for the keyword {row['keyword']}"


def cosine_similarity(a: list, b: list) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def bucket_for_chunk(chunk: dict):
    """Read the bucket off the chunk's own heading number (source-of-
    truth-v1.md's old "1.x"/"2.x"/"3.x" scheme) first; if there's no
    leading number, fall back to the chunk's `category` field (source-of-
    truth/v3.md's 84-reason catalogue - see CATEGORY_TO_BUCKET and the
    BUG note above). Returns 'article' / 'discussion' / 'backlink', or
    None if neither is present (not a why-citation-happens section, e.g.
    a "meta" or "rubric" chunk)."""
    m = HEADING_NUMBER_RE.match(chunk["heading"].strip())
    if m:
        return BUCKET_NAMES.get(m.group(1))
    return CATEGORY_TO_BUCKET.get(chunk.get("category"))


def classify(scored_chunks: list, source_type: str | None = None):
    """scored_chunks: list of (score, chunk) tuples, already ranked,
    restricted to the top-K retrieved. source_type: this citation's own
    real source_type if known - when it's one of the platforms bucket 2
    is defined to cover (see DIRECT_BUCKET_BY_SOURCE_TYPE above),
    classify directly from that fact instead of the similarity vote.
    Returns (winning_bucket, bucket_totals dict, evidence dict of
    bucket -> contributing chunks)."""
    direct = DIRECT_BUCKET_BY_SOURCE_TYPE.get(source_type)
    if direct is not None:
        totals = {"article": 0.0, "discussion": 0.0, "backlink": 0.0}
        totals[direct] = 1.0
        evidence = {"article": [], "discussion": [], "backlink": []}
        evidence[direct] = [(1.0, f"source_type is {source_type!r} - bucket 2's own definition covers this directly")]
        return direct, totals, evidence

    totals = {"article": 0.0, "discussion": 0.0, "backlink": 0.0}
    evidence = {"article": [], "discussion": [], "backlink": []}

    for score, chunk in scored_chunks:
        bucket = bucket_for_chunk(chunk)
        if bucket is None:
            continue  # skip chunks with no bucket number (TL;DR, caveats, etc.)
        totals[bucket] += score
        evidence[bucket].append((score, chunk["heading"]))

    if all(v == 0.0 for v in totals.values()):
        return "unknown", totals, evidence

    winner = max(totals, key=totals.get)
    return winner, totals, evidence


def main():
    from sentence_transformers import SentenceTransformer

    if not INDEX_FILE.exists():
        raise SystemExit(f"Missing {INDEX_FILE}. Run embed_corpus.py first.")

    chunks = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    model = SentenceTransformer("all-MiniLM-L6-v2")

    query_sentence = row_to_query_sentence(TEST_ROW)
    print(f"Row: {TEST_ROW}")
    print(f"Query: \"{query_sentence}\"\n")

    query_vector = model.encode([query_sentence])[0].tolist()

    scored = [(cosine_similarity(query_vector, c["embedding"]), c) for c in chunks]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    top = scored[:TOP_K]

    print(f"Top {TOP_K} retrieved chunks:")
    for score, chunk in top:
        bucket = bucket_for_chunk(chunk) or "(no bucket)"
        print(f"  {score:.3f}  [{bucket:<10}] {chunk['heading']}")

    winner, totals, evidence = classify(top, source_type=TEST_ROW.get("source_type"))

    print(f"\nBucket totals (sum of scores within top {TOP_K}):")
    for bucket, total in sorted(totals.items(), key=lambda kv: kv[1], reverse=True):
        print(f"  {bucket:<10} {total:.3f}")

    print(f"\n=> Classification: {winner}")
    print(f"   Evidence chunks for '{winner}':")
    for score, heading in evidence[winner]:
        print(f"     {score:.3f}  {heading}")


if __name__ == "__main__":
    main()
