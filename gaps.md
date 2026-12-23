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
  (2026-12-17: ids are now short, `source-of-truth-v3::r001`, but `verify()` is
  unchanged and still matches exactly.)
- **The source of truth (`source-of-truth/v3.md`) covers on-page and technical
  reasons only.** Off-page causes (Reddit and forum threads, YouTube, directory
  and review listings, backlinks, PR mentions) are Phase 2 of the catalogue's
  own scope and are not in it, so a competitor cited for one of those will get
  "I don't know" until they are added. The old Brand Mentions and Discussions
  theories are in git history only. (2026-12-17)
- **`source-of-truth/labels-v1.json` is Claude's draft, not reviewed by Tj.**
  Checker type (rule / mixed / judgment / external data / no check), the exact
  test, "how to use" and engine scope all come from the Checkers v1 sheet, and
  are Claude's calls. Nothing may treat them as research. (2026-12-17)
- **About 24 of the 60 rule and mixed checks need data `fetch_structure.py`
  does not fetch**: robots.txt, llms.txt, response headers, rendered DOM, site
  crawl, PageSpeed/CrUX, query text. They must return "unknown", never a
  guess. About 36 need only the raw HTML (not yet mapped one by one to
  `fetch_structure.py` fields). (2026-12-17)
- **Step 5 (`checks_v1.py`, `run_checks.py`): 39 of 60 rule/mixed checks have code; 21 are
  "unknown"** because the data is not fetched (robots.txt, llms.txt, response
  headers, rendered DOM, site crawl, PageSpeed). Of the 39, R014 and R017 always
  return unknown (footer / Organization name and per-sentence links are not
  extracted), and R006 is unknown on product pages (Offer prices not extracted).
  R019 (YMYL) and R055 (category page) return n/a: there is no detector for either.
  (2026-12-17)
- **Step 5 thresholds that are Claude's choice, not the catalogue's:** R069/R082
  pass at 100+ words of raw main text; R009 passes when more than half of H2s
  open with 40 words or fewer; R012 uses literal word overlap with the query,
  ignoring generic words (best, alternative, top...); R032 page types come from
  URL and H1 patterns. Tj has not reviewed these. (2026-12-17)
- **Contrast ranking only counts reasons whose catalogue Direction starts with
  "helps".** Free-text directions such as "mild help (accessibility/agent)" (R080)
  are skipped as causes, as are "conflicting" and "no effect". (2026-12-17)
- **Some reason texts say "above" or "below"** (about 48), which dangle once
  each reason is its own chunk. Left as written in the catalogue. (2026-12-17)
- **Embedding precision within a topic bucket is rough.** `all-MiniLM-L6-v2`
  separates topic *areas* correctly but ranks weakly within one area — in one
  real test the single most on-the-nose chunk ranked 4th, not 1st. May need a
  bigger/better model or a re-ranking step later; not urgent. (2026-12-10 day
  log)
- **Reddit's TLS-fingerprint 403-blocking** in `fetch_page.py` is documented
  but has no OAuth/PRAW fix built. Any citation sourced from a Reddit thread
  fails to fetch real page text.
- **YouTube fetch only pulls page metadata, not a transcript.** Every YouTube
  citation checked so far returns "no readable content extracted (~30-40
  words)" — just the page shell, no video transcript or comments. Since
  "discussion" bucket citations are heavily YouTube + Reddit, and Reddit is
  blocked outright (above), this leaves almost the entire discussion bucket
  with nothing real to ground reasoning in. Needs a transcript fetch (e.g.
  `youtube-transcript-api` or similar) added to `fetch_page.py` for YouTube
  URLs specifically. (2026-12-15, found while reviewing the full 82-row
  `--all` run)

- **Dec 18 first real step 6 run: 6 of 21 Haiku answers FAILed the verifier**
  (best screen recorder for mac: Screen Studio, Setapp; loom cheaper
  alternative: Tella; tella alternative: ScreenPal, Camtasia; video bitrate
  calculator: dr-lex). `verify()` was right each time. Four quoted the page text
  or the "what the check found" line instead of the reason text (e.g. Tella's own
  tagline, `query_intent: commercial`); two shortened the reason wording
  (`dateModified in JSON-LD` vs `dateModified in Article JSON-LD`). Fix built:
  explicit QUOTE RULE and labelled REASON TEXT in the prompt, plus one retry that
  tells the model what was wrong; a saved FAIL is now re-run next time. Not yet
  proven on a real run. Check the retry rate after the re-run. (2026-12-18)
- **R009 passes with almost no evidence on tiny pages, and step 6 still sends it
  as a cause.** Vmaker (a bare "Register" sign-up screen, no H2s), OpenScreen
  (1 of 1 H2) and Borumi (one H2) all got R009 ("concise direct answers") as the
  reason. The Vmaker answer even admits it "passes only vacuously", yet it is
  shown as a PASS row. Likely fix is a minimum-sections rule in the step 5 check
  (or in the cause-usable gate) so a one-H2 page can't count as a pass. Needs
  Tj's call on the threshold. (2026-12-18)
- **Nothing checks the factual claims inside `my_read`, only the quote.**
  `verify()` proves `cited_fact` is real reason text. It does not prove that what
  `my_read` says about the page is true. Example to spot-check: the Setapp row
  says Setapp's own article picks CleanShot X as "best overall", plus "last
  updated" dates on TechRadar and Setapp. Those came from the fetched page text
  but weren't verified by hand. Until a rule-based check exists (for example,
  numbers and dates in `my_read` must appear in the page text), Tj verifies these
  rows in the sheet before anything goes out. (2026-12-18)
- **"Used Chunk IDs" column is blank in the "December 18th run" sheet tab.** The
  print command used to read the saved files didn't include `used_chunk_ids`.
  Fill from `data/reasoning/` on the next pass. (2026-12-18)

## Phase 4 — draft_action_items.py (action items)

v2 2026-12-18 (branch `phase4-action-items`). No CursorClip input: items come
only from what the cited competitor pages do, merged per keyword + reason,
priority by distinct cited pages (3+ P1, 2 P2, 1 P3), one Haiku call per
keyword per batch of up to 3 signals, rule-based verifier checked per item, one retry for the failed items only.

- **v1 real run (Dec 18, gap-based) findings, fixed in v2:** (a) the same item
  repeated once per competitor page (puppydog x6, free-videoconverter x2) ->
  now one item per keyword + reason, listing every backing page; (b) "Based
  on" quotes were the reason's title line -> quote must now come from the
  Explanation line; (c) Vmaker's bare sign-up page added a
  weak R009 item -> thin-page rule (below); (d) keywords with no own page
  (video bitrate calculator) or where CursorClip already passed got "no
  action" although CursorClip still isn't cited -> own page removed from
  phase 4. (2026-12-18)
- **v2 first real run (Dec 18): 4 of 9 batches failed** on a 5-word minimum
  quote that Claude added (not asked for). R044's Explanation line is short
  phrases ("commercial favors listicles (40.86%)"), so good quotes failed.
  One failing item also dropped the whole batch, a side effect of batching 3
  reasons per call. Fixed: minimum removed (the Explanation-only rule already
  blocks title quotes); verifier is per item, the retry only redoes failed
  signals, and good items in the batch are kept. (2026-12-18)
- **Thin-page rule is Claude's default, not Tj's call yet.** A page with fewer
  than 3 H2 sections (with a paragraph under them) can't count as passing a
  section-based check (R009, R012, R023, R025, R026, R031, R036 - found from
  the checks that read headings/first paragraphs). It is applied in phase 4
  only; the step 5 check itself still passes them, so phase 3 can still
  send R009 for Vmaker-style pages. Change `MIN_SECTIONS` if 3 is wrong.
  (2026-12-18)
- **Some phase 4 items will already be done on CursorClip's page.** That is
  expected now: phase 5 filters them. (2026-12-18)
- **Phase 5 (parked):** fetch the client's page (`fetch_own_site.py`, kept),
  compare each phase 4 item: already done / needs edit / needs a new page, then
  decide what to work on. `data/own_pages.json` stays for it. (2026-12-18)
- **More LLM calls than v1.** No gap filter means more signals: about one call
  per 3 distinct reasons per keyword. Check the count in `--dry-run` before a
  real run. (2026-12-18)
- **The verifier can't check wording claims in `why`.** It enforces a real
  Explanation-line quote, allowed `where`, no rule ids, and numbers from the
  input. The prompt forbids claims about CursorClip's page, but a sentence
  without a number isn't matched to anything in code. (2026-12-18)
- **The number rule may be strict.** Any number not in the input fails the
  item, including harmless ones ("add 3 questions"). One retry is given.
  (2026-12-18)
- **Priority support counts every cited article page with a saved structure,**
  including pages whose phase 3 reasoning FAILed or skipped. Google redirect
  links and discussion sources are never counted. (2026-12-18)
- **Site-level reasons (robots.txt, llms.txt, sitemap, rendered DOM) come back
  "unknown"** on competitor pages too, so they never become signals.
  (2026-12-18)
- **Technical cross-site item (price/size wording everywhere) is out of this
  version**: it has no competitor citation behind it. (2026-12-18)
- **Discussion and backlink buckets are on hold** (on-page/technical only for
  now). Their rows show "bucket ... is on hold". (2026-12-18)
- **`export_review_sheet.py` still calls the old phase 4 functions**
  (`generate_action_items`, `verify_action_items`, `save_action_items`), which
  no longer exist. It was already crashing on the dead headings. Phase 4 now
  writes its own CSV; retire or update this script. (2026-12-18)
- **Examples are 4 of Tj's real items, style only.** Their Why lines use GSC
  numbers and thread research the pipeline doesn't have; the prompt says
  never reuse their facts. Improve `data/action_item_examples.json` over time.
  (2026-12-18)
- **`export_review_sheet.py`'s phase 3 rows are per-bucket-per-keyword**,
  while phase 2's rows are per-citation — they don't line up 1:1 in a
  combined sheet. Needs a join key or a different layout once phase 4 is
  fixed. (2026-12-15)
- **Old rubric's section 4 (editorial voice rules) and its "maps to Phase 3"
  section were dropped**, not carried forward, when rubric-v1.md was
  rewritten (PR1). Flagged in that PR's body, never answered: does any of
  that need to be preserved somewhere?

### Dec 19 review notes (Tj) - to fix later unless marked "planned"

Decisions (built 2026-12-19 on `phase4-action-items`; awaiting Tj's run):
- **Technical reasons never P1.** "Technical" = site structure + technical
  AEO = R050 to R084 (35 reasons, not only the Technical AEO category).
  These cap at P3 whatever the page count; content reasons (R001 to R049)
  come first in any ordering. Reason: we do not yet know whether tags and
  site-structure changes move the needle. (built: `TECHNICAL_REASONS`, `priority_from_count`)
- **Same items on different source URLs (Tella: ScreenPal vs Puppydog).**
  Items are merged per keyword + reason, so two pages that pass the same
  check give both rows the same item. Planned: each row shows only items
  unique to its page; shared items go into the keyword top 5. (built: "Scope"
  column in action_items.csv; the per-row sheet view filters on it)
- **Per-keyword top 5 on-page changes**, across all competitors and source
  URLs. Content items first, technical last. Each with task, where, why. The
  per-row output stays as it is (apart from the unique-items change). (built:
  `keyword_top5.csv` + `.json`, no LLM call. A shared item ranked below 5
  shows only in action_items.csv, not on any row or the top 5.)

Gaps (not planned yet):
- **One competitor, many days, many source URLs.** Today recurrence counts
  the competitor only. Needed: a column that keeps every source URL the
  competitor was cited with, with recurrence per URL (for example Borumi: 4
  URLs over 4 weeks, one URL cited 2 to 3 times).
- **Source types still "Unknown"** on some rows. Find out why and fix.
- **AI Overview text is not captured.** We keep the competitor name and
  source URL, not the generated text the citation sits in. That text is
  likely the strongest hint for why it was cited (for example an FAQ
  schema answer). Capture it word for word.
- **YouTube video behind a Google redirect link** shows as a vendor
  blog or unknown. Needs checking (see the Google redirect gap above).
- **One source URL cited for 2 or 3 keywords:** reasons should be written
  once per source URL, not once per keyword. Decide how to write it.
- **Directories and backlink-only sites (Product Hunt, TechJockey type).**
  Their whole job is listing products, so no article or H2 advice applies.
  Need a judge (LLM or rule) that labels the page a directory and says "get
  listed / get a backlink" instead.
- **Competitor's own listicle (Puppydog wrote 10 Screen Studio alternatives).**
  The action for us is "write our own article for that keyword", and
  "get a backlink from them". Needs a page-type label and an edge-case rule.
- **Two competitors cited for the same reason** get the same solution; check
  the merge handles it, and whether it should be one item.
- **`cited_fact` is sometimes not a real quote** for some competitors. The
  verifier checks quotes against the reason text, but the model can still
  pick a weak or wrong line. Check which rows and why.
- Not a gap (already solved): one source URL appearing under several competitor
  rows.

### Dec 19: how sure are we that a reason is why a page was cited? (parked, needs analysis)

- **Every item is a guess, not proof.** A reason becomes a signal when
  phase 3 picked it for the row and the competitor page passes its check.
  That says the page does the thing. It does not say the AI cited the page
  because of it. A page can pass H2, canonical, date and schema checks at once,
  and the real cause could be any of them, or none (brand strength, domain,
  retrieval). Nothing in the pipeline separates cause from coincidence yet.
- **Repeated items (H2 answers, last-updated date, listicle) across keywords.**
  In the Dec 18 round 2, R009 (H2 answers), R002 (date) and R044 (listicle)
  appear on 4 of 5 keywords. Likely reasons, not yet proven: (a) most pages
  pass these checks, so they are always "cited pages do it"; (b) phase 3
  retrieval keeps picking the same broad reasons; (c) no comparison with pages
  that were NOT cited, so a common trait looks like a cause. Needs an analysis
  of how often each reason passes on cited vs uncited pages before weighting.
- **Idea: use the AI Overview text as evidence.** The generated answer text
  shows what the AI actually quoted or paraphrased from each source (a table
  row, an FAQ answer, a date, a short direct answer). Match that text to page
  parts and to reasons. If the text lifts a table row, that supports the table
  reason; if it lifts an FAQ answer, that supports schema/FAQ. This would turn
  "the page has X" into "the AI used X". Depends on the gap "AI Overview text
  is not captured" above.
- **Idea: weighting.** Weight a reason by evidence, not by page count alone:
  (1) text-match to the AI Overview, (2) cited vs uncited pages for the same
  keyword, (3) repeat across days and keywords. Until then labels should say
  "pattern seen on cited pages", not "reason it was cited".

## Research / corpus

- **The Notion doc Tj linked early on still hasn't been read** — blocked on
  a JS/login wall. Unknown whether it holds anything not already covered in
  source-of-truth. (2026-12-10 day log, still open)

- **`data/checks/` now holds two unrelated file shapes.** `check_citations.py`
  (phase 2) writes `prompt<N>_<date>.json`; `run_checks.py` (step 5) writes
  `<sha256-of-url>.json` in the same directory. No actual filename collision
  (different naming schemes) and `draft_reasoning.py`'s row-listing glob
  already skips the url-hash files harmlessly (no `keyword` key), but worth a
  rename later if it gets confusing. (2026-12-18)

- **Step 6 does not run judgment checks yet.** The design says judgment
  reasons (status `needs_llm`, e.g. R008, R015, R018) go to the LLM with only
  that reason's chunk. `draft_reasoning.py` currently uses only reasons that
  PASSED in code, so judgment-only reasons can never be a cause. (2026-12-18)
- **Ranking rule 3 is not built.** The proposed ranking says a cause the
  competitor passes and CursorClip fails should rank higher. Step 6 ranks by
  Confidence only; the contrast logic exists in `run_checks.py` but is not
  wired in. Needs Tj's call. (2026-12-18)
- **Google redirect links (`google.com/goto?url=...`) are never resolved.**
  Step 6 answers these "I don't know" without a fetch, because checking
  Google's redirect page would describe Google, not the competitor. The real
  URL is still unknown (affects Tella, ScreenKite, Setapp, Capptivo rows in
  the Dec 17 run). (2026-12-18)
- **`locked.md` still says `TOP_K = 8`**, which no longer exists: step 6
  selects reasons by checks that passed, not by top-K similarity. Tj's file,
  not edited. (2026-12-18)

## Resolved

- ~~BLOCKING: `ACTION_CHUNK_HEADING` pointed at dead source-of-truth headings~~
  — phase 4 rebuilt without them: no fixed "How" text; items come from
  gaps (competitor passes, CursorClip fails) and are grounded in the reason
  text itself. (2026-12-18)

- ~~Rubric WHY bar sat in `allowed_ids`, so the model could cite it~~ (conflicted
  with the locked "rubric is never citeable" rule) — step 6 shows it as a
  writing instruction only; the verifier rejects any citation of it. (2026-12-18)
- ~~`verify()` false FAILs when the model dropped the `source-of-truth-v3::`
  prefix~~ — the tool schema now restricts `cited_chunk_id` and
  `used_chunk_ids` to the exact chunk ids shown (JSON-schema enum), so a
  shortened id can't be returned. `verify()` itself unchanged. (2026-12-18)
- ~~`--all` mixed every day's check files and reused old saved reasoning~~ —
  it read every `prompt*_*.json` (Dec 15 + 17 + 18 rows together) and skipped
  any row with a saved file, so old embedding-era reasoning would have been
  reused; `--refresh` only re-fetched pages despite the docstring. Now: newest
  file per prompt (or `--date`), records stamped `pipeline: step6-checks-v1`
  and re-run when the pipeline or URL differs, `--refresh` re-runs too.
  (2026-12-18)
- ~~Step 5 branch was missing the five step-4 fixes~~ — cherry-picked from
  the remote `step4-fetch-structure` branch (3b37c4e 6256992 401eb6b 2216388
  1c540d2). Without them `checks_v1.py` silently got no `text` and no
  `visible_text_dates`. (2026-12-18)

- ~~Bucket classification (article/discussion/backlink) silently broke for the
  v3 catalogue~~ — `classify_citation.classify()` read a leading "1."/"2."/"3."
  off a chunk's heading to vote on its bucket; `source-of-truth/v3.md`'s
  headings are "R001.", "R002." etc, so that vote had returned "unknown" for
  every row since the Dec 17 SOT replacement, except the direct Reddit/YouTube
  source-type shortcut (matches what the Dec 15/17 review sheet's Bucket
  column already showed). Fixed in `bucket_for_chunk()`: falls back to each
  v3 reason chunk's own `category` field (new `CATEGORY_TO_BUCKET` dict) when
  the heading has no leading number - all five v3 categories map to
  "article", since the catalogue has no discussion- or backlink-pillar
  reasons (see the entry above on off-page causes); the direct source_type
  shortcut still catches discussion citations. Verified against all 84 real
  reason chunks: 0 matched the old regex, 84/84 now resolve a bucket.
  `draft_reasoning.py`'s `resolve_bucket()` (step 6) already had its own
  workaround and didn't need touching. (2026-12-18)
- ~~`draft_reasoning.py` picked reasons by embedding top-K similarity search~~
  — step 6: replaced with a deterministic pick from step 5's own check
  results - only reasons whose "Check on page" actually PASSED on the cited
  page, ranked the same way `run_checks.py`'s `contrast()` ranks cause
  candidates (usable-as-cause first, then confidence), top 2-3 sent to the
  LLM, every passing reason logged in the saved record. `corpus_index.json` /
  `embed_corpus.py` / `SentenceTransformer` are no longer needed anywhere in
  this file. `verify()` (step 7) is unchanged - cited_fact is still checked as
  a real substring of the reason's text, pulled from `data/corpus_chunks.json`
  by chunk_id, same as before. (2026-12-18)
- ~~Theory A1 (self-contained claim unit) had no direct AEO-study confirmation~~ (and X2, which inherited it) — moot: the Theory-based source of truth was replaced by the 84-reason catalogue (`source-of-truth/v3.md`) on 2026-12-17, so A1 and X2 no longer exist. The same caution (an inferred mechanism standing in for a tested one) now lives in each reason's own Confidence and Evidence lines.
- ~~`task_text()` never reads Why, outputs the same bucket-label line
  regardless of keyword/competitor~~ — fixed by `draft_task()`, which drafts
  per-row from the actual Why material; `task_text()` is now fallback-only.
- ~~Rubric excluded entirely from phase 3 retrieval~~ — re-enabled narrowly
  (WHY bar only, as the always-included style chunk) once the rubric itself
  was rewritten to be worth citing. (2026-12-15)
- ~~Retrieval query was metadata-only, never saw the actual cited page~~ —
  `row_to_query_sentence()` built the embedding query from just competitor
  name + source_type + keyword (e.g. "OBS Studio, cited via vendor blog, for
  the keyword best screen recorder for mac"). The real fetched page content
  was only pulled in *after* retrieval, purely to paste into the prompt — it
  never influenced which chunks got selected. Confirmed cause of Pillar 1
  (Articles) — the pillar about content patterns: list structure,
  self-contained claims, intent-matching — consistently ranking near the
  bottom even for citations that are plainly articles; on the OBS Studio
  test row it ranked dead last at -0.064. Fixed by `build_query_text()`:
  when the page fetched successfully, its title + first ~100 words are
  folded into the query text; `main()` and `run_all()` both now fetch the
  page *before* ranking chunks, not after. Falls back to the old
  metadata-only sentence when there's no URL or the fetch failed. (2026-12-15)
