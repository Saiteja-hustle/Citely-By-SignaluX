"""checks_v1.py - step 5: the "Check on page" tests, one function per reason.

Each function takes the page structure dict that fetch_structure.py saves
(data/structure/<hash>.json) plus a small context dict, and returns:

    {"status": ..., "value": ..., "note": "..."}

status is one of:
  pass       the test in the rule passed
  fail       the test in the rule failed (the thing is absent or out of range)
  info       the rule only asks us to measure; value holds the number(s)
  na         the rule only applies to some page types, and this isn't one
  unknown    we do not hold the data this check needs (never guessed)
  needs_llm  a judgment check, run in step 6
  no_check   nothing to test on a page

The tests come word for word from the "Rule (exact test)" column of the
Checkers v1 sheet, saved in source-of-truth/labels-v1.json. Where a check
needs data fetch_structure.py does not extract, it says so in `note`
instead of guessing.

ctx keys: query (the target keyword, optional), now (datetime, optional).
"""
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

# --------------------------------------------------------------------- helpers

WORD_RE = re.compile(r"[\w'’-]+")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")
MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
DATE_PATTERNS = [
    (re.compile(r"\d{4}-\d{2}-\d{2}"), "%Y-%m-%d"),
    (re.compile(rf"(?:{MONTHS})[a-z]*\.?\s+\d{{1,2}},?\s+\d{{4}}", re.I), None),
    (re.compile(rf"\d{{1,2}}\s+(?:{MONTHS})[a-z]*\.?,?\s+\d{{4}}", re.I), None),
]
STOP = {"a", "an", "the", "for", "to", "of", "in", "on", "and", "or", "best", "top", "vs", "versus",
        "alternative", "alternatives", "cheaper", "cheap", "free", "mac", "app", "apps", "tool", "tools"}


def ok(value=None, note=""):
    return {"status": "pass", "value": value, "note": note}


def bad(value=None, note=""):
    return {"status": "fail", "value": value, "note": note}


def info(value=None, note=""):
    return {"status": "info", "value": value, "note": note}


def na(note):
    return {"status": "na", "value": None, "note": note}


def unknown(note):
    return {"status": "unknown", "value": None, "note": note}


def words(text):
    return len(WORD_RE.findall(text or ""))


def sentences(text):
    return [s for s in SENT_SPLIT.split((text or "").replace("\n", " ")) if words(s) >= 3]


def parse_dt(x):
    """Best-effort date -> aware datetime (UTC). None if it is not a date."""
    if not x:
        return None
    x = str(x).strip()
    try:
        d = datetime.fromisoformat(x.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:
        d = parsedate_to_datetime(x)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    for rx, fmt in DATE_PATTERNS:
        m = rx.search(x)
        if not m:
            continue
        frag = m.group(0).replace(",", "").replace(".", "")
        for f in ([fmt] if fmt else ["%b %d %Y", "%B %d %Y", "%d %b %Y", "%d %B %Y"]):
            try:
                return datetime.strptime(frag, f).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        if not fmt:
            frag = re.sub(r"(?i)sept", "Sep", frag)
            for f in ["%b %d %Y", "%d %b %Y"]:
                try:
                    return datetime.strptime(frag, f).replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
    return None


def age_days(dt, ctx):
    return (ctx["now"] - dt).days


def main_words(s):
    wc = s["word_count"]
    return wc.get("main_trafilatura") or wc.get("main_dom") or 0


def visible_dates(s, kind):
    """visible_text_dates entries that say updated/modified (kind='modified') or published."""
    out = []
    for v in s["dates"].get("visible_text_dates") or []:
        low = v.lower()
        is_pub = low.startswith("published")
        if (kind == "published") == is_pub and not low.startswith("checked"):
            out.append(v)
    return out


def published_candidates(s):
    d = s["dates"]
    c = [("datePublished (JSON-LD)", d.get("datePublished_jsonld")),
         ("article:published_time (meta)", d.get("meta_published"))]
    c += [("visible text", v) for v in visible_dates(s, "published")]
    return [(n, v, parse_dt(v)) for n, v in c if v and parse_dt(v)]


def modified_candidates(s):
    d = s["dates"]
    c = [("dateModified (JSON-LD)", d.get("dateModified_jsonld")),
         ("article:modified_time (meta)", d.get("meta_modified"))]
    c += [("visible text", v) for v in visible_dates(s, "modified")]
    return [(n, v, parse_dt(v)) for n, v in c if v and parse_dt(v)]


def is_product_page(s):
    types = set(s["schema"]["types"])
    path = urlparse(s["url"]).path.lower()
    return bool(types & {"Product", "SoftwareApplication", "Offer", "MobileApplication"}) or "pricing" in path


def h2_h3(s):
    return [h for h in s["headings"] if h["level"] in (2, 3)]


def per_1000(n, s):
    w = words(s.get("text", "")) or main_words(s)
    return round(n * 1000 / w, 1) if w else None


def page_type(s):
    path = urlparse(s["url"]).path.lower().rstrip("/")
    head = ((s["h1"][0] if s["h1"] else "") or s.get("title") or "").lower()
    if "pricing" in path or re.search(r"\bpricing\b", head):
        return "pricing"
    if "alternative" in head or "alternative" in path:
        return "alternatives"
    if re.search(r"\bvs\.?\b|versus", head) or re.search(r"-vs-", path):
        return "comparison"
    if re.match(r"(the )?(\d+ )?(best|top)\b", head) or re.search(r"\b(best|top) \d+", head):
        return "listicle"
    if re.search(r"\bhow to\b", head):
        return "how-to"
    if path == "":
        return "homepage"
    return "other"


# ---------------------------------------------------------------------- checks

def r001(s, ctx):
    t = s.get("text", "")
    fp = len(re.findall(r"\b(we tested|i tested|in our tests?|we measured|i measured|we compared|we ran|i ran|our testing)\b", t, re.I))
    return info({"first_person_phrases": fp, "tables": s["tables"]["count"], "images_unique_filenames": "not extracted"},
                "Counts only. Image filenames are not extracted by fetch_structure.py yet.")


def r002(s, ctx):
    d = s["dates"]
    found = []
    if visible_dates(s, "modified"):
        found.append("visible updated date")
    if d.get("dateModified_jsonld"):
        found.append("dateModified in JSON-LD")
    if d.get("meta_modified"):
        found.append("meta modified time")
    if d.get("last_modified_header"):
        found.append("Last-Modified header")
    return ok(found) if found else bad([], "none of the four found in the raw HTML or headers")


def r003(s, ctx):
    d = s["dates"]
    out = {}
    for name, key in [("datePublished", "datePublished_jsonld"), ("dateModified", "dateModified_jsonld"),
                      ("meta_published", "meta_published"), ("meta_modified", "meta_modified"),
                      ("last_modified_header", "last_modified_header")]:
        dt = parse_dt(d.get(key))
        if dt:
            out[name] = {"date": dt.date().isoformat(), "age_days": age_days(dt, ctx)}
    for v in (d.get("visible_text_dates") or [])[:3]:
        dt = parse_dt(v)
        if dt:
            out["visible: " + v[:40]] = {"date": dt.date().isoformat(), "age_days": age_days(dt, ctx)}
    return info(out, "Fact only, not scored.") if out else info({}, "No date found on the page or in headers.")


def r004(s, ctx):
    c = modified_candidates(s)
    if not c:
        hdr = parse_dt(s["dates"].get("last_modified_header"))
        extra = f" A Last-Modified header exists ({age_days(hdr, ctx)} days old) but this rule does not count it." if hdr else ""
        return bad(None, "No dateModified or visible updated date found." + extra)
    n, v, dt = c[0]
    a = age_days(dt, ctx)
    return (ok if a < 90 else bad)({"source": n, "date": dt.date().isoformat(), "age_days": a}, "Pass if under 90 days.")


def r005(s, ctx):
    c = published_candidates(s)
    if not c:
        return bad(None, "No datePublished or visible published date found.")
    n, v, dt = c[0]
    a = age_days(dt, ctx)
    return (ok if 30 <= a <= 89 else bad)({"source": n, "date": dt.date().isoformat(), "age_days": a}, "Pass if 30-89 days old.")


def r006(s, ctx):
    if not is_product_page(s):
        return na("Only for product/pricing pages; this page has no Product/Offer schema and no pricing in the URL.")
    return unknown("Product/pricing page, but Offer price values are not extracted by fetch_structure.py yet.")


def r007(s, ctx):
    t = s.get("text", "")
    n = len(re.findall(r"\b\d[\d,.]*%?", t))
    return info({"numeric_tokens_per_1000_words": per_1000(n, s), "blockquotes_with_name": "not extracted"},
                "Numeric density only. Blockquotes are not extracted yet.")


def r009(s, ctx):
    h2 = [h for h in s["headings"] if h["level"] == 2 and h["first_para_words"]]
    if not h2:
        return na("No H2 with a paragraph under it.")
    short = sum(1 for h in h2 if h["first_para_words"] <= 40)
    return (ok if short / len(h2) > 0.5 else bad)({"h2_with_first_para_40_or_fewer": f"{short} of {len(h2)}"}, "Pass if most H2s open with 40 words or fewer.")


def r010(s, ctx):
    n = main_words(s)
    return (bad if n > 5000 else info)(n, "Flag only if over 5,000 words; otherwise context.")


def r012(s, ctx):
    q = ctx.get("query")
    if not q:
        return unknown("Needs the target query (--query or the eval keyword).")
    heads = [h for h in s["headings"] if h["level"] == 1] or [h for h in s["headings"] if h["level"] == 2]
    if not heads or not heads[0]["first_para"]:
        return bad(None, "No paragraph found under the H1 / first H2.")
    first = (SENT_SPLIT.split(heads[0]["first_para"]) or [""])[0]
    toks = [w for w in WORD_RE.findall(q.lower()) if w not in STOP]
    hit = [w for w in toks if w in first.lower()]
    return (ok if hit else bad)({"sentence": first[:160], "query_words_checked": toks, "found": hit},
                                "Literal word overlap with the query (generic words like best/alternative ignored).")


def r013(s, ctx):
    ss = sentences(s.get("text", ""))
    if not ss:
        return info(None, "No sentences found.")
    return info({"mean_words_per_sentence": round(sum(words(x) for x in ss) / len(ss), 1), "sentences": len(ss)})


def r014(s, ctx):
    return unknown("Needs footer text and the Organization JSON-LD name; fetch_structure.py keeps neither.")


def r016(s, ctx):
    a = s["author"]
    found = {k: v for k, v in [("jsonld_author", a.get("jsonld_author")), ("person_schema", a.get("has_person_schema")),
                               ("byline", a.get("byline_text")), ("meta_author", a.get("meta_author"))] if v}
    return ok(found) if found else bad({}, "No author name in JSON-LD, byline or meta.")


def r017(s, ctx):
    return unknown("Needs per-sentence link positions and named quotes; the saved text has no links.")


def r019(s, ctx):
    return na("Only for YMYL pages. No YMYL detector yet; the eval pages are software, not health/finance.")


def r021(s, ctx):
    t = (s.get("text") or "").lower()
    n = sum(len(re.findall(p, t)) for p in [r"\bit depends\b", r"\bmany factors\b", r"\bmay\b", r"\bmight\b", r"\bcould\b"])
    return info({"hedge_phrases": n, "per_1000_words": per_1000(n, s)}, "Counted: it depends, many factors, may, might, could.")


def r023(s, ctx):
    hs = h2_h3(s)
    if not hs:
        return info(None, "No H2/H3 headings.")
    q = sum(1 for h in hs if h["text"].rstrip().endswith("?") or re.match(r"(how|what|why|when)\b", h["text"].strip(), re.I))
    return info({"question_style": f"{q} of {len(hs)}", "share": round(q / len(hs), 2)})


def r024(s, ctx):
    return info(s["h2_count"])


def r025(s, ctx):
    hs = [h for h in h2_h3(s)]
    if not hs:
        return info(None, "No H2/H3 headings.")
    n = sum(1 for h in hs if 120 <= h["section_words"] <= 180)
    return info({"sections_120_to_180_words": f"{n} of {len(hs)}", "share": round(n / len(hs), 2)})


def r026(s, ctx):
    hs = [h for h in h2_h3(s) if h["first_para_words"]]
    if not hs:
        return info(None, "No headings with a paragraph.")
    n = sum(1 for h in hs if 40 <= h["first_para_words"] <= 80)
    return info({"first_para_40_to_80_words": f"{n} of {len(hs)}", "share": round(n / len(hs), 2)})


def r028(s, ctx):
    n = s["tables"]["with_th"]
    return (ok if n else bad)({"tables_with_header_cells": n, "tables": s["tables"]["count"]})


def r029(s, ctx):
    return info(s["lists"], "ul / ol / li counts in main content.")


def r031(s, ctx):
    which = []
    if s["faq"]["faqpage_jsonld"]:
        which.append("FAQPage JSON-LD")
    if any(re.search(r"\bfaq\b|frequently asked", h["text"], re.I) for h in s["headings"] if h["level"] == 2):
        which.append("H2 with FAQ / Frequently Asked")
    return ok(which) if which else bad([], "No FAQPage JSON-LD and no FAQ H2.")


def r032(s, ctx):
    return info(page_type(s), "Classified from URL and H1/title patterns.")


def r033(s, ctx):
    head = " ".join(s["h1"] + [s.get("title") or ""]).lower()
    if not re.search(r"\bvs\.?\b|versus", head):
        return na("Not a comparison page ('vs' is not in the title or H1).")
    return (ok if s["tables"]["count"] else bad)({"tables": s["tables"]["count"]}, "Comparison page: needs a comparison table.")


def r035(s, ctx):
    problems = []
    if s["h1_count"] != 1:
        problems.append(f"{s['h1_count']} H1s")
    if s["heading_levels_skipped"]:
        problems.append("skipped heading level")
    return (bad if problems else ok)({"h1_count": s["h1_count"], "levels_skipped": s["heading_levels_skipped"]}, "; ".join(problems))


def r036(s, ctx):
    hs = [h for h in s["headings"] if h["level"] == 2 and h["first_para_words"]]
    if not hs:
        return info(None, "No H2 with a paragraph.")
    n = sum(1 for h in hs if 40 <= h["first_para_words"] <= 300)
    return info({"opening_40_to_300_words": f"{n} of {len(hs)}", "share": round(n / len(hs), 2)})


def r044(s, ctx):
    q = ctx.get("query")
    if not q:
        return unknown("Needs the target query.")
    ql = q.lower()
    t = page_type(s)
    if re.search(r"\b(best|alternatives?|vs|versus|top|cheaper|pricing)\b", ql):
        return (ok if t in ("listicle", "alternatives", "comparison") else bad)(
            {"query_intent": "commercial", "page_type": t}, "Commercial query: listicle, alternatives or comparison page matches.")
    return info({"query_intent": "other", "page_type": t}, "Rule only defines the commercial case.")


def r045(s, ctx):
    if not is_product_page(s):
        return na("Only for product pages.")
    t = (s.get("text") or "").lower()
    present = {k: bool(re.search(p, t)) for k, p in [("price", r"[$€£₹]\s?\d|\bper (month|year)\b|/mo\b"),
                                                       ("shipping_or_delivery", r"shipping|delivery"),
                                                       ("availability", r"in stock|available|availability"),
                                                       ("constraints", r"\blimit|requires|minimum|only on\b")]}
    return info(present, "Keyword presence in the page text only; Offer schema is not read.")


def r055(s, ctx):
    return na("Only for category pages. No category-page detector yet.")


def r056(s, ctx):
    return (ok if s["canonical"] and s["canonical_is_self"] else bad)({"canonical": s["canonical"], "is_self": s["canonical_is_self"]})


def r059(s, ctx):
    n = s["links"]["internal_body"]
    return (ok if 3 <= n <= 5 else bad)(n, "Body links to the same domain; pass if 3-5.")


def r069(s, ctx):
    n = main_words(s)
    return (ok if n >= 100 else bad)(n, "Words of main text in the raw HTML; pass at 100+ (the page was parsed without running JS).")


def r073(s, ctx):
    n = s["schema"]["jsonld_blocks"]
    return (ok if n else bad)({"jsonld_blocks": n}, "Noted only: a controlled test showed no citation lift from adding schema.")


def r074(s, ctx):
    return info(s["schema"]["types"], "JSON-LD @type values. Correlational only.")


def r076(s, ctx):
    t = s["schema"]["types"]
    return (ok if t else bad)({"types": t, "parse_errors": s["schema"]["parse_errors"]})


def r080(s, ctx):
    t = s["semantic_tags"]
    missing = [k for k in ("main", "article", "nav") if not t.get(k)]
    problems = missing + (["skipped heading level"] if s["heading_levels_skipped"] else [])
    return (bad if problems else ok)({"tags": t, "problems": problems}, "Form-control labels are not extracted.")


def r082(s, ctx):
    n = main_words(s)
    return (ok if n >= 100 else bad)(n, "Proxy: real text words in the main content. Images and PDFs are not extracted, so 'only in an image' cannot be detected directly.")


def r084(s, ctx):
    elig = sorted(set(s["schema"]["types"]) & {"Review", "AggregateRating", "Product", "SoftwareApplication", "Recipe", "FAQPage"})
    return (ok if elig else bad)(elig, "Rich-result lever, not evidence for AI citation.")


CHECKS = {k.upper(): v for k, v in globals().items() if re.fullmatch(r"r\d{3}", k)}


def run_all(structure: dict, labels: dict, ctx: dict | None = None) -> dict:
    """Run every reason (R001-R084). Returns {rid: record}."""
    ctx = dict(ctx or {})
    ctx.setdefault("now", datetime.now(timezone.utc))
    out = {}
    for rid, lab in labels.items():
        if rid.startswith("_"):
            continue
        rec = {"reason": lab["reason"], "checker_type": lab["checker_type"], "use_as": lab["use_as"]}
        fn = CHECKS.get(rid)
        if fn:
            r = fn(structure, ctx)
        elif lab["checker_type"] == "NO CHECK":
            r = {"status": "no_check", "value": None, "note": ""}
        elif lab["checker_type"] == "JUDGMENT":
            r = {"status": "needs_llm", "value": None, "note": "Judgment check, run in step 6."}
        elif lab["checker_type"] == "EXTERNAL DATA":
            r = unknown(f"Needs {lab['needs']}.")
        else:
            r = unknown(f"Needs {lab['needs']}, which is not fetched yet.")
        rec.update(r)
        out[rid] = rec
    return out
