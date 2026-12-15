# Gaps

Living list of known gaps, bugs and open questions across the pipeline. Add a
dated bullet under the right phase when something new turns up. Don't delete
a resolved one — move it to "Resolved" with the date it got fixed, so there's
a record of what used to be broken.

## Phase 2 — check_citations.py (DataForSEO call + LLM extraction)

- **Several competitor "citations" have no real URL**, flagged
  `⚠️ no citation — might not be a real product`: Loom (loom cheaper
  alternative), Cap (best screen recorder for mac / loom cheaper alternative /
  tella alternative). Worth a manual check before trusting these as real
  citations rather than name-drops in the AI Overview's own framing text.
  (2026-12-15)

## Phase 3 — draft_reasoning.py (reasoning)

- **`verify()` does exact-string chunk_id matching**, no prefix
  normalization. A model citing a short id (e.g. `A1`) instead of the full
  `source-of-truth-v1::a1-...` form would FAIL even with a correct quote.
  More likely now that chunk_ids are per-Theory. Not yet fixed.
- **Embedding precision within a topic bucket is rough.** `all-MiniLM-L6-v2`
  separates topic *areas* correctly but ranks weakly within one area — in one
  real test the single most on-the-nose chunk ranked 4th, not 1st. May need a
  bigger/better model or a re-ranking step later; not urgent. (2026-12-10 day
  log)
- **Theory A1 (self-contained claim unit) has no direct AEO-study
  confirmation** — flagged in source-of-truth's own "Known gaps" section.
  Every supporting example is general IR/retrieval research applied by
  inference, not a study that tested self-containment on real AEO citations.
  A1 is currently the most load-bearing Theory for `draft_reasoning.py`'s own
  grounding, so this is a real weak foundation, not a footnote. X2 (the
  cross-pillar version) inherits the same gap.
- **Reddit's TLS-fingerprint 403-blocking** in `fetch_page.py` is documented
  but has no OAuth/PRAW fix built. Any citation sourced from a Reddit thread
  fails to fetch real page text.

## Phase 4 — draft_action_items.py (action items)

- **BLOCKING: `ACTION_CHUNK_HEADING` points at dead headings.** It maps each
  bucket (article/discussion/backlink) to a fixed heading in
  `source-of-truth/v1.md` (`### 1.5...`, `### 2.4...`, `### 3.4...`) to pull
  "how to fix this" text from. The Dec 15 rewrite restructured the doc around
  Theories and dropped every "what this means for action" section entirely —
  none of those three headings exist anymore. `draft_task()` and the
  `task_text()` fallback both crash on this. Needs a decision: write new
  action sections into source-of-truth, or have the LLM draft "how" from
  retrieved Theory chunks at runtime instead of a fixed lookup. (2026-12-15,
  raised, not yet fixed)
- **`export_review_sheet.py`'s phase 3 rows are per-bucket-per-keyword**,
  while phase 2's rows are per-citation — they don't line up 1:1 in a
  combined sheet. Needs a join key or a different layout once phase 4 is
  fixed. (2026-12-15)
- **Old rubric's section 4 (editorial voice rules) and its "maps to Phase 3"
  section were dropped**, not carried forward, when rubric-v1.md was
  rewritten (PR1). Flagged in that PR's body, never answered: does any of
  that need to be preserved somewhere?

## Research / corpus

- **The Notion doc Tj linked early on still hasn't been read** — blocked on
  a JS/login wall. Unknown whether it holds anything not already covered in
  source-of-truth. (2026-12-10 day log, still open)

## Resolved

- ~~`task_text()` never reads Why, outputs the same bucket-label line
  regardless of keyword/competitor~~ — fixed by `draft_task()`, which drafts
  per-row from the actual Why material; `task_text()` is now fallback-only.
- ~~Rubric excluded entirely from phase 3 retrieval~~ — re-enabled narrowly
  (WHY bar only, as the always-included style chunk) once the rubric itself
  was rewritten to be worth citing. (2026-12-15)
