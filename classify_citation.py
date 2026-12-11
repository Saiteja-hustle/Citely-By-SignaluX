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

Needs data/corpus_index.json (run embed_corpus.py first, on your Mac).

Usage:
  python3 classify_citation.py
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
    """Read the bucket straight off the chunk's own heading number.
    Returns 'article' / 'discussion' / 'backlink', or None if the
    heading has no leading number (it's not a why-citation-happens
    section)."""
    m = HEADING_NUMBER_RE.match(chunk["heading"].strip())
    if not m:
        return None
    return BUCKET_NAMES.get(m.group(1))


def classify(scored_chunks: list):
    """scored_chunks: list of (score, chunk) tuples, already ranked,
    restricted to the top-K retrieved. Returns (winning_bucket,
    bucket_totals dict, evidence dict of bucket -> contributing chunks)."""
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

    winner, totals, evidence = classify(top)

    print(f"\nBucket totals (sum of scores within top {TOP_K}):")
    for bucket, total in sorted(totals.items(), key=lambda kv: kv[1], reverse=True):
        print(f"  {bucket:<10} {total:.3f}")

    print(f"\n=> Classification: {winner}")
    print(f"   Evidence chunks for '{winner}':")
    for score, heading in evidence[winner]:
        print(f"     {score:.3f}  {heading}")


if __name__ == "__main__":
    main()
