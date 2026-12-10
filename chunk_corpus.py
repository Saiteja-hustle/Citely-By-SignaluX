"""
Phase 3, step 1: chunk the two corpus files into retrievable pieces.

What this does, in plain terms: it cuts source-of-truth/v1.md and
rubric/rubric-v1.md at their own headings (## and ###) into small,
self-contained pieces. Each piece becomes one row: which file it came
from, its heading, and its body text. Nothing is summarized or
reworded here - this step only cuts, it doesn't understand anything yet.

Output: data/corpus_chunks.json, a list of chunk objects:
  {
    "chunk_id": "source-of-truth-v1::2.1",
    "file": "source-of-truth/v1.md",
    "heading": "2.1 What makes one Reddit thread get cited over another",
    "level": 3,
    "text": "<heading line>\n\n<body text>",
    "word_count": 412
  }

A heading with fewer than MIN_BODY_WORDS words of actual content under
it (e.g. a bare "## Part 1: ..." divider with no text before its first
child heading) is dropped rather than kept as a near-empty chunk - its
child headings carry the real content.

Usage:
  python3 chunk_corpus.py
"""

import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).parent
CORPUS_FILES = [
    BASE_DIR / "source-of-truth" / "v1.md",
    BASE_DIR / "rubric" / "rubric-v1.md",
]
OUTPUT_FILE = BASE_DIR / "data" / "corpus_chunks.json"
MIN_BODY_WORDS = 10

HEADING_RE = re.compile(r"^(#{2,3})\s+(.*)$")


def slugify(text: str, max_words: int = 6) -> str:
    """Turn a heading into a short, readable, filesystem-safe id fragment."""
    words = re.findall(r"[A-Za-z0-9]+", text.lower())
    return "-".join(words[:max_words]) or "section"


def chunk_file(path: Path):
    """Split one markdown file into heading-bounded chunks."""
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")

    # Find every ## / ### heading line and its position.
    headings = []  # list of (line_index, level, heading_text)
    for i, line in enumerate(lines):
        m = HEADING_RE.match(line)
        if m:
            level = len(m.group(1))  # 2 or 3
            headings.append((i, level, m.group(2).strip()))

    chunks = []
    source_name = path.stem if path.stem != "v1" else path.parent.name + "-" + path.stem
    # e.g. source-of-truth/v1.md -> "source-of-truth-v1"
    #      rubric/rubric-v1.md   -> "rubric-v1" (stem is already "rubric-v1")

    dropped = []
    for idx, (line_i, level, heading_text) in enumerate(headings):
        start = line_i
        end = headings[idx + 1][0] if idx + 1 < len(headings) else len(lines)
        body_lines = lines[start + 1 : end]
        body_text = "\n".join(body_lines).strip()
        word_count = len(body_text.split())

        if word_count < MIN_BODY_WORDS:
            dropped.append(heading_text)
            continue

        full_text = f"{heading_text}\n\n{body_text}"
        chunks.append(
            {
                "chunk_id": f"{source_name}::{slugify(heading_text)}",
                "file": str(path.relative_to(BASE_DIR)),
                "heading": heading_text,
                "level": level,
                "text": full_text,
                "word_count": len(full_text.split()),
            }
        )

    return chunks, dropped


def main():
    all_chunks = []
    for path in CORPUS_FILES:
        if not path.exists():
            print(f"SKIP (not found): {path}")
            continue
        chunks, dropped = chunk_file(path)
        all_chunks.extend(chunks)
        print(f"{path.relative_to(BASE_DIR)}: {len(chunks)} chunks kept, {len(dropped)} dropped (too short)")
        for d in dropped:
            print(f"  dropped (empty divider): {d}")

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(all_chunks, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {len(all_chunks)} total chunks to {OUTPUT_FILE.relative_to(BASE_DIR)}")

    # Quick sanity printout: id + word count for every chunk.
    print("\nChunk list:")
    for c in all_chunks:
        print(f"  [{c['word_count']:>4} words] {c['chunk_id']}: {c['heading']}")


if __name__ == "__main__":
    main()
