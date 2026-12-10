"""
Phase 3, step 2: turn each chunk into its number-list ("fingerprint").

Reads data/corpus_chunks.json (built by chunk_corpus.py) and, for every
chunk, converts its text into a list of 384 numbers using a small model
that runs entirely on your own machine - sentence-transformers'
'all-MiniLM-L6-v2'. No API key, no per-call cost: the model file
(~90MB) downloads once the first time this runs, then stays cached
locally for every run after that.

IMPORTANT - this needs to run on your own machine, not in the sandbox:
this environment's network is restricted to package registries and
GitHub, and the model download comes from huggingface.co, which gets
blocked here (confirmed: a test run hit "403 Forbidden, no rule or
network setting allows this host"). This is the same restriction that
meant fetch_page.py's real page fetches and check_citations.py's
DataForSEO calls also had to run on your Mac, not here.

Output: data/corpus_index.json - identical to corpus_chunks.json, with
one new field added to every chunk: "embedding" (the list of 384
numbers for that chunk's text).

Usage (on your Mac):
  pip install sentence-transformers
  python3 embed_corpus.py
"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).parent
CHUNKS_FILE = BASE_DIR / "data" / "corpus_chunks.json"
INDEX_FILE = BASE_DIR / "data" / "corpus_index.json"
MODEL_NAME = "all-MiniLM-L6-v2"


def main():
    # Imported inside main() so this file can still be read/linted even
    # before the package is installed.
    from sentence_transformers import SentenceTransformer

    if not CHUNKS_FILE.exists():
        raise SystemExit(f"Missing {CHUNKS_FILE}. Run chunk_corpus.py first.")

    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))
    print(f"Loaded {len(chunks)} chunks from {CHUNKS_FILE.name}")

    print(f"Loading embedding model '{MODEL_NAME}' (downloads once, ~90MB, then cached)...")
    model = SentenceTransformer(MODEL_NAME)

    texts = [c["text"] for c in chunks]
    print(f"Embedding {len(texts)} chunks...")
    embeddings = model.encode(texts, show_progress_bar=True)

    for chunk, vector in zip(chunks, embeddings):
        chunk["embedding"] = vector.tolist()

    INDEX_FILE.write_text(json.dumps(chunks, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {len(chunks)} embedded chunks to {INDEX_FILE.relative_to(BASE_DIR)}")
    print(f"Each chunk's embedding has {len(chunks[0]['embedding'])} numbers.")


if __name__ == "__main__":
    main()
