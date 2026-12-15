# Locked

Decisions and finished pieces of work we're not revisiting right now. If
something here needs to change later, that's a deliberate new decision —
raise it explicitly, don't just drift back into it mid-task.

## Pipeline shape

- **Phase numbering** (2 = DataForSEO call + LLM extraction, 3 = reasoning,
  4 = action items) is the working vocabulary for this repo, as of
  2026-12-15.
- **Anti-hallucination pattern, locked across every LLM-calling stage:** the
  model is always forced into a fixed shape via a tool call, never free text,
  and every factual claim it makes is checked in code against ground truth
  already in hand before being trusted. Phase 2 checks `source_url` against
  the real DataForSEO citation list; phase 3 checks `cited_fact` as a literal
  substring of the real chunk text. Any new LLM-calling stage follows this
  same shape.
- **Phase 4 redefinition (2026-12-11):** action items, not finished fix
  content. One row per task: Priority, Task, Where, Why, How, Ready Claude
  prompt — matching Tj's real CursorClip priority sheet, not a mockup.
- **Technical action item is cross-cutting, not a 4th bucket.** Always P1,
  always present, grounded in the global own-page fetch rather than any
  competitor citation.
- **YouTube stays in the "discussion" bucket**, not its own pillar (Tj's
  explicit call, 2026-12-11).
- **Priority rule is intentionally basic:** 3+ citations behind a pattern →
  P1, 2 → P2, 1 → P3. Tj's own words: "just a basic is good, will improve
  overtime" — not to be over-engineered until there's a real reason to.

## Phase 3 (reasoning)

- **source-of-truth-v1 is the only ranked/citeable file.** `cited_chunk_id`
  can only ever point at a source-of-truth chunk.
- **Rubric is never citeable, only ever an always-included instruction.**
  Currently just the WHY bar (`rubric-v1::why-bar`), injected into every
  prompt regardless of similarity ranking — governs HOW the reasoning should
  read, never itself quotable as evidence. (2026-12-15)
- **TOP_K = 8** source-of-truth chunks sent to the prompt (tuned up from 5
  after a real run showed the right chunk missed top-5 by one slot).

## Corpus

- **Chunking splits on `##`/`###`/`####` headings** (as of the Dec 15
  re-chunk) — one chunk per Theory in source-of-truth, one chunk per `##`
  section in rubric.
- **`data/corpus_index.json` (embeddings) is never committed** — it's a
  local, Mac-generated file, regenerated with `embed_corpus.py` whenever the
  corpus changes.
