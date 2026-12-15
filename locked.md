# Locked

Only what Tj has explicitly confirmed as locked goes in this file — nothing
added speculatively, nothing inferred. A locked entry is finalized: it does
not get touched, refactored, "improved," or reinterpreted for any reason —
not a new idea, not an apparent bug, not a cleanup pass — until Tj explicitly
orders a change to that specific entry. If something here needs fixing,
raise it in `gaps.md` and wait for the order; don't fix it here.

---

## Phase 2 — DataForSEO call (scraping) + LLM formatting

**Locked: 2026-12-15.** Confirmed against a real run of all 5 tracked
keywords, reviewed row-by-row in the "Dec 15th run" tab of
[the tracking sheet](https://docs.google.com/spreadsheets/d/1baqDr-3RRBHWU_lnSPKt9YjgJ-ZLScBgNMOK9deAYL8/edit?usp=sharing)
(34 unique competitor-citation rows across 5 keywords).

### Entry point

`python3 check_citations.py` — no arguments. Reads every keyword from
`data/prompts.json` (stand-in for a future Prompt table) and runs the full
loop below once per keyword.

### Cadence gate (stages 2.12/2.13)

`_cadence_decision()` in `check_citations.py`: daily for the first
`CADENCE_SWITCH_DAY` (= 7) days since `data/report.json`'s `started_at`,
weekly after. Gate only applies when `TRIGGER_EVENT_NAME == "schedule"`
(GitHub Actions cron) — any manual run, local or via the Actions "Run
workflow" button, always goes ahead regardless of cadence.

### The DataForSEO call

`call_dataforseo(keyword)` → `build_request_body(keyword)` → one POST to
`https://api.dataforseo.com/v3/serp/google/organic/live/advanced` per
keyword. Auth via HTTP Basic, built in `get_auth_header()` from
`DATAFORSEO_AUTH_B64` (or `DATAFORSEO_LOGIN`/`DATAFORSEO_PASSWORD`) in
`.env`.

Request body — comment in the code calls these **"Locked settings, matching
what was hand-verified in the Playground"**:
- `location_name`: "United States"
- `language_code`: "en"
- `device`: "desktop"
- `os`: "macos"
- `depth`: 10
- `load_async_ai_overview`: true

### Parsing the response

`extract_ai_overview_item(api_response)` — pulls the `ai_overview` item out
of the response. Handles both real-API shape
(`tasks[0].result[0].items`) and the DataForSEO Playground's "copy JSON"
shape (`result[0].items`, no `tasks` wrapper).

### Brand check (pure string match, no LLM)

`brand_is_named(ai_overview_item, "CursorClip")` — checks every text field
of the AI Overview item (markdown, element titles/text/markdown, every
reference's source/title/text) via `_collect_haystacks()`, including
reference-only mentions (own brand cited as a source still counts as a win).

### Known-competitor check (pure string match, no LLM)

`find_known_competitors()` — exact match of `KNOWN_COMPETITORS` (hardcoded
list in `check_citations.py`: Loom, Tella, Screen Studio, OBS Studio, Cap,
Camtasia, Descript, ScreenPal, MotionShine, Borumi, FocuSee, Cursorful,
OpenScreen, Screenhance Studio) against the **visible answer text only**
(`include_references=False` — a competitor's site merely writing a
comparison article elsewhere doesn't count as being named as an
alternative). This is the trustworthy/official count; the LLM discovery
below is for finding names not yet on this list.

Each match carries `is_search_keyword` (true when the matched name is
essentially the search term itself, e.g. "Screen Studio" matching inside a
"screen studio alternative" search — flagged as not a real citation, not
silently dropped).

### LLM extraction (stages 2.10/2.11) — the only LLM call in phase 2

Why an LLM at all: Google's AI-generated prose kept producing new
bullet/bolding shapes regex never fully covered. Scoped narrowly as a
reading task ("read this paragraph, point at a citation from a closed
list"), not a reasoning task — model is `claude-haiku-5-5`
(`ANTHROPIC_MODEL` env override available).

1. `_collect_citations_for_llm(ai_overview_item)` — builds the **closed
   candidate list**: every real citation URL anywhere in the item (top-level
   `references[]`, every element's `references[]` and `links[]`), deduped
   by URL. This is the only set of URLs the model is allowed to use.
2. `_llm_extract_competitors(prose_text, candidates, brand_name, keyword)` —
   forced tool call (`tool_choice: {"type": "tool", "name":
   "report_competitors"}`, never free text) against the `REPORT_COMPETITORS_TOOL`
   schema: `competitors: [{name, source_url, source_type}]`, where
   `source_type` is one of `vendor_blog | third_party_roundup |
   youtube_video | discussion_thread | unknown` and `source_url` must be
   copied verbatim from the candidate list or `null`.
3. `extract_competitors()` — **never trusts the model's output as-is**:
   - Own brand filtered out (`_is_own_brand`).
   - Exact-duplicate names collapsed (first wins).
   - Near-duplicate names folded together (substring match, both ≥4 chars —
     e.g. "Telestream ScreenFlow 10" folds into an already-added
     "ScreenFlow"); if the earlier entry had no URL and the duplicate does,
     the URL is upgraded onto the existing entry rather than lost.
   - **Any `source_url` not in the real candidate list is overwritten to
     `null`** — the model can never introduce a URL it invented.
   - **Any `source_type` not in `_VALID_SOURCE_TYPES`, or with no URL behind
     it, is overwritten to `"unknown"`** — a type label is never shown next
     to "no url found".
   - Google's redirect URLs (`google.com/goto?url=...`) are unwrapped to the
     real destination where possible, via `resolve_google_redirect()`.

### Recurrence tagging (stage 2.14 — a flag, not a new table)

`_tag_recurrence()`, scanning `data/checks/` for this same prompt_id over
`RECURRENCE_WINDOW_DAYS` (= 7): tags each competitor as recurring over N of
the last M checked days, or "new — not seen in last N day(s)". Reads
already-saved check files as the history; never guesses at days that were
never actually checked.

### Output (stand-in for the Check table, stages 2.8/2.9)

`save_check(result)` writes one file per keyword per day:
`data/checks/prompt{prompt_id}_{YYYY-MM-DD}.json`. Fields: `prompt_id`,
`keyword`, `checked_at`, `status_code`, `status_message`, `cost`,
`overview_present`, `named`, `asynchronous_ai_overview`,
`known_competitors_named` (the reliable list), `competitors` (LLM-discovery
list, may include names not yet on `KNOWN_COMPETITORS`), `raw_response`
(the full DataForSEO response, kept in full).

### Observed cost (Dec 15 run, for reference)

$0.002–$0.004 per keyword, 5 keywords checked, ~$0.014 total.

### What's locked, specifically

- The DataForSEO request shape and all five "hand-verified" settings above.
- The two-tier competitor signal: `KNOWN_COMPETITORS` exact-match (trusted
  count) vs. LLM discovery (exploratory, always re-validated in code).
- The LLM's role being narrowly "match a name to a real citation," never
  "decide what's true" — every url and every source_type it returns is
  checked against ground truth already in hand before being accepted.
- The output file shape and location (`data/checks/prompt{N}_{date}.json`).
- `KNOWN_COMPETITORS` as a list is explicitly NOT locked in content — it's
  seeded from testing and meant to be updated as the real competitor set
  gets defined. Locked is the *mechanism* around it, not today's 14 names.
