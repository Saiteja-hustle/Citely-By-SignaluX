# Citely — AEO Citation Rubric, v1

**Status: v1, secondary to source-of-truth-v1.** Built from material that already existed — the signalux.co blog posts (your own researched, sourced AEO/SEO writing) and your own 3-day CursorClip tracking log — not from a fresh research pass, and not evidence-graded the way source-of-truth-v1 is. Where the two disagree, `source-of-truth/v1.md` wins (see the Part 3 correction below, already applied). This file's real value going forward is section 4 (the style/voice rules) and the bucket-2 community/format patterns straight from your own tracking data, which source-of-truth-v1 corroborates but doesn't replace.

This file is organized the way you asked: three causal buckets a citation gap falls into, each ending in what that means for action. A fourth section covers how the reasoning should be *written*, pulled from your own editorial rules — that's judgment too, just about output, not about citations.

---

## 1. On-page articles & technical SEO

**Eligibility is a gate, not a differentiator.** A page has to be indexed and snippet-eligible (no noindex/nosnippet, robots.txt open, internally linked) before quality is even considered. If a gap traces here, it's a yes/no technical check, not a content judgment call.
→ *Action:* URL Inspection in Search Console, check robots.txt and CDN rules, fix and request recrawl.

**Extraction structure is the single biggest lever measured.** Semrush's 304,805-URL study found "clarity & summarization" (answer-first, self-contained passages) carries the largest citation lift of anything tested: +32.83% cited vs. non-cited. Concretely: a direct 2-3 sentence answer opens every H2/H3, in 40-300 word self-contained blocks, each answering exactly one sub-question, with headers written as the literal question a buyer would type.
→ *Action:* run the **Extraction Test** — copy the first two sentences under each heading into a blank doc with nothing else around them; if it doesn't read as a complete, correct answer alone, move the one sentence doing the real work to the top. (Your own format guidelines run this before every post ships — same test, applied here to a competitor's page instead of your own draft.)
Note also: a citation doesn't only come from a passage's opening line — Search Engine Journal's analysis of Growth Memo's data found 53% of citations pull from the *middle* of a paragraph, 24.5% from the first sentence, 22.5% from the last. The fix is the same (every sentence in the block has to stand alone), it just means checking the whole chunk, not only its first line.

**Schema doesn't move citations on its own, but still matters for the page it sits on.** Ahrefs' matched test of 1,885 pages found no reliable citation lift from adding JSON-LD (+2.4% / +2.2% / -4.6% across three engines, all noise-level) and Google says there's no special schema for AI features. FAQ rich results in classic Search ended entirely May 2026. What schema still does: remove ambiguity for the extraction model about what a block *is* (a Q&A pair, an author, a price), and a 2026 Search Engine Land test found schema *quality*, not just presence, may still affect AI Overview pull-in.
→ *Action:* don't chase schema as an AI-visibility fix on its own. Match the type to real page content (Article, FAQPage, HowTo), keep it mirroring visible text exactly, and treat it as a clarity signal, not a lever.

**E-E-A-T is the trust layer underneath all of this.** Named author bio beats "the team," a sourced, dated figure next to every claim beats a hedge ("most," "growing"), and corroboration *off* your own domain (press, guest posts, being cited elsewhere) outweighs anything you say about yourself.
→ *Action:* real byline with credentials, inline dated sources for every number, consistent brand facts everywhere (site, G2, directories) — conflicting descriptions of the same brand read as noise to a model doing cross-checks.

**Topical authority, not one isolated page.** A single page can win a narrow, exact-match query. It can't carry a competitive category alone — the AI layer favors sites that cover a topic from multiple linked angles.

**Technical floor.** Speed, mobile rendering, crawlability — none of the above matters if the page fails here first.

**Bing indexation is its own separate check, specifically for ChatGPT.** ChatGPT's live search runs on Bing's index via OAI-SearchBot, not Google's. A page can rank #1 on Google and be invisible to ChatGPT if it's never been checked against Bing. Three OpenAI crawlers are controlled independently in robots.txt (GPTBot, OAI-SearchBot, ChatGPT-User) — blocking one doesn't block the others, and most sites that blocked them did it by accident in 2023 and never revisited it.

**llms.txt has no measured ranking effect.** 97% of files that exist get zero crawler requests (Ahrefs, 137K domains). Cheap to add, not a lever — don't treat a missing llms.txt as the reason for a gap.

---

## 2. Discussions, threads & community content

**Community sources dominate comparison/discussion-shaped queries over solo vendor pages.** This is the one most visible in your own CursorClip data: "best screen recorder for mac" was cited via a 2-year-old Reddit thread, a Microsoft Community thread, YouTube and a personal blog — only one vendor's own site (Cap) made the cut, and even Screen Studio itself got cited *through* the Reddit thread, not its own site. "Loom cheaper alternative" split similarly: YouTube backing four tools, one Reddit thread backing one, vendor pages backing only two.
→ *Why:* these queries are inherently comparison-shaped ("alternative," "best X for Y"), and a thread full of real people comparing options already matches that shape. A vendor page arguing for itself structurally doesn't.
→ *Action:* participate honestly (disclosed, useful, not promotional) in the threads already being cited for your terms — don't start new ones hoping they'll rank. This is one of the few genuinely free levers here.

**One source can carry disproportionate weight.** In your own log, a single Reddit thread backed the intro sentence, Screen Studio *and* OBS Studio's citations in one AI Overview — one placement moved three citations at once. A gap diagnosis should name the single highest-leverage thread/roundup to target, not treat all citations as equally worth chasing.

**Format match beats brand size.** Your own 3-day tracking found the *only* query where CursorClip won (camtasia alternative mac) wasn't about brand strength — it was the one query where CursorClip already had a page shaped exactly like the list the Overview wanted (short list, name + one-time price). The eleven losses all shared pages that didn't match the shape Google was already building.
→ *Action:* before writing anything new, identify the exact shape of the answer the Overview is already assembling for that keyword (priced list? best-for breakdown? comparison table?) and build a page in that shape, not a generic "best X" article.

**YouTube is a real, separate citation source**, not a nice-to-have: Ahrefs found YouTube at 5.6% of all AI Overview citations industry-wide, and it shows up repeatedly as a primary source across every one of your own four golden-pair keywords.

---

## 3. Backlink authority & off-page signals

**Correction (source-of-truth v1): domain authority and raw backlink counts are weaker here than this section originally assumed.** Surfer's ~5M-citation study puts PageRank/domain-authority correlation with AIO citation at **roughly −0.05 to −0.07 — noise-level**, and Ahrefs' 75,000-brand study puts raw backlink count at only **0.218**. What actually correlates with AI visibility is *brand mentions* (unlinked included) at **0.664**, and YouTube mentions specifically at **0.737** — both well above backlinks. Read "authority" here as corroboration (your name showing up, consistently, across independent sources), not link equity.
→ *Reading a gap:* ranking top-10 is still the single most reliable route into the candidate pool (it's necessary-ish, not sufficient — ~52% of cited sources, Surfer, weren't top-10). But if a competitor is cited *and* ranks top-10, don't assume backlinks are why — check whether they're also the one getting *mentioned* elsewhere (reviews, YouTube, press) before diagnosing a link-building gap. If they're cited without ranking top-10 at all, the citation is coming from content/community-shape reasons (bucket 1 or 2), not authority.

**Third-party roundups and directories are a distinct, trusted intermediary authority — but not all directories, and not evenly.** Source-of-truth v1 narrows this with real numbers (SE Ranking, 22,729 AIOs): five platforms — Gartner Peer Insights, G2, Capterra, Software Advice, TrustRadius — hold 88% of all review-platform citation links. Generic directories without first-hand review depth (AlternativeTo, SaaSHub, FinancesOnline) were cited **zero times** in that dataset. Review-platform presence also tracks the query itself: 49% of explicit "review"-worded AIOs cite a review platform, vs. only 17% of "best/top list" AIOs.
→ *Action:* getting a brand listed on the five platforms above — not directories generically — is usually higher-leverage than backlink outreach, and matters most on review-intent queries specifically, less on "best X" ones (bucket 2's roundups/listicles dominate those instead).

**Replicable vs. non-replicable link tactics.** The real question on a competitor's backlink gap isn't "how do we match their count," it's which part of their profile is a tactic you can copy (a guest post pattern, a tool-directory submission) versus a byproduct of their age or size (years of organic mentions). Chasing the second kind wastes effort.

---

## 4. How the reasoning itself should be written (your own editorial rubric, applied to this output)

This governs the *shape* of the "why" and the action step Phase 3 generates, not the citation content above.

- **Insight leads, numbers follow as evidence — never the reverse.** If the "why" could have its claim deleted and still read fine, it's a report, not a reason.
- **Every number/claim carries a source and a checked-date**, inline, not in a footnote.
- **Auditor stance, not cheerleader.** State plainly what's confirmed vs. not; "unconfirmed" is said once, flatly, no hedge-padding.
- **A reason that can't be turned into a concrete next step isn't finished.** This is your own verifier, stated independently in the editorial guidelines and in how you framed Phase 3's success criteria — the same rule from two different angles.
- **Separate your read from the cited fact, explicitly.** Your format guidelines give this its own labeled section ("My Read on This") specifically so a reader can tell where sourced fact ends and interpretation starts. The same split applies to Phase 3's output: the "why" is the interpretation (your read, generated fresh), the rubric pattern + fetched page content underneath it are the cited fact it has to trace back to.
- **Flag a reasoned-not-confirmed claim as exactly that, in the line itself** — "treat this as a model, not a confirmed mechanism" — rather than stating it flatly or burying the caveat in a footer. Several of the citation mechanics in sections 1-3 above (how Google's AI Overview actually weighs a signal, why one source got pulled over another) are reasoned from public data, not confirmed by Google — the output should say so inline wherever it leans on one of those, not just at the rubric level.

---

## How this maps to a Phase 3 opportunity

For one Citation row (competitor, source URL, source type, keyword):
1. Check bucket 3 first — does the cited competitor also rank top-10 for this keyword? That single fact routes the diagnosis toward authority (3) or content/community shape (1/2).
2. Match the source type to bucket 1 or 2's patterns to name the specific reason — not "they have better content," but which pattern above it matches.
3. Write the reason per section 4's rules, citing the real fetched page content (not just its title) plus whichever rubric pattern above it matches.
4. The action step follows directly from the matched pattern's own "→ Action" line — that's what makes it convertible, not a separate creative step.
