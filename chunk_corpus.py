"""
Phase 3, step 1: chunk the two corpus files into retrievable pieces.

What this does, in plain terms: it cuts source-of-truth/v3.md and
rubric/rubric-v1.md at their own headings (##, ### and ####) into small,
self-contained pieces. Each piece becomes one row: which file it came
from, its heading, and its body text. Nothing is summarized or
reworded here - this step only cuts, it doesn't understand anything yet.

As of Dec 17, 2026 the source of truth is the 84-reason catalogue
(source-of-truth/v3.md). Its real retrievable unit is one reason
(#### R001 ... #### R084) - that's the level cited_chunk_id is grounded
against, and every reason carries its own "Check on page" line. Reason
chunks get the short id source-of-truth-v3::r001. Everything else in that
file (Summary, Sources, Gaps) is kept as kind "meta": chunked, but never
citeable. (Before Dec 17 the unit was one Theory, #### A1 etc.)

Output: data/corpus_chunks.json, a list of chunk objects:
  {
    "chunk_id": "source-of-truth-v3::r002",
    "file": "source-of-truth/v3.md",
    "heading": "R002. Keep facts accurate and current",
    "level": 4,
    "kind": "reason",              # reason | meta (SOT) | rubric
    "reason_id": "R002",           # reason chunks only, plus the four
    "category": "Article writing", # fields below, copied word for word
    "direction": "helps",          # from the chunk's own bullet lines
    "confidence": "High",
    "origin": "new research",
    "text": "<heading line>\n\n<body text>",
    "word_count": 94
  }

A heading with fewer than MIN_BODY_WORDS words of actual content under
it (e.g. a bare "## Pillar 1: ..." divider with only an intro sentence,
or a "### Theories" divider with no text before its first #### child)
is dropped rather than kept as a near-empty chunk - its child headings
carry the real content.

Usage:
  python3 chunk_corpus.py
"""

import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).parent
CORPUS_FILES = [
    BASE_DIR / "source-of-truth" / "v3.md",
    BASE_DIR / "rubric" / "rubric-v1.md",
]
OUTPUT_FILE = BASE_DIR / "data" / "corpus_chunks.json"
MIN_BODY_WORDS = 10

HEADING_RE = re.compile(r"^(#{2,4})\s+(.*)$")
REASON_HEADING_RE = re.compile(r"^(R\d{3})\.\s")
FIELD_RE = re.compile(r"^- \*\*(Category|Direction|Confidence|Origin):\*\* (.*)$", re.M)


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
            level = len(m.group(1))  # 2, 3 or 4
            headings.append((i, level, m.group(2).strip()))

    chunks = []
    source_name = path.parent.name + "-" + path.stem if re.fullmatch(r"v\d+", path.stem) else path.stem
    is_sot = path.parent.name == "source-of-truth"
    # e.g. source-of-truth/v3.md -> "source-of-truth-v3"
    #      rubric/rubric-v1.md   -> "rubric-v1" (stem is already "rubric-v1")

    dropped = []
    seen_slugs = set()
    # Tracks the nearest preceding heading at each level, so a repeated
    # heading (e.g. every pillar has its own "Contradictions within this
    # pillar") can be disambiguated with its parent section's slug instead
    # of silently colliding into one chunk_id.
    parent_by_level = {}
    for idx, (line_i, level, heading_text) in enumerate(headings):
        start = line_i
        end = headings[idx + 1][0] if idx + 1 < len(headings) else len(lines)
        body_lines = lines[start + 1 : end]
        body_text = "\n".join(body_lines).strip()
        word_count = len(body_text.split())

        # Headings at a shallower level than this one are no longer this
        # heading's ancestors once we've moved past them; clear anything
        # deeper-or-equal before recording this heading as a potential parent.
        for lvl in [l for l in parent_by_level if l >= level]:
            del parent_by_level[lvl]

        if word_count < MIN_BODY_WORDS:
            dropped.append(heading_text)
            parent_by_level[level] = heading_text
            continue

        reason_m = REASON_HEADING_RE.match(heading_text) if is_sot else None
        base_slug = reason_m.group(1).lower() if reason_m else slugify(heading_text)
        slug = base_slug
        if slug in seen_slugs:
            # Collided with an earlier heading in this file (a heading
            # like "Contradictions within this pillar" repeats once per
            # pillar) - disambiguate with the nearest parent heading.
            parent_text = next(
                (parent_by_level[lvl] for lvl in sorted(parent_by_level, reverse=True)),
                None,
            )
            if parent_text:
                slug = f"{slugify(parent_text)}-{base_slug}"
            # If it still collides (shouldn't happen), fall back to a
            # numeric suffix rather than silently overwriting a chunk_id.
            n = 2
            while slug in seen_slugs:
                slug = f"{base_slug}-{n}"
                n += 1
        seen_slugs.add(slug)
        parent_by_level[level] = heading_text

        full_text = f"{heading_text}\n\n{body_text}"
        chunk = {
            "chunk_id": f"{source_name}::{slug}",
            "file": str(path.relative_to(BASE_DIR)),
            "heading": heading_text,
            "level": level,
            "kind": ("reason" if reason_m else "meta") if is_sot else "rubric",
        }
        if reason_m:
            chunk["reason_id"] = reason_m.group(1)
            fields = dict(FIELD_RE.findall(body_text))
            for k in ("Category", "Direction", "Confidence", "Origin"):
                chunk[k.lower()] = fields.get(k, "")
        chunk["text"] = full_text
        chunk["word_count"] = len(full_text.split())
        chunks.append(chunk)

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
