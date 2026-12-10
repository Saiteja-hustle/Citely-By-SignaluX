"""
Phase 3, step 3: prove retrieval works on one real example.

Takes one real citation row (hard-coded below, from your own golden-pair
data), turns it into a plain sentence, converts that sentence into a
number-list the same way embed_corpus.py did for every chunk, then
checks which stored chunks are closest to it.

This does NOT write any "why" reasoning yet - it only proves that the
right rubric/source-of-truth sections get pulled back for a real
citation. Eyeball the output: do the top matches make sense for this
row? If yes, retrieval is proven and the next step (actually generating
the reason with Claude) can start.

Needs data/corpus_index.json to exist first (run embed_corpus.py, on
your Mac, before this).

Usage:
  python3 retrieve_test.py
"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).parent
INDEX_FILE = BASE_DIR / "data" / "corpus_index.json"

# One real row, taken from your own CursorClip tracking (the "Final" tab /
# track-brand-mentions-in-ai-search post): a Reddit thread cited for
# "best screen recorder for mac". Swap this for any other real row to
# test a different case.
TEST_ROW = {
    "competitor": "OBS Studio",
    "source_type": "discussion_thread",
    "source_label": "a reddit discussion thread",
    "keyword": "best screen recorder for mac",
}

TOP_K = 5


def row_to_query_sentence(row: dict) -> str:
    """Turn one citation row's raw facts into one plain sentence - no
    reasoning added, just the facts stitched together."""
    return f"{row['competitor']}, cited via {row['source_label']}, for the keyword {row['keyword']}"


def cosine_similarity(a: list, b: list) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def main():
    from sentence_transformers import SentenceTransformer

    if not INDEX_FILE.exists():
        raise SystemExit(f"Missing {INDEX_FILE}. Run embed_corpus.py first.")

    chunks = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    print(f"Loaded {len(chunks)} embedded chunks from {INDEX_FILE.name}\n")

    model = SentenceTransformer("all-MiniLM-L6-v2")

    query_sentence = row_to_query_sentence(TEST_ROW)
    print(f"Query (built from one real citation row):\n  \"{query_sentence}\"\n")

    query_vector = model.encode([query_sentence])[0].tolist()

    scored = []
    for chunk in chunks:
        score = cosine_similarity(query_vector, chunk["embedding"])
        scored.append((score, chunk))

    scored.sort(key=lambda pair: pair[0], reverse=True)

    print(f"Top {TOP_K} closest chunks:\n")
    for score, chunk in scored[:TOP_K]:
        print(f"  {score:.3f}  [{chunk['file']}] {chunk['heading']}")

    print(f"\nLowest-scoring chunk (for contrast):")
    score, chunk = scored[-1]
    print(f"  {score:.3f}  [{chunk['file']}] {chunk['heading']}")


if __name__ == "__main__":
    main()
