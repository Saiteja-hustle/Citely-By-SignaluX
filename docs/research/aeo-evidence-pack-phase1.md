# On-page and Technical AEO Reasons Catalogue v1 — New Evidence Pack (Phase 1)

The strongest new evidence says that most on-page "AEO hacks" have no proven effect on AI citation. llms.txt, schema added on its own, chunking and Core Web Vitals beyond a passing score all show null or weak results. The factors that do have measured support are retrieval/ranking eligibility, how closely headings match the query, coverage of fan-out sub-queries, freshness (everywhere except Google AI Overviews), and content that AI crawlers can read without running JavaScript. Google's own AI optimization guide, first published May 15, 2026 and last updated Dec 2, 2026, now officially lists llms.txt, chunking, special schema and "rewriting for AI" as things site owners can ignore.\[1\]\[2\] That puts it in direct conflict with much vendor advice.

## TL;DR
- **Official guidance moved:** Google says it ignores llms.txt and special markup, that chunking is not required, that no special schema is required, and that writing pages for every fan-out query can breach its scaled-content-abuse policy. Microsoft (Dec 9, 2026) still recommends headings, Q&A, lists and tables, keeping qualifiers next to claims, plain HTML rather than images or PDFs, and IndexNow for freshness.
- **Best-supported positive levers:** being retrieved and ranked (AirOps: ChatGPT cites the position-1 retrieved page 58.4% of the time vs 14.2% at position 10), headings that match the query (30% → 41% citation rate), ranking for fan-out sub-queries (Surfer: 161% more likely to be cited), and freshness (Ahrefs: AI assistants cite pages 25.7% "fresher" than organic results, but AI Overviews cite pages 16 days *older*).
- **Null or conflicting results to build into the checklist:** Ahrefs' causal schema test (1,885 pages) found no lift. Four llms.txt datasets found almost no fetching and no citation correlation. In the largest, Ahrefs' "We Analyzed 137K Sites: 97% of llms.txt Files Never Get Read" (Jun 15, 2026), 97% of files got zero requests in May 2026, and AI retrieval bots sent only 1.1% of the requests that did arrive. A 107,352-page CWV study found speed is a gate, not a lever. Page length and question-phrased headings show conflicting results across studies. No study links URL structure or source-page readability scores to AI citation.

## Key Findings (what changed vs. our existing 34 reasons)

1. **Google's mythbusting list is now the most authoritative null finding in the catalogue.** It covers llms.txt, chunking, rewriting for AI, inauthentic mentions (out of scope) and over-focusing on structured data.\[2\] It should override vendor claims for Google AI Overviews and AI Mode specifically.
2. **ChatGPT-specific studies (AirOps, SE Ranking) disagree with Google's framing on some points.** Examples are JSON-LD correlating with +6.5 pp citation rate and 120–180-word sections scoring best.\[3\]\[4\] Treat these as engine-specific correlations, not universal rules.
3. **On page length the evidence is directly contradictory.** SE Ranking says longer is better for ChatGPT. AirOps says 500–2,000 words is best and 5,000+ words underperforms. Google says there is no ideal length.\[2\]\[3\]\[5\]
4. **Question-phrased headings are mixed.** Several same-site and descriptive studies find more question headings on cited pages. One small study (21 sites) found the reverse.\[6\]\[7\] The more robust driver appears to be *semantic match between heading and query*, not the question mark itself.
5. **Site-structure evidence tying internal links to AI citation is thin and mostly from small vendors.** Official sources (Microsoft, Google) mention internal linking only as a discovery foundation.

---

## Details

### Category 1 — Article writing

**W1. Unique, first-hand, "non-commodity" content is the single most important factor for Google AI features.** Google says such content "will likely influence your website's presence in generative AI search in the long run more than any of the other suggestions in this guide". It contrasts "7 Tips for First-Time Homebuyers" (commodity) with first-hand expert takes.\[2\]
- Source: Google Search Central, "Optimizing your website for generative AI features on Google Search", https://developers.google.com/search/docs/fundamentals/ai-optimization-guide (first published May 15, 2026; last updated Dec 2, 2026)\[1\]
- Type: official engine guidance | Engines: Google AI Overviews and AI Mode | n: none
- Direction: helps (asserted, not measured)
- Mechanism: stated — AI systems look at many sources, so a unique viewpoint "stands out"; retrieval goes through core ranking and quality systems (RAG/grounding)\[2\]
- Checkable: hard to check automatically. Proxies are first-person experience markers ("we tested", "I"), original images, and original data tables.

**W2. Keep facts accurate and up to date (Google).**
- Source: same Google guide | Type: official guidance | Engines: AIO, AI Mode
- Direction: helps
- Mechanism: stated — it keeps content "represented accurately when it's linked in generative AI responses"\[2\]
- Checkable: visible "last updated" date; `dateModified` in Article JSON-LD; HTTP `Last-Modified` header.

**W3. AI assistants cite fresher pages than Google organic results, except AI Overviews (conflict within one study).** AI-cited URLs averaged 1,064 days old vs 1,432 days for organic SERPs ("25.7% fresher").\[8\] ChatGPT showed the strongest preference, citing pages 393–458 days newer than organic.\[9\] Google AI Overviews cited pages about 16 days *older* than organic.\[8\] The average cited page is still roughly 2.9 years old.\[10\]\[11\]
- Source: Ahrefs (Ryan Law, Xibeijia Guan), "AI Assistants Prefer to Cite 'Fresher' Content (17 Million Citations Analyzed)", https://ahrefs.com/blog/do-ai-assistants-prefer-to-cite-fresh-content (Jul 28, 2025; modified Apr 27, 2026)\[12\]
- Type: vendor study | Engines: ChatGPT, Perplexity, Gemini, Copilot, AIO | n: 16.975M cited URLs\[12\]
- Direction: helps for assistants; no effect or slightly negative for AIO
- Mechanism: not stated (correlational; Ahrefs measures age from when its crawler first saw the page, not the true publish date)\[13\]
- Checkable: `datePublished` / `dateModified` in JSON-LD and visible dates.

**W4. Recently updated pages earn more ChatGPT citations.** Pages updated within the past 3 months averaged 6.0 citations vs 3.6 for pages not recently refreshed.\[14\] Brand-new pages also averaged only 3.6.
- Source: SE Ranking, "How to optimize for ChatGPT…", https://seranking.com/blog/how-to-optimize-for-chatgpt/ (Nov 24, 2025). Many secondary write-ups (e.g. freshlycited.com) consistently attribute these figures to this study.
- Type: vendor study (XGBoost/SHAP model) | Engines: ChatGPT | n: 129,000 domains, 216,524 pages, 100,000 prompts\[15\]
- Direction: helps
- Mechanism: not stated. SEJ notes the study gives no ChatGPT version or timeframe.\[16\]
- Checkable: `dateModified` less than 90 days old.

**W5. Freshness sweet spot for ChatGPT: pages 30–89 days old outperformed both brand-new pages and pages older than about 2 years.**\[5\]
- Source: AirOps × Kevin Indig, "The Fan-Out Effect", https://www.airops.com/report/the-fan-out-effect-what-happens-between-a-query-and-a-citation (Apr 13, 2026). Age finding as reported secondhand.
- Type: vendor study | Engines: ChatGPT | n: 16,851 queries, 50,553 responses, 353,799 pages\[17\]\[18\]
- Direction: helps (non-linear)
- Mechanism: not stated
- Checkable: page age taken from `datePublished`.

**W6. Microsoft: stale facts lead to wrong agent decisions, so keep price, availability and delivery facts current.**\[19\]
- Source: Microsoft Advertising blog (Krishna Madhavan), "GEO in 2026: What's changed, what still works", https://about.ads.microsoft.com/en/blog/post/december-2026/geo-in-2026-whats-changed-what-still-works (Dec 9, 2026)
- Type: official engine guidance | Engines: Copilot / Bing AI, agents | n: none
- Direction: helps
- Mechanism: stated — grounding must be "complete, fresh, and authoritative". An outdated price can make an agent reject the product.\[19\]
- Checkable: Product/Offer JSON-LD `price` matches the visible price; `priceValidUntil`.

**W7. Fact and data density plus expert input correlate with ChatGPT citations.** Articles with 19+ data points averaged 5.4 citations vs 2.8 for others. Pages with expert quotes averaged 4.1 citations vs 2.4 without.
- Source: SE Ranking (as W4; exact figures from secondary sources citing the study, e.g. encited.com and dev.to; SE Ranking primary not fetched)
- Type: vendor study | Engines: ChatGPT | n: 216,524 pages
- Direction: helps
- Mechanism: not stated
- Checkable: count of numeric tokens or percentages in body text; presence of named expert quotes (`<blockquote>` or quoted text with a name and title).

**W8. Keep qualifiers next to the claims they qualify.** Microsoft's example contrasts "Quiet cat toy" (weak) with "Quiet on carpet; audible on hard floors such as tile" (strong).\[19\]
- Source: Microsoft, Dec 9, 2026 (as W6)
- Type: official guidance | Engines: Copilot / Bing, agents
- Direction: helps
- Mechanism: stated — passages are retrieved on their own, so a qualifier that sits elsewhere gets lost\[19\]
- Checkable: semi-automatic. Flag claim sentences whose conditions ("only", "except", "if") appear in a different paragraph.

**W9. Concise direct answers: "one- to two-sentence responses that directly address a question"; page titles should "clearly summarize what the content delivers" in natural language.**\[20\]
- Source: Microsoft Advertising, "Optimizing Your Content for Inclusion in AI Search Answers", https://about.ads.microsoft.com/en/blog/post/october-2025/optimizing-your-content-for-inclusion-in-ai-search-answers (Oct 8, 2025)
- Type: official guidance | Engines: Copilot / Bing
- Direction: helps
- Mechanism: stated — Copilot "parses" content into smaller structured pieces and judges each for authority and relevance\[20\]\[21\]
- Checkable: first paragraph after each H2 is 40 words or fewer; `<title>` and H1 align semantically.

**W10. Page length — conflicting evidence.**
- (a) SE Ranking: under 800 words averaged 3.2 ChatGPT citations; over 2,900 words averaged 5.1.\[3\]
- (b) AirOps: 500–2,000 words performed best; 5,000+ words underperformed pages under 500 words.\[5\]\[17\]
- (c) Ahrefs short-vs-long study (174,048 AIO-cited pages, reported secondhand): 53.4% of cited pages are under 1,000 words.\[9\]
- (d) Google: "There's no ideal page length."\[2\]
- Type: mixed (vendor studies plus official) | Engines: ChatGPT (a, b), AIO (c, d)
- Direction: **conflicting**
- Mechanism: AirOps suggests narrow focus beats breadth; the others give none
- Checkable: main-content word count. Flag only extremes (e.g. over 5,000 words).

**W11. Most-cited listicles are longer and updated more often.** Top-1%-cited listicles had a median of 5,030 words vs 3,749 for listicles cited once. 66.6% were updated after citation collection vs 49.7%.\[22\]
- Source: Otterly.ai, "What the top 1% of pages cited in AI search have in common", https://otterly.ai/blog/what-top-1-percent-pages-cited-ai-search-have-in-common/ (2026)
- Type: vendor study | Engines: multiple | n: 392 top-1% pages\[22\]
- Direction: helps (descriptive). Otterly notes basic technical SEO "differed little".\[22\]
- Mechanism: not stated
- Checkable: word count; change in `dateModified`.

**W12. Pages that answer the question directly get cited more.** In blind AI-rater scoring of 195 cited/uncited page pairs, direct-answer pages won.\[23\]
- Source: TJ Robertson, "2026 AI Citation Study", https://tjrobertson.com/ai-citation-study/ (2026)
- Type: practitioner study | Engines: ChatGPT, AI Mode, AIO | n: 193,507 answers\[23\]
- Direction: helps
- Mechanism: not stated
- Checkable: proxy — the H1 or first H2 is followed by a declarative answer sentence that contains the query's head noun.

**W13. Sentence length: pages averaging 11–14 words per sentence had about 7% higher citation likelihood.**\[5\]
- Source: attributed to AirOps (Apr 2026) by secondary sites; not verified in primary
- Type: vendor study (secondhand) | Engines: ChatGPT
- Direction: helps (weak)
- Mechanism: not stated
- Checkable: mean words per sentence.
- **This is the only readability-adjacent AI-citation datapoint found. No study ties Flesch-Kincaid scores of source pages to AI citation.** (Medical papers that apply Flesch scores to chatbot *outputs* are not relevant.)

**W14. Brand and entity consistency.** Microsoft/Bing guidance is reported to recommend "consistent entity representation" and content that "doesn't contradict itself elsewhere on the site".\[24\]\[25\]
- Source: secondhand only (Cognizo and SeriesX write-ups of Bing guidance)
- Type: secondhand reporting | Engines: Copilot
- Direction: helps (asserted)
- Mechanism: not stated
- Checkable: Organization `name` / `sameAs` consistent across pages; brand name identical in `<title>`, footer and schema.

### Category 2 — Content structure

**S1. Headings that semantically match the query are "the strongest content signal".** Citation rate rose from 30% to 41% across heading-to-query similarity buckets (BAAI/bge-base embeddings). Even among top-retrieved pages, high query match added +19 pp.\[17\]
- Source: AirOps, Apr 13, 2026 (URL as W5)\[26\]
- Type: vendor study | Engines: ChatGPT | n: 16,851 queries / 353,799 pages\[17\]
- Direction: helps
- Mechanism: partly stated — selection happens after retrieval, among retrieved pages
- Checkable: embedding similarity between the target query and the best-matching H2/H3.

**S2. Question-phrased headings — conflicting evidence.**
- (a) Machine Relations "Index page structure study" (Nov 2026; same-site comparison across ChatGPT, Claude, Gemini, AI Mode and Perplexity): a question heading appeared on 53.7% of cited pages vs 41.5% of uncited pages from the same site.\[6\]\[27\]
- (b) Geekytech (1,226 questions, 2026): 29% of ChatGPT-cited passages sat under question headings vs 16% for Gemini. 65% of cited pages had 3 or more question-style headings.\[28\]\[29\]
- (c) SIGI "Structural Correlates of AI Citation" (21 sites): question-H2 share was **6% on cited sites vs 54% on uncited sites** (inverse).\[7\]
- (d) Ahrefs (Si Quan Ong), "How to Rank on ChatGPT: What Actually Works (Based on Data)" (Mar 13, 2026; modified Nov 6, 2026): "Content with question marks in headings gets cited at double the rate (18% vs 8.9%)." This is Ahrefs summarizing Kevin Indig's 1.2M-citation ChatGPT analysis, not Ahrefs' own data.
- URLs: https://machinerelations.ai/research/content-structure-ai-citation-rates-2026 ; https://www.geekytech.co.uk/resources-tools/ai-citation-study-2026/ ; https://generativeintelligence.institute/publications/SIGI-2026-037/
- Direction: **conflicting** (the small sample in (c) is the weakest of these)
- Mechanism: not stated
- Checkable: share of H2/H3 elements ending in "?" or starting with how/what/why/when.

**S3. More H2 sections correlate with citation.** 79.0% of cited pages had 3 or more H2s vs 64.0% of uncited pages from the same site (Machine Relations).\[27\] SIGI: cited sites averaged 14 H2s vs 6.\[7\] TJ Robertson: pages with more H2 sections "did a little better".\[23\]
- Type: practitioner/vendor studies | Engines: multi
- Direction: helps (agreement across 3 independent sources)
- Mechanism: not stated
- Checkable: count of `<h2>` elements.

**S4. Section length of 120–180 words between headings performed best.** Those pages averaged 4.6 ChatGPT citations vs 2.7 for sections under 50 words (about 70% more).\[3\]\[15\]
- Source: SE Ranking, Nov 24, 2025
- Type: vendor study | Engines: ChatGPT | n: 216,524 pages
- Direction: helps
- Mechanism: not stated
- **Conflicts in spirit with Google**, which says "There's no requirement to break your content into tiny pieces".\[2\]
- Checkable: word count between consecutive headings.

**S5. Cited passages are short and self-contained.** The typical cited passage was 56 words. ChatGPT-cited passages were the first block under a heading 53% of the time (Gemini 46%).\[29\]
- Source: Geekytech, 2026 (11,037 cited passages)\[29\]
- Type: practitioner study | Engines: ChatGPT, Gemini, AIO
- Direction: helps
- Mechanism: not stated
- Checkable: first `<p>` after each heading is a complete statement of 40–80 words.

**S6. Chunking is not required — official null.** "There's no requirement to break your content into tiny pieces for AI… Google systems are able to understand the nuance of multiple topics on a page."\[2\]
- Source: Google guide (as W1)
- Type: official | Engines: AIO, AI Mode
- Direction: no effect
- Mechanism: stated
- **Conflicts with** Microsoft (Oct 2025: "avoid long walls of text"; Dec 2026: "self-contained passages") and with S4/S5.\[19\]\[20\]

**S7. Tables appear on more cited pages.**
- 37.7% of cited pages had at least one table vs 23.1% of same-site uncited pages (Machine Relations, Nov 2026).\[27\]
- 41% of cited pages had a table, and 59% of independent review pages had comparison tables (Geekytech).\[28\]
- Comparison pages with 3 tables earned 25.7% more ChatGPT citations (AirOps, secondhand).\[27\]
- Direction: helps (agreement)
- Mechanism: not stated by the studies. Microsoft says tables make answers "snippable".\[20\]
- Checkable: presence and count of `<table>` with `<th>`.

**S8. Lists.** Pages with 7–26 list sections were 6–15.2% more likely to be cited (AirOps, secondhand).\[5\] The median cited page had about 30 list items (Geekytech).\[28\] Lists appeared on 74–92% of cited pages across 4 providers (Kojable, descriptive).\[30\]
- Direction: helps (correlational)
- Checkable: count of `<ul>`/`<ol>` and `<li>` elements.

**S9. Don't hide answers in tabs, accordions or expandable menus; avoid critical information only in images or PDFs.**\[19\]\[20\]
- Source: Microsoft, Oct 8, 2025 and Dec 9, 2026
- Type: official | Engines: Copilot / Bing, agents
- Direction: hurts if violated
- Mechanism: stated — "AI systems may not render hidden content"\[20\]
- Checkable: key text inside `display:none` / `aria-hidden` / `<details>` collapsed by default, or only inside `<img>` / PDF links.

**S10. FAQ sections and FAQ schema — mixed.**
- SE Ranking: pages with FAQ schema averaged 3.6 ChatGPT citations vs 4.2 without; a visible FAQ section 3.8 vs 4.1 (slightly negative).\[16\]
- AirOps: FAQPage pages were cited 45.6% of the time (correlation, ChatGPT).
- Machine Relations: FAQ markup or an FAQ heading appeared on 49.9% of cited vs 38.0% of uncited pages.\[6\]
- Direction: **conflicting**
- Checkable: FAQPage JSON-LD; H2 containing "FAQ" or "Frequently asked".

**S11. Content type by share of citations (all engines): listicles 21.9%, articles 16.7%, product pages 13.7%, category pages 11.25%, how-to guides 6.21%, comparison pages 2.20%, alternatives pages 0.29%.**\[31\] Within commercial-intent queries, listicles took 40.86%. 80.9% of top professional-services listicle citations were *third-party* rather than self-promotional.\[31\]
- Source: Wix Studio AI Search Lab / Peec AI (Tom Wells), "The content types most cited by LLMs", https://www.wix.com/studio/ai-search-lab/research/content-types-most-cited-by-llms (Mar 23, 2026)\[31\]
- Type: vendor study | Engines: ChatGPT, AI Mode, Perplexity | n: 75,000 answers, 1,056,727 citations\[31\]
- Direction: descriptive
- Mechanism: not stated. Intent is "more predictive than industry or model".\[31\]
- Checkable: classify page type by URL pattern, H1 pattern ("Best X", "X vs Y", "Alternatives to") and schema.

**S12. Comparison pages: low share of citations, high rate per retrieval.** Comparison pages averaged 1.87 citations per retrieval (45% above the 1.29 average) but took only 4.1% of citations.\[32\]
- Source: DeltaV Digital, https://www.deltavdigital.com/resources/reports/ai-citation-study/
- Type: agency study | Engines: ChatGPT, Perplexity, Gemini, AIO, AI Mode | n: 25,337 citations\[32\]
- Direction: helps when retrieved; the low share reflects scarcity
- Checkable: "vs" in `<title>`/H1 plus a comparison `<table>`.

**S13. Engines differ by content type.**
- ZeroClickLabs: listicles 33.8% and product pages 28.0% of citations; ChatGPT leans to product pages, AIO to listicles (46.3%).\[33\]
- Conduit (1,454 citations, 7 engines): ChatGPT took 40% of its citations from product/feature pages; Claude, Copilot and Perplexity took 50–68% from "best X" listicles.\[34\]
- Otterly: listicles were 67.6% of top-1% pages.\[22\]
- URLs: https://zeroclicklabs.ai/ai-seo-study-content-types-ai-search/ ; https://www.conduit.ai/blog/ai-search-citation-study
- Direction: descriptive; engine-specific

**S14. Logical heading hierarchy: 68.7% of ChatGPT-cited pages follow H1→H2→H3 without skipping levels.**\[27\]
- Source: AirOps "State of AI Search 2026" (secondhand) | no comparison with uncited pages\[27\]
- Direction: weak / descriptive
- Checkable: no skipped heading levels; exactly one `<h1>`.

### Category 3 — Keywords and queries

**K1. Google defines query fan-out officially.** It is "a set of concurrent, related queries generated by the model". Google's example: "how to fix a lawn full of weeds" → "best herbicides for lawns", "remove weeds without chemicals", "how to prevent weeds in lawn".\[2\]
- Source: Google guide | Type: official | Engines: AIO, AI Mode
- Mechanism: stated (RAG plus fan-out over the Search index)

**K2. Making a page for every fan-out query can violate Google's scaled-content-abuse policy and is "an ineffective long-term strategy".**\[2\]
- Source: Google guide | Type: official
- Direction: hurts if done primarily to manipulate rankings
- Checkable: many near-duplicate thin URLs targeting query variants (similar `<title>`s, low word count).

**K3. Long-tail and keyword variants are not needed for Google AI.** "You don't have to worry that you don't have enough 'long-tail' keywords… AI systems can understand synonyms."\[2\]
- Source: Google guide | Type: official
- Direction: no effect
- **Conflicts with** K4 and K5 in practice.

**K4. Ranking for fan-out queries predicts AIO citation.**
- Pages ranking for the main query plus at least one fan-out were 161% more likely to be cited than pages ranking for the main query only.\[35\]
- Of cited pages that rank: 51.2% ranked for main query plus fan-out, 29.2% for fan-outs only, 19.6% for main query only.\[36\]
- The number of fan-outs ranked correlated with citation at Spearman 0.77.\[36\]
- 67.82% of cited pages ranked top-10 for neither the main query nor any fan-out.\[36\]
- Sources: Surfer, https://surfer.ai/blog/query-fan-out/ ; Search Engine Land coverage, https://searchengineland.com/ai-overview-fan-out-rankings-boost-citation-odds-study-466426 (Dec 2025)
- Type: vendor study | Engines: AIO | n: 10,000 keywords, 33,000 Gemini-generated fan-outs, 173,902 URLs\[35\]
- Mechanism: inferred, not tested (fan-outs are simulated with Gemini, not observed from Google)
- Checkable: not on-page. Use a rank tracker across a generated fan-out set.

**K5. Focus beats exhaustive coverage for ChatGPT.** Pages covering 26–50% of fan-out subtopics outperformed pages covering 100%. Narrow pages beat "ultimate guides".\[4\]\[17\]\[18\] About 85% of retrieved pages go uncited, and about a third of cited pages appear only for fan-out queries.\[37\]\[38\]
- Source: AirOps (Apr 2026; the 26–50% and 85% figures come via secondary reporting)
- Type: vendor study | Engines: ChatGPT
- Direction: helps (focus); **tension with** K4's "cover more fan-outs"
- Checkable: number of distinct subtopic H2s vs those matching the target cluster.

**K6. Retrieval rank is the top ChatGPT signal.** Position 1 is cited 58.4% of the time vs 14.2% at position 10.\[5\] Pages cited in all 3 runs had a median retrieval rank of 2.5 vs 13.0 for never-cited pages.\[26\] Domain Authority and backlinks showed no positive correlation within retrieved pages.\[17\]\[39\]
- Source: AirOps (subagent read the full report)
- Type: vendor study | Engines: ChatGPT
- Direction: helps
- Mechanism: stated — "structure signals add 2–6pp and cannot overcome poor retrieval"\[17\]
- Checkable: not on-page.

**K7. Query intent predicts which content type gets cited better than industry or engine does.** Informational queries → articles (45.48%). Commercial → listicles (40.86%). Transactional → product pages (24.88%). Navigational/local → product + category + homepage.\[31\]
- Source: Wix / Peec AI (as S11)
- Direction: helps (match page type to intent)
- Checkable: compare page-type classification with the intent of the target query.

**K8. Microsoft: agents fan out one request into several queries ("quiet?", "indoor cat?", "price incl. shipping?", "arrives by weekend?"), so content should cover related attributes and requirements.** Bing Webmaster Tools' AI Performance report shows "grounding queries". These are grouped phrases, not users' exact prompts.\[19\]
- Source: Microsoft, Dec 9, 2026 | Type: official | Engines: Copilot / Bing, agents
- Direction: helps
- Mechanism: stated
- Checkable: product pages expose price, shipping, availability and constraints in HTML text or Offer schema.

**K9. Question-type queries trigger citations at very different rates by engine.** For question-intent queries, ChatGPT cited a source 100% of the time, AIO appeared 93% of the time, and Gemini cited 34%.\[29\]
- Source: Geekytech, 2026 | Type: practitioner study | n: 1,226 questions
- Direction: descriptive

**K10. Each engine draws on different sources, so optimising for one engine does not transfer.** AI Mode and AIO share 12% of cited pages; ChatGPT shares about 5% with either. The same question asked twice on the same day shared only 23–25% of cited pages.\[23\]
- Source: TJ Robertson (193,507 answers)
- Corroborated by Conduit: 76% of cited URLs appeared on one engine only\[34\]
- Direction: context for every finding above.

### Category 4 — Site structure (thin evidence)

**T1. Microsoft lists "clear internal linking", sitemaps and crawlability as essential foundations for AI and agent visibility.**\[19\]
- Source: Microsoft, Dec 9, 2026 | Type: official | Engines: Copilot / Bing
- Direction: helps (asserted)
- Mechanism: stated — systems "must still be able to find and access" content\[19\]
- Checkable: page has 1 or more inbound internal `‹a href>` links in body content; URL present in XML sitemap.

**T2. Google's retired "AI features and your website" page included a section on "making your content easily findable through internal links". The page was removed Dec 2, 2026 as "mostly outdated" and now redirects to the AI optimization guide.**\[1\]
- Source: Search Central changelog, as reported by ppc.land (https://ppc.land/google-drops-its-18-month-old-ai-search-help-page-as-mostly-outdated/) and iMasters\[1\]\[40\]\[41\]
- Type: official (via secondary) | Engines: AIO, AI Mode
- Direction: helps (discovery only)

**T3. Contextual two-way internal links are associated with more AIO citations.** 35% of articles that both give and receive in-text links were cited in an AI Overview vs 22% of articles with no in-text inbound links (about 1.6×), at comparable length, age and backlinks.\[42\]
- Source: UnveilSEO, https://unveilseo.com/blog/contextual-internal-linking-ai-search-visibility (2026)
- Type: practitioner study | Engines: AIO | n: 1,804 articles, 6 software blogs\[42\]
- Direction: helps (association; the authors say "not proven")\[42\]
- Mechanism: stated hypothesis — crawlers that follow only HTML links need these links to reach pages, and anchor text describes the target\[42\]
- Checkable: count of in-content inbound and outbound internal links per URL.

**T4. Pages with 4 or more internal links from topically related pages were cited at 2.7× the rate of pages with 0–1. Correlation r = 0.54 for internal links vs 0.38 for backlinks.**\[43\]
- Source: SCALEBASE, https://scalebaseagency.com/signal/internal-linking-ai-citations
- Type: agency study | Engines: AIO, ChatGPT, Perplexity | n: 1,240 pages / 34 domains\[43\]
- **Credibility flag:** I could not verify the methodology. Unusually clean thresholds that are "consistent across all platforms and industries" suggest treating this as low-confidence.

**T5. Topical coverage across a cluster is the main measured mechanism behind "topic clusters".** Surfer's fan-out data (K4) supports covering subtopics. AirOps (K5) favours focused pages linked together over one mega-page.
- Direction: indirect support for a pillar + focused-spoke structure
- **No study directly measures pillar/cluster architecture against AI citation.**

**T6. Category and hub pages are heavily cited for navigational/local (18.31%) and commercial (12.42%) intents, but rarely for informational (1.74%).**\[31\]
- Source: Wix / Peec (as S11)
- Direction: helps for those intents
- Checkable: category page has a crawlable product/item list in HTML.

**T7. Reduce duplicate content.**
- Source: Google guide | Type: official
- Direction: helps
- Mechanism: stated — "search engines might waste crawling resources"\[2\]
- Checkable: `rel=canonical` present and self-referencing; no parameter duplicates indexed.

**T8. URL structure (clean vs parameter-heavy) and site navigation: no AI-citation-specific evidence found.** Only general crawl-efficiency guidance applies. Mark as a gap.

### Category 5 — Technical AEO

**X1. Eligibility gate for Google AI features.** A page must be indexed and "eligible to be shown in Google Search with a snippet". In addition, "a site must be included in Search generative AI features in Search Console".\[2\] That Search Console control reportedly rolled out to all sites on Aug 31, 2026, according to secondary sources.\[44\]
- Source: Google guide | Type: official | Engines: AIO, AI Mode
- Direction: required
- Checkable: no `noindex`; no `nosnippet`; HTTP 200; robots.txt allows Googlebot.

**X2. Google-Extended does not control AI Overviews or AI Mode.** Google's crawler documentation says it "does not impact a site's inclusion in Google Search nor is it used as a ranking signal".\[45\] Page-level levers are `nosnippet` (stops content being used "as a direct input for AI Overviews and AI Mode"), `max-snippet:[n]` (limits input), `data-nosnippet` and `noindex`.\[46\]\[47\]
- Source: Google crawler and robots-meta docs, quoted by multiple secondary sources (e.g. https://geo.new/blog/nosnippet-ai-overviews); primary pages not fetched
- Type: official (via secondary)
- Direction: Google-Extended has no effect on AIO; `nosnippet` and `max-snippet` hurt AIO inclusion
- Checkable: `<meta name="robots">` / `X-Robots-Tag` values; robots.txt `User-agent: Google-Extended`.

**X3. Current AI crawler tokens and robots.txt behaviour.**
- OpenAI: `GPTBot` (training), `OAI-SearchBot` (ChatGPT search index), `ChatGPT-User` (user-triggered; OpenAI warns robots.txt "may not" govern it).\[48\]\[49\] OAI-AdsBot is also listed.\[50\]
- Anthropic: `ClaudeBot` (training), `Claude-SearchBot` (search indexing; blocking it "may reduce your site's visibility and accuracy in user search results"), `Claude-User` (user fetches). All honour robots.txt and Crawl-delay, and rules are per subdomain.\[48\]\[51\]\[52\]\[53\]\[54\]
- Perplexity: `PerplexityBot` (index; honours robots.txt), `Perplexity-User` ("generally ignores robots.txt rules"). Separate IP JSON files are published for each.\[55\]\[56\]
- Google: `Googlebot` (Search, including AIO/AI Mode), `Google-Extended` (Gemini training and grounding).\[57\]\[58\]
- Microsoft: `Bingbot` plus new page-level grounding preferences (X4).
- Sources: SEJ, https://www.searchenginejournal.com/anthropics-claude-bots-make-robots-txt-decisions-more-granular/568253/ ; Perplexity Crawlers doc (docs.perplexity.ai, via secondary sources)
- Type: official (via secondary)
- Checkable: parse robots.txt per token; a rule for `ClaudeBot` does not cover `Claude-SearchBot`.\[48\]\[52\]

**X4. Bing/Copilot grounding preferences (new).** Three options:
- *Allow* (default)
- *DisallowExtended* — Microsoft products only; "reduces AI visibility for content significantly"\[19\]
- *Disallow* — "completely blocks your content from any AI visibility"\[19\]

Microsoft will honour these from Feb 1, 2027. Legacy NoArchive/NoCache users must transition by Mar 1, 2027.\[19\]
- Source: Microsoft, Dec 9, 2026; Bing blog Oct 30, 2026 (https://blogs.bing.com/search/2026/10/your-content-your-choice-clearer-preferences-for-training-and-grounding/)
- Type: official | Engines: Copilot, Bing, third-party grounding APIs
- Checkable: page-level preference tag/header (the exact syntax is in the Bing post, which I did not fetch).

**X5. Microsoft's three most common crawler errors blocking AI visibility:** (1) robots.txt unintentionally blocking Bingbot, (2) CDN/firewall rules blocking the bot, (3) incorrect `noindex`.\[19\]
- Source: Microsoft, Dec 9, 2026 | Type: official
- Direction: hurts
- Checkable: fetch the page with the Bingbot / OAI-SearchBot user agent and confirm HTTP 200, not 403 or a challenge page.

**X6. Blocking in robots.txt did not reliably remove pages from ChatGPT answers.** 7.1% of ChatGPT-cited pages were blocking its search crawler when checked.\[59\]
- Source: Contentor, "What Drives AI Citations? What a 90-Day Study Found", https://usecontentor.com/en/blog/what-drives-ai-citations-study (2026; 22,315 cited pages)\[59\]
- Type: vendor study | Engines: ChatGPT
- Direction: **conflicts** with the expectation that OAI-SearchBot access is required
- Mechanism: not stated (could be third-party index data, cached data or user fetches)

**X7. Most AI crawlers do not execute JavaScript.** In Vercel's words: "OpenAI's GPTBot generated 569 million requests across Vercel's network in the past month, while Anthropic's Claude followed with 370 million." JavaScript files were 11.50% (ChatGPT) and 23.84% (Claude) of their requests, downloaded but not executed. GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, PerplexityBot, Bytespider and Meta showed no rendering. Googlebot and Applebot do render.\[60\] Microsoft Copilot was excluded from the study because it lacks a unique user agent.
- Source: Vercel with MERJ (Zecchini, Moore, Ubl, Siddle), "The rise of the AI crawler", vercel.com/blog/the-rise-of-the-ai-crawler (Dec 17, 2024). Secondary sources quote the same post: "none of the major AI crawlers currently render JavaScript."
- Type: vendor log analysis | n: hundreds of millions of fetches
- Direction: client-side-only content hurts
- Mechanism: stated (no rendering step)
- Caveat: the data is about 2 years old. A June 2026 "independent re-testing" is cited by secondary sites but I could not identify it. None of the vendor bot docs, as read by one site on Nov 16, 2026, say they render JS.\[60\]\[61\]
- Checkable: compare raw HTML (no JS) with the rendered DOM. Main content, headings and JSON-LD must be present in the server response.

**X8. JS-injected schema and hidden markup are not seen at live fetch.** In a test with one product price embedded 8 ways, no engine extracted a value that existed only in JSON-LD, hidden Microdata or hidden RDFa. Visible HTML was extracted. Gemini (4/8) was the only system that ran JS.\[62\]\[63\]
- Source: searchVIU, https://www.searchviu.com/en/schema-markup-and-ai-in-2025-what-chatgpt-claude-perplexity-gemini-really-see/ (test Oct 30, 2025)\[63\]
- Type: practitioner test | Engines: ChatGPT, Claude, Gemini, Perplexity, AI Mode | n: 1 page
- Direction: no effect for live-fetch schema-only facts
- Checkable: every key fact in JSON-LD is also present in visible text.

**X9. JS-dependent main text: pages whose main text appears only after JS (11.5% of pages) got 10.6% fewer Gemini citations within the same site. The difference was not significant for ChatGPT or Perplexity.**\[59\]
- Source: Contentor (as X6) | Type: vendor study
- Direction: hurts (Gemini only)
- **Note:** counter-intuitive, since Gemini reportedly renders JS (X8). Treat as unresolved.

**X10. Google's JavaScript position: Google "is able to process content within JavaScript as long as it isn't blocked", but JS sites are "generally more complex"; follow JS SEO best practices.**\[2\]
- Source: Google guide | Type: official | Engines: AIO, AI Mode
- Direction: neutral if done correctly. **Contrast** with X7 for non-Google engines.

**X11. Core Web Vitals are a gate, not a lever (Google AI).** Correlations with AI visibility were weak: LCP −0.12 to −0.18, CLS −0.05 to −0.09.\[64\] Good CWV gave no reliable advantage; only severe failures were associated with lower visibility.\[65\]\[66\]
- Source: Search Engine Land (SALT.agency analysis), "What 107,000 pages reveal about Core Web Vitals and AI search", https://searchengineland.com/core-web-vitals-ai-search-visibility-analysis-467456 (Jan 13, 2026)\[64\]\[67\]
- Type: practitioner study | Engines: AIO, AI Mode | n: 107,352 pages\[66\]
- Direction: no effect above thresholds; hurts at extremes
- Mechanism: hypothesised (trust and engagement)\[66\]
- Checkable: CrUX / PageSpeed LCP ≤2.5s, INP ≤200ms, CLS ≤0.1.

**X12. Speed and ChatGPT — conflicting with X11.** Pages with FCP under 0.4s averaged 6.7 ChatGPT citations vs 2.1 for FCP over 1.13s.\[15\] Very fast INP appeared on simpler, less-cited pages.\[68\]
- Source: SE Ranking, Nov 24, 2025 | Type: vendor study | Engines: ChatGPT
- Direction: helps (correlational; likely confounded with site authority)
- Further corroboration: PageSpeed Matters (May 2026) found 56.8% of AIO-cited domains (42 of 74) pass CWV vs about 40% web-wide (small n, descriptive).\[69\]
- Google says only "provide a good page experience… reducing latency".\[2\]

**X13. Schema added on its own did not move AI citations — causal null.** Pages that first added JSON-LD were compared with about 4,000 matched controls over 30 days before and after:
- AIO −4.6% (significant, but both groups were already falling, so not attributed to schema)
- AI Mode +2.4% (not significant; the raw +43% was matched by controls)
- ChatGPT +2.2% (not significant)

All schema types were pooled (Article, FAQ, Product, HowTo, Organization).\[70\]
- Source: Ahrefs (Louise Linehan, Xibeijia Guan), "We Tracked 1,885 Pages Adding Schema. AI Citations Barely Moved.", https://ahrefs.com/blog/schema-ai-citations/ (May 11, 2026; modified Nov 18, 2026)\[70\]
- Type: vendor causal study (difference-in-differences) | n: 1,885 pages\[71\]
- Direction: no effect
- Mechanism: none for an effect. Ahrefs points to the searchVIU live-fetch result.\[70\]
- Checkable: `<script type="application/ld+json">` present.
- *Extends our existing Ahrefs schema finding with exact figures.*

**X14. Correlational schema signal in ChatGPT — conflicts with X13.** JSON-LD pages were cited 38.5% of the time (n = 13,341) vs 32.0% without (n = 735,542), a +6.5 pp gap.\[5\] Rates by type: MedicalWebPage 47.0%, BreadcrumbList 46.2%, FAQPage 45.6%, Organization 44.3%, WebSite 40.6%.\[17\] **No figures for Article, Product or HowTo.**
- Source: AirOps, Apr 13, 2026 | Type: vendor study (correlational; retrieval rank not controlled) | Engines: ChatGPT
- Mechanism: speculative ("possibly because structured data helps the retrieval system parse") — **flag as inference**\[17\]
- Checkable: `@type` values in JSON-LD.
- Descriptive context: Ahrefs found AI-cited pages almost 3× more likely to have JSON-LD across 6M URLs (53% carry schema), which it reads as a site-quality proxy.\[70\] Geekytech found 82% of ChatGPT-cited pages had JSON-LD (Article 44%, BreadcrumbList 45%, FAQPage 29%).\[28\]

**X15. Google: "Structured data isn't required for generative AI search, and there's no special schema.org markup you need to add". Keep using it for rich-result eligibility.**\[2\]
- Source: Google guide | Type: official
- Direction: no effect for AI features

**X16. Microsoft/Bing: schema "helps Microsoft's LLMs understand your content".** Fabrice Canel at SMX Munich, as paraphrased by David Mihm.\[72\] Krishna Madhavan's Oct 2025 post says JSON-LD labels content "as a product, review, FAQ, or event… that machines can interpret with confidence".\[73\]\[74\]
- Sources: Search Engine Land, https://searchengineland.com/microsoft-bing-copilot-use-schema-for-its-llms-453455 (Mar 20, 2025); Microsoft Oct 8, 2025\[72\]
- Type: official (paraphrase plus blog) | Engines: Copilot / Bing
- Direction: helps understanding (not quantified)
- **Conflicts with** X13 and X15 for Google and ChatGPT.

**X17. llms.txt — Google ignores it.** "Google Search itself doesn't use them… will neither harm nor help."\[2\]
- Source: Google guide | Type: official
- Direction: no effect.

**X18. llms.txt — newer log and correlation data (all null).**
- SE Ranking (Nov 2025): about 300,000 domains, 10.13% adoption. Having the file showed no correlation with AI citations, and removing the variable *improved* model accuracy.\[75\]
- Ahrefs (Louise Linehan & Xibeijia Guan), "We Analyzed 137K Sites: 97% of llms.txt Files Never Get Read" (Jun 15, 2026): 28% of 137,210 domains (about 38,000) publish a valid file. 97% got zero requests in May 2026. AI retrieval bots sent 1.1% of the requests that did arrive. Adoption is up 8.8× year over year, and Claude Code out-fetched AI retrieval bots.
- Otterly (Feb 5, 2026): 84 of 62,100+ AI bot visits over 90 days requested llms.txt.\[76\]
- DEJAN (Aug 15, 2026): Google, Anthropic and OpenAI crawlers fetched llms.txt 4 times vs robots.txt 1,150 times.\[76\]
- EZY (Jul 27, 2026; 83 sites): OpenAI fetched llms.txt 7 times vs robots.txt 3,990 times.\[76\]
- Compilation: https://aivisibilitynerd.com/guides/llms-txt-adoption-studies/
- Direction: no effect (independent sources agree)
- Checkable: `/llms.txt` returns 200 with an H1.

**X19. llms.txt specification details (for the checklist's "if you publish one" item).**
- Author and dates: Jeremy Howard (Answer.AI), proposed Sep 3, 2024. Current version v2.1 (Nov 2026); v2 was Aug 2026.\[77\]\[78\]
- **Required:** only an H1 with the project or site name.\[77\]
- Optional elements:
  - a blockquote summary
  - a `Base URL:` line (new)
  - markdown blocks (H1 and H2 are reserved)
  - H2-delimited sections, each with an optional summary and a list of `[name](url): notes` links\[77\]
- Location: the file may sit at the root or any subpath; the most specific file wins.\[77\]
- Pages should offer `.md` versions (`index.md` for directory URLs). New `rel="alternate" type="text/markdown"` and `rel="describedby"` link relations.\[77\]
- **The "Optional" section convention was dropped in v2.1.**\[78\]
- **`llms-full.txt` is not part of the spec.** It is a separate platform convention.\[79\]\[80\]
- Source: https://llmstxt.org/ (read by the subagent) | Type: specification

**X20. Semantic HTML: "not required to have perfectly semantic HTML… it's generally a good idea"; it helps screen readers and agents.** Browser agents inspect "the DOM structure, and… the accessibility tree".\[2\]
- Source: Google guide | Type: official
- Direction: mild help (accessibility and agents), no stated citation effect
- Checkable: `<main>`, `<article>`, `<nav>`, correct heading order, labelled form controls.

**X21. Freshness signalling via IndexNow.** "Accurate and up to date content is important for inclusion and citation in AI-generated answers. IndexNow helps keep information fresh across search and AI experiences."\[21\] It "doesn't guarantee an immediate recrawl or updated AI response".\[19\]
- Sources: Bing Webmaster Blog, Feb 10, 2026 (secondhand quote); Microsoft Dec 9, 2026 (primary); Canel at SMX Munich 2025\[72\]
- Type: official | Engines: Bing / Copilot
- Direction: helps (Bing only; Google does not support IndexNow)
- Checkable: IndexNow key file at root.

**X22. Make key information available "in clear, accessible HTML rather than relying exclusively on images, PDFs, or content that requires complex rendering".**\[19\]
- Source: Microsoft, Dec 9, 2026 | Type: official
- Direction: helps
- Mechanism: stated (token efficiency and latency in grounding)\[19\]
- Checkable: main content is text in HTML.

---

## Recommendations for catalogue v1
1. **Split every reason by engine.** Google's official null list (llms.txt, chunking, special schema, long-tail variants) should be marked "no effect — Google AIO/AI Mode". ChatGPT correlations (JSON-LD +6.5 pp, 120–180-word sections, FCP) should be marked "correlational — ChatGPT".
2. **Promote these to "well-evidenced":** query-matched headings (S1), retrieval/ranking eligibility (X1, K6), fan-out coverage (K4), freshness for non-Google engines (W3–W5), server-rendered main content (X7), and no hidden or tabbed answers (S9).
3. **Mark as "conflicting":** page length (W10), question headings (S2), FAQ schema (S10), chunking (S4 vs S6), schema (X13 vs X14/X16), speed (X11 vs X12), and freshness in AIO (W3).
4. **Mark as "no demonstrated effect":** llms.txt (X17–X18), schema added on its own (X13), CWV beyond passing (X11), Google-Extended for AIO (X2).
5. **Downgrade low-confidence vendor claims** (SCALEBASE T4, single-page tests, 21-site SIGI) to "anecdotal" until replicated.

## Caveats

**Sources I could not verify or access directly (findings used secondhand):**
- Vercel/MERJ "The rise of the AI crawler" (Dec 17, 2024) — now verified at vercel.com/blog/the-rise-of-the-ai-crawler (569M GPTBot and 370M Claude requests in a month; Copilot excluded because it lacks a unique user agent). The "June 2026 independent re-test" is unidentified.
- OpenAI, Anthropic and Perplexity crawler documentation pages — via SEJ and secondary summaries; not fetched.
- Google's crawler and robots-meta documentation (Google-Extended, nosnippet, max-snippet wording) — via secondary quotes.
- Ahrefs llms.txt study (Jun 15, 2026) and short-vs-long AIO study (174,048 pages) — secondhand only. The "question headings 18% vs 8.9%" figure appears in Ahrefs' "How to Rank on ChatGPT" (Mar 13, 2026), but it summarizes Kevin Indig's 1.2M-citation ChatGPT analysis and is not Ahrefs' own data.
- AirOps figures on 26–50% fan-out coverage, 3-table comparison pages (+25.7%), list sections, 11–14 words per sentence, the 68.7% heading-hierarchy figure, and "85% of retrieved pages uncited" — secondary summaries. The main AirOps figures (58.4%, 30→41%, 38.5% vs 32.0%) were verified.
- SE Ranking freshness (6.0 vs 3.6), data-point (5.4 vs 2.8) and expert-quote (4.1 vs 2.4), and FAQ-schema figures — consistently attributed to the Nov 24, 2025 study by multiple secondary write-ups; the SE Ranking primary was not fetched for these. The 120–180-word section, FCP and llms.txt findings were confirmed on SE Ranking's own page snippet.
- Bing Webmaster Blog posts (Feb 10, 2026 on IndexNow; Oct 30, 2026 grounding syntax; a reported Nov 2025 Canel/Madhavan post) — not fetched.
- Search Atlas schema study (Dec 2025) — not fetched.
- Several cited "studies" (SCALEBASE, SIGI, Kojable, Contentor, Geekytech) come from small vendors with limited methodology disclosure. Many web pages repeating these numbers appear to be AI-generated aggregations.

**Categories where evidence is thin:**
- **Site structure (Cat. 4):** no study ties URL structure, navigation or pillar architecture to AI citation. Internal-link evidence comes from two small vendor studies plus official "foundation" statements.
- **Readability and tone (Cat. 1):** no study measures Flesch-Kincaid or tone of *source pages* against AI citation. Only a secondhand sentence-length correlation exists.
- **Title/headline formulas:** beyond Microsoft's "titles should summarize the content" and heading-to-query match, no measured data.
- **Schema by type (Article, Product, HowTo):** no type-isolated causal test exists. AirOps gives correlations only for BreadcrumbList, Organization, FAQPage, WebSite and MedicalWebPage, and only for ChatGPT.
- **Perplexity and Copilot specifically:** almost all quantitative studies cover ChatGPT and Google. Copilot evidence is mainly official guidance without numbers.
- **Canonical tags, XML sitemaps, meta descriptions:** official "foundation" statements only. No AI-citation measurements.
- Citation sets are volatile. Only 23–25% of cited pages repeat for the same question on the same day (TJ Robertson), and the cited set drifts substantially within two weeks (Contentor).\[23\]\[59\] Small studies are therefore especially noisy.

## Sources

1. [Google drops its 18-month-old AI search help page as "mostly outdated"](https://ppc.land/google-drops-its-18-month-old-ai-search-help-page-as-mostly-outdated/)
2. <https://developers.google.com/search/docs/fundamentals/ai-optimization-guide.md.txt>
3. [New Data Reveals The Top 20 Factors Influencing ChatGPT Citations](https://www.searchenginejournal.com/new-data-top-factors-influencing-chatgpt-citations/561954/)
4. [New Study Correlates LLM Ranking Heavily With SERP Ranking. Is AEO Just SEO?](https://freeagency.ai/aeo-vs-seo/)
5. [AI Citation Optimization: What Gets Pages Cited (2026 Data)](https://kollavo.com/blog/ai-citation-optimization)
6. [Answer-First Content and AI Citations: The Research](https://authoritytech.io/blog/answer-first-content-ai-citations-2026)
7. [Structural Correlates of AI Citation: An Observational Analysis of 22 On-Page Metrics — SIGI](https://generativeintelligence.institute/publications/SIGI-2026-037/)
8. [The conference for marketers ready to win in 2026](https://ahrefs.com/blog/do-ai-assistants-prefer-to-cite-fresh-content)
9. [What Actually Earns AI Citations in 2026 (Five Studies, One Playbook)](https://grow.contact/blog/what-actually-earns-ai-citations-2026)
10. [Does Content Freshness Matter for AI Citations?](https://zitondigital.com/blog/content-freshness-ai-citations/)
11. [AI engines cite content 25.7% fresher than Google, and faking a publish date doesn't fool them for long](https://vizibleai.com/en/blog/content-freshness-ai-citations)
12. [Does content freshness affect whether AI assistants cite your pages?](https://blankspace.so/blog/does-content-freshness-affect-ai-citations/)
13. [Content Freshness in AI Search: What Updates Really Do](https://www.airanklab.com/blog/content-freshness-ai-citations)
14. [ChatGPT SEO: How ChatGPT Chooses Its Sources](https://detekia.fr/en/blog/comment-chatgpt-choisit-ses-sources)
15. [How to Optimize for ChatGPT: Skip LLMs.txt, Earn Trust on Quora & Reddit](https://seranking.com/blog/how-to-optimize-for-chatgpt/)
16. [Do FAQ sections help AI citations: most numbers you meet measure the markup, not the section](https://liamvi.com/blog/do-faq-sections-help-ai-citations)
17. [The Fan-Out Effect: What Happens Between Query and Citation](https://www.airops.com/report/the-fan-out-effect-what-happens-between-a-query-and-a-citation)
18. [ChatGPT citations reward ranking and precision over length: Study](https://searchengineland.com/chatgpt-citations-ranking-precision-length-study-474538)
19. [GEO in 2026: What's changed and what works](https://about.ads.microsoft.com/en/blog/post/december-2026/geo-in-2026-whats-changed-what-still-works)
20. [Optimizing Your Content for Inclusion in AI Search Answers](https://about.ads.microsoft.com/en/blog/post/october-2025/optimizing-your-content-for-inclusion-in-ai-search-answers)
21. [How to Optimize for Microsoft Copilot (2026 Guide)](https://www.ayrank.com/blog/optimize-for-microsoft-copilot)
22. [What the top 1% of pages cited in AI search have in common](https://otterly.ai/blog/what-top-1-percent-pages-cited-ai-search-have-in-common/)
23. [2026 AI Citation Study: What ChatGPT and Google's AI Cite](https://tjrobertson.com/ai-citation-study/)
24. [How to optimize your brand for Microsoft Copilot: a step-by-step guide for 2026](https://www.cognizo.ai/blog/how-to-optimize-your-brand-for-copilot)
25. [How To Get Cited In Bing AI Search/MS Copilot \[A 2026 Guide\]](https://www.seriesxmarketing.com/blog/rank-in-bing-ai-search/)
26. [The Fan-Out Effect: What Happens Between Query and Citation](https://www.airops.com/research/the-fan-out-effect-what-happens-between-a-query-and-a-citation)
27. [What Structural Changes Help Content Get Cited by AI](https://machinerelations.ai/research/content-structure-ai-citation-rates-2026)
28. [AI Citation Study](https://www.geekytech.co.uk/resources-tools/ai-citation-study-2026/)
29. [A I C i t a t i o n S t u d y We Asked AI 1,226 Questions.](https://www.geekytech.co.uk/wp-content/uploads/2026/08/AI_Citation_Study_-_We_asked_AI_1226_questions_linked.pdf)
30. [What Do AI-Cited Pages Look Like? Freshness, Length, Structure and Schema](https://kojable.com/resources/research/characteristics-of-ai-cited-pages.html)
31. [The content types most cited by LLMs](https://www.wix.com/studio/ai-search-lab/research/content-types-most-cited-by-llms)
32. [AI search citations study: what 25,000+ citations reveal](https://www.deltavdigital.com/resources/reports/ai-citation-study/)
33. [AI SEO Study: What Types of Content Appear in AI Search in 2026?](https://zeroclicklabs.ai/ai-seo-study-content-types-ai-search/)
34. [What 1,454 AI Citations Across 7 Engines Show](https://www.conduit.ai/blog/ai-search-citation-study)
35. [Query Fan Out in AI Mode: How It Works](https://josephtimpson.com/insights/query-fan-out-ai-mode)
36. [Query Fan-Out: What It Is, How It Works, and How to Optimize for It](https://surfer.ai/blog/query-fan-out/)
37. [Why 85% of Pages ChatGPT Retrieves Are Never Cited: A Data-Driven Analysis of Retrieval, Fan-out Queries, and Google SERPs](https://almcorp.com/chatgpt-retrieval-fanout-google-serps-citations/)
38. [Get Cited by ChatGPT: 2026 Content Strategy SEO Guide](https://www.volanea.com/blog/how-to-get-cited-by-chatgpt)
39. [How to Build an FAQ Strategy That Ranks in AI Search Answers - Nadernejad Media](https://nadernejadmedia.com/how-to-build-an-faq-strategy-that-ranks-in-ai-search-answers/)
40. [Google's 5 Tips to Be Heard in AI Search](https://www.relevantaudience.com/geo/google-how-to-be-heard-ai-search-conversation/)
41. [AI Overviews: Google clarifies real tech requirement](https://imasters.com/seo/google-ai-overviews-no-exclusive-structured-data-markup)
42. [Why Internal Linking Matters More in AI Search](https://unveilseo.com/blog/contextual-internal-linking-ai-search-visibility)
43. [Internal Linking for AI Citations: What the Data Shows](https://scalebaseagency.com/signal/internal-linking-ai-citations)
44. [Google-Extended: What Blocking It Does and Does Not Do](https://www.bloggersideas.com/google-extended/)
45. [How to Show Up in Google AI Overviews (Google's Rules)](https://aeograder.org/blog/rank-in-google-ai-overviews)
46. [AI Overviews: The Four Controls Google Has](https://techloghub.com/blog/ai-overviews-snippet-controls)
47. [Google AI Overviews and AI Mode explained - Ampere](https://ampere.app/resources/google-ai-overviews-and-ai-mode)
48. [Anthropic’s Claude Bots Make Robots.txt Decisions More Granular](https://www.searchenginejournal.com/anthropics-claude-bots-make-robots-txt-decisions-more-granular/568253/)
49. [ClaudeBot, Claude-SearchBot, Claude-User robots.txt: Official Rules](https://byfaro.ai/blog/oai-searchbot-claude-searchbot-claude-user)
50. [Do AI Crawlers Render JavaScript? GPTBot vs Claude](https://vizibleai.com/en/blog/do-ai-crawlers-render-javascript)
51. [ClaudeBot vs Claude-SearchBot vs Claude-User: Every Anthropic Crawler Explained](https://pritamr.substack.com/p/claudebot-user-agent)
52. [ClaudeBot, Claude-SearchBot, Claude-User: Which One to Block (and What Blocking Costs You) - DEV Community](https://dev.to/furqank729/claudebot-claude-searchbot-claude-user-which-one-to-block-and-what-blocking-costs-you-4kgn)
53. [What Is ClaudeBot? Anthropic's 3 Crawlers, and Which One You Can Safely Block (2026 Data) - SEOmator](https://seomator.com/blog/what-is-claudebot)
54. [ClaudeBot: What Anthropic's Crawlers Do and How to Control Them](https://www.bloggersideas.com/claudebot/)
55. [Perplexity's Crawlers: PerplexityBot, Perplexity-User, and the Stealth-Crawling Controversy](https://primores.org/blog/perplexity-crawlers/)
56. [Perplexity-User: User Agent, IP Ranges, robots.txt](https://www.proxies.sx/crawlers/perplexity-user)
57. [What Is Google-Extended (and What It Doesn't Block)?](https://pritamr.substack.com/p/google-extended)
58. [Google-Extended: What Blocking It Really Controls](https://myseoexperts.com/google-extended-explained/)
59. [What Drives AI Citations? What a 90-Day Study Found](https://usecontentor.com/en/blog/what-drives-ai-citations-study)
60. [Do AI crawlers render JavaScript? What it means for your site](https://www.postbing.com/blog/javascript-rendering-and-ai-crawlers)
61. [AI Crawlers JavaScript Study: Vercel's Findings Explained](https://aivisibilitytrackingtool.com/research/vercel-ai-crawler-javascript-study)
62. [Should you bother with schema markup for AI search?](https://www.danielkcheung.com/musings/schema-ai-citations-evidence-review)
63. [Schema Markup for AI Search: What Works, With a Test](https://pagelens.ai/blog/schema-markup-for-ai-search)
64. [Core Web Vitals - Baseline Labs wiki](https://baselinelabs.ai/wiki/core-web-vitals)
65. [Core Web Vitals and AI Search in 2026: A Gate, Not a Signal](https://pixis.ai/blog/core-web-vitals-and-ai-search-in-2026-a-gate-not-a-signal/)
66. [What 107,000 pages reveal about Core Web Vitals and AI search](https://searchengineland.com/core-web-vitals-ai-search-visibility-analysis-467456)
67. [AI Overviews and Your Organic Volume](https://ai-overview.homemadepasta.com/)
68. [Want To Rank Better In ChatGPT? Data Shows Sites With Strong Authority And Depth Earn Most Citations](https://www.digitalinformationworld.com/2025/11/how-chatgpt-decides-what-to-cite-new.html)
69. [Do AI Overviews Cite Faster Sites? 56.8% Pass CWV](https://www.pagespeedmatters.com/resources/data-studies/ai-overview-citation-speed)
70. [We Tracked 1,885 Pages Adding Schema. AI Citations Barely Moved.](https://ahrefs.com/blog/schema-ai-citations/)
71. [Does JSON-LD help AI citations? What a 1,885-page experiment found](https://demandfieldnotes.com/content/json-ld-effect-on-ai-citations)
72. [Microsoft Bing/Copilot use schema for its LLMs](https://searchengineland.com/microsoft-bing-copilot-use-schema-for-its-llms-453455)
73. [Straight From the (AI) Source: Is AEO/GEO different than SEO? Google, Microsoft, and others explain how to be visible in AI search \[Quotes, videos, articles, and more\]](https://www.gsqi.com/marketing-blog/straight-from-the-ai-source-is-aeo-geo-different-than-seo/)
74. [How to Optimize for Bing Copilot Answers (2026)](https://www.verlua.com/blog/bing-copilot-optimization-guide)
75. [Does llms.txt Work? What Google and 2026 Log Data Show](https://jasperank.ai/blog/does-llms-txt-work/)
76. [llms.txt adoption: 24 studies compared (2026)](https://aivisibilitynerd.com/guides/llms-txt-adoption-studies/)
77. [The /llms.txt file, v2.1 - llms-txt](https://llmstxt.org/)
78. [Changes - llms-txt](https://llmstxt.org/changes.html)
79. [llms.txt: what it is, who reads it, and does it help?](https://anry.io/blog/llms-txt)
80. [What Is llms.txt? The Spec, Examples and Evidence — INITE](https://inite.ai/en/blog/is-llms-txt-dead-2026)
