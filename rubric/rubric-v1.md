# Citely Rubric — Part 2: Why & Task Judgment Bars

Two separate bars. Why is the foundation. Task is built from Why — specifically, the competitor's finding *plus* CursorClip's own current gap — never from Why alone and never from category/bucket alone.

Three pillars covered: Articles, Discussions, Brand mentions. Built only from Tj's own real, verified rows (loom cheaper alternative / screen studio alternative / best screen recorder for mac / tella alternative sheets). Technical is parked — no real Why/Task judgment material supplied yet. Add it the same way, from real rows, when it exists.

---

## WHY bar

A passing Why does three things always, and a fourth conditionally:

1. **Names a real, specific source** — not a category. An actual page, directory, thread, or channel, with a concrete detail pulled from it (a literal title, a literal count, a literal price).
2. **Contrasts it against what CursorClip's own current page/profile/listing actually says or lacks right now** — not a generic gap, the specific gap.
3. **Ties to a real tracked number where one exists** — GSC position, impressions, clicks, "feeds N of M lines," "cited N of M runs."
4. **Flags confidence, but only on the part that's actually uncertain** — not every line needs a hedge. State what's directly observed as fact. Hedge only the part that isn't confirmed yet.

**Writing rules for the Why text (added Dec 17, 2026):**

- **Never name a catalogue or rule id.** No "R012", no "reason 12", no "check R031 failed". Say what was observed on the page in plain words. Ids belong only in the structured fields (`cited_chunk_id`, `used_chunk_ids`, `cited_fact`), never in the reason itself.
- **Length: 2 lines by default, 3 when the contrast or the number needs it. Never more.**

Point 4 is the one correction worth naming: it is not "every Why needs a confidence tag." It's "say what you know plainly, flag only what you don't." Example of doing this correctly in one sentence — the rest of the claim is stated flat, only the uncertain clause gets flagged:

> "The 'one-time purchase' group had only 2 tools on 13 Oct (seen once, a hypothesis)."

**PASS — Articles**
> "Cap's page and CursorClip's page both compare one tool with Loom, and the AI cited Cap's anyway. What differs is the title: Cap's reads as the answer to the query, CursorClip's reads as a pricing guide ('Loom Pricing 2026: Plans, Free Plan Limits, Cheaper Option'). The page holds position 9.25 with 1,381 impressions and 0 clicks."

Named source (Cap's page, its actual title) → contrast (CursorClip's actual current title) → real number (9.25 / 1,381 / 0) → no hedge needed, this was directly observed.

**PASS — Discussions**
> "A r/macapps moderator pointed to this form. It is a permanent, rule-approved listing, unlike a Reddit reply that can be buried or removed. Maker posts on r/macapps got Capptivo into this answer."

Named source (the mod-linked form) → contrast (permanent listing vs. a buried reply) → real precedent (Capptivo, same route, same result).

**PASS — Brand mentions**
> "Techjockey's Screen Studio alternatives page feeds 3 of the 4 'Paid and one-time' lines in the AI answer. One source behind three lines is the clearest case of a single listing moving the answer."

Named source + exact count (3 of 4) → the leverage insight stated directly, no hedge, because it's a direct count from the observed answer.

**FAIL (ids in the reason)**
> "R012 and R031 fail on CursorClip's page."

Names a rule id instead of a real source. No contrast against CursorClip's actual page, no number, nothing the reader can check. Fails the id rule and all four points above.

**FAIL (from the current pipeline, not from Tj's material)**
> "Fits the general pattern, no documented case for this specific competitor."

No named source. No contrast against CursorClip's own page. No number. And the one thing it does flag — lack of evidence — is flagged as the whole answer instead of as a qualifier on a real claim. Fails all four.

---

## TASK bar

A passing Task is the one concrete, specific change that is derived from **both**:
(a) the specific trait found in the competitor/cited source named in that row's own Why, and
(b) the specific thing CursorClip's own page/profile currently has or lacks.

Mechanism: `[competitor does X, specifically]` + `[we currently do/lack Y, specifically]` → `[do Z, the specific bridge]`. Never a bucket label. Never derivable from the pillar name alone — if you can guess the Task from knowing only "this is an Articles row," it hasn't cleared the bar.

**PASS — Articles**
Why: *"Every tool in the answer has a plain 'Best for' line, and the AI lifts those lines from each tool's own page. Screen Studio's homepage names its use cases and the AI wrote 'Best for: sleek product demos, tutorials, and promotional clips'. CursorClip's homepage says 'demos, tutorials and walkthroughs start polished, not raw' and never says 'screen recorder for Mac', so there is no sentence to quote."*
Task: **"Rewrite the homepage opening: best-for sentence and feature list"**

This is the cleanest case of the mechanism: competitor side (Screen Studio's exact line, exactly what the AI lifted) + own side (CursorClip's exact current line, and exactly what it's missing) → the bridge is obvious and specific, not a style note.

**PASS — Discussions**
Why: *"Screenhance's page, which Google cites, has an 8-question FAQ and the AI's description of it matches those answers. Buyers in Reddit and Hacker News threads ask the same questions. CursorClip's roundup has a 7-question FAQ that does not answer these."*
Task: **"Add an FAQ built from real thread questions"** — with the How listing the actual 5 questions, sourced from the real threads, not invented.

**PASS — Brand mentions**
Why: *"Tool Finder fed 5 of 8 tool lines in the 'tella alternative' answer on 13 Oct. If CursorClip is not in it, the AI has no line to write."*
Task: **"Submit CursorClip to Tool Finder"**

**FAIL (current pipeline's task_text() bug output)**
> "Map fan-out before writing." / "Find the threads AI Overviews already cite." / "Stop buying links for AI visibility."

Each is a paraphrase of the bucket itself (article / discussion / backlink), not a decision derived from any specific row. Same output regardless of keyword or competitor — proof it never reads Why.

---

## Confidence vocabulary (as Tj actually uses it)

Plain fact, no tag, when directly observed: position/impressions/clicks numbers, a literal title, a literal count from a live answer.
Hedged, with the hedge attached only to the uncertain clause: "not yet verified," "a hypothesis," "seen once," "Not yet verified" (used site-wide for unconfirmed third-party price reports).

---

## Technical — parked

No real Why/Task rows from Tj cover this pillar. Robots.txt / sitemap / llms.txt / mobile speed — real, but unexamined against his own judgment so far. Do not build a taste rubric for it from guesswork. When he has real rows, add it the same way: pull verbatim PASS examples, state the bar from them.
