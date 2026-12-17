"""fetch_structure.py - step 4: structure extraction for the 84-checker design.

Rule-based only, no LLM. Fetches a page's raw HTML and pulls out the fields
the checkers need: title, meta, H1-H3 with section word counts, lists,
tables, dates, JSON-LD schema, FAQ blocks, internal links, author, word count.

fetch_page.py is NOT modified (phase 3 depends on it). This file only reuses
its user agent and timeout.

Usage:
  python3 fetch_structure.py --url "https://example.com/page"
  python3 fetch_structure.py --eval            # all pages in eval_pages.json
  python3 fetch_structure.py --eval --check    # + field-by-field pass table
  python3 fetch_structure.py --file page.html --url "https://example.com/x"  # offline parse

Not in this file (later steps): rendered-vs-raw DOM (needs Playwright),
robots.txt / llms.txt, Core Web Vitals.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urljoin

import requests
from bs4 import BeautifulSoup

from fetch_page import USER_AGENT, TIMEOUT

try:
    import trafilatura
except ImportError:
    trafilatura = None

BASE_DIR = Path(__file__).parent
HTML_DIR = BASE_DIR / "data" / "html"
STRUCT_DIR = BASE_DIR / "data" / "structure"
TEXT_DIR = BASE_DIR / "data" / "text"
EVAL_FILE = BASE_DIR / "eval_pages.json"

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
NOISE_TAGS = ["script", "style", "noscript", "template", "svg"]
CHROME_TAGS = ("nav", "footer", "header", "aside")
FAQ_RE = re.compile(r"\bfaq\b|frequently asked|questions\s*(&|and)\s*answers|common questions", re.I)
UPDATED_RE = re.compile(
    r"(last\s+updated|updated(\s+on)?|last\s+modified|modified|published(\s+on)?|checked)\s*[:\-]?\s*"
    r"((?:[A-Z][a-z]{2,8}\.?\s+\d{1,2},?\s+\d{4})|(?:\d{1,2}\s+[A-Z][a-z]{2,8}\.?\s+\d{4})|(?:\d{4}-\d{2}-\d{2}))",
    re.I,
)


def _key(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def _words(text: str) -> int:
    return len(text.split())


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _in_chrome(tag) -> bool:
    return any(p.name in CHROME_TAGS for p in tag.parents)


def _walk_ld(node, out_types, out_dates, out_authors, faq_questions):
    """Walk a parsed JSON-LD value; collect @type, dates, authors, FAQ questions."""
    if isinstance(node, list):
        for n in node:
            _walk_ld(n, out_types, out_dates, out_authors, faq_questions)
        return
    if not isinstance(node, dict):
        return
    t = node.get("@type")
    types = t if isinstance(t, list) else ([t] if t else [])
    for x in types:
        if isinstance(x, str):
            out_types.append(x)
    for k in ("datePublished", "dateModified"):
        if isinstance(node.get(k), str):
            out_dates.setdefault(k, node[k])
    a = node.get("author")
    for au in (a if isinstance(a, list) else [a] if a else []):
        if isinstance(au, dict) and au.get("name"):
            out_authors.append(au["name"])
        elif isinstance(au, str):
            out_authors.append(au)
    if "Question" in types:
        faq_questions.append(_clean(str(node.get("name", ""))))
    for v in node.values():
        if isinstance(v, (dict, list)):
            _walk_ld(v, out_types, out_dates, out_authors, faq_questions)


def extract_structure(html: str, url: str, headers: dict | None = None) -> dict:
    headers = headers or {}
    soup = BeautifulSoup(html, "html.parser")
    host = urlparse(url).netloc.lower().removeprefix("www.")

    # ---- JSON-LD (read before scripts are removed) ----
    ld_blocks, ld_types, ld_dates, ld_authors, ld_faq_q, ld_errors = [], [], {}, [], [], 0
    for s in soup.find_all("script", type=re.compile(r"ld\+json", re.I)):
        raw = s.string or s.get_text() or ""
        try:
            data = json.loads(raw)
        except Exception:
            ld_errors += 1
            continue
        ld_blocks.append(data)
        _walk_ld(data, ld_types, ld_dates, ld_authors, ld_faq_q)

    # ---- meta ----
    def meta(name=None, prop=None):
        el = soup.find("meta", attrs={"name": name}) if name else soup.find("meta", attrs={"property": prop})
        return _clean(el.get("content", "")) if el else None

    canonical_el = soup.find("link", rel=lambda v: v and "canonical" in (v if isinstance(v, list) else [v]))
    canonical = canonical_el.get("href") if canonical_el else None
    title = _clean(soup.title.get_text()) if soup.title else None

    # ---- links (classify before removing chrome) ----
    internal_body = internal_chrome = external = 0
    internal_urls = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        full = urljoin(url, href)
        h = urlparse(full).netloc.lower().removeprefix("www.")
        if h == host:
            if _in_chrome(a):
                internal_chrome += 1
            else:
                internal_body += 1
                internal_urls.append(full)
        else:
            external += 1

    # ---- dates ----
    visible_dates = []
    for t in soup.find_all("time"):
        v = t.get("datetime") or _clean(t.get_text())
        if v and re.match(r"\d{4}-\d{2}-\d{2}", v) or (v and re.search(r"\b(19|20)\d{2}\b", v) and not v.startswith("P")):
            visible_dates.append(v)
    dates = {
        "datePublished_jsonld": ld_dates.get("datePublished"),
        "dateModified_jsonld": ld_dates.get("dateModified"),
        "meta_published": meta(prop="article:published_time"),
        "meta_modified": meta(prop="article:modified_time") or meta(prop="og:updated_time"),
        "time_tags": visible_dates[:5],  # any <time> on page; may be testimonial/review dates, not the page date
        "last_modified_header": headers.get("Last-Modified"),
    }

    # ---- strip noise, find main content ----
    for t in soup.find_all(NOISE_TAGS):
        t.decompose()
    body = soup.body or soup
    body_text_all = _clean(soup.get_text(" "))
    main = soup.find("main") or soup.find("article")
    if main is None or _words(_clean(main.get_text(" "))) < 0.5 * _words(body_text_all):
        main = body  # <main> missing or tiny: content lives elsewhere on the page

    def _in_skip(tag) -> bool:
        return any(p.name in ("nav", "footer", "aside") for p in tag.parents)

    visible_text_hits = [_clean(m.group(0)) for m in UPDATED_RE.finditer(body_text_all)][:5]
    dates["visible_text_dates"] = visible_text_hits

    # ---- hidden / collapsed blocks inside main ----
    hidden_blocks = 0
    for el in main.find_all(True):
        style = (el.get("style") or "").replace(" ", "").lower()
        if el.has_attr("hidden") or el.get("aria-hidden") == "true" or "display:none" in style:
            if _words(_clean(el.get_text(" "))) > 40:
                hidden_blocks += 1
    details_tags = len(main.find_all("details"))
    accordion_hints = len(main.find_all(attrs={"aria-expanded": True})) + len(
        main.find_all(class_=re.compile(r"accordion|collapse", re.I))
    )

    # ---- headings with section word counts + first paragraph ----
    # Use the whole body (a hero H1 often sits in <header> or outside <main>);
    # skip only nav/footer/aside so menu and footer headings don't count.
    seq = [el for el in (soup.body or soup).find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p"])
           if not _in_skip(el)]
    headings, cur = [], None
    for el in seq:
        if el.name.startswith("h"):
            cur = {"level": int(el.name[1]), "text": _clean(el.get_text(" ")), "section_words": 0,
                   "first_para_words": 0, "first_para": ""}
            headings.append(cur)
        elif cur is not None:
            txt = _clean(el.get_text(" "))
            w = _words(txt)
            cur["section_words"] += w
            if not cur["first_para"] and w >= 3:
                cur["first_para"] = txt[:240]
                cur["first_para_words"] = w
    h1s = [h["text"] for h in headings if h["level"] == 1]
    levels = [h["level"] for h in headings]
    skipped_level = any(b - a > 1 for a, b in zip(levels, levels[1:]))
    first_p = next((el for el in seq if el.name == "p" and _words(_clean(el.get_text(" "))) >= 3), None)

    # ---- lists / tables ----
    tables = [t for t in main.find_all("table") if not _in_skip(t)]
    lists = {
        "ul": len([x for x in main.find_all("ul") if not _in_skip(x)]),
        "ol": len([x for x in main.find_all("ol") if not _in_skip(x)]),
        "li": len([x for x in main.find_all("li") if not _in_skip(x)]),
    }

    # ---- FAQ ----
    faq_headings = [h for h in headings if h["level"] in (2, 3) and FAQ_RE.search(h["text"])]
    q_headings = [h["text"] for h in headings if h["level"] in (3, 4) and h["text"].endswith("?")]
    faq = {
        "faqpage_jsonld": "FAQPage" in ld_types,
        "faq_heading": faq_headings[0]["text"] if faq_headings else None,
        "question_count": max(len(ld_faq_q), len(q_headings)),
        "question_headings": q_headings[:12],
        "details_tags": details_tags,
        "accordion_hints": accordion_hints,
    }

    # ---- author ----
    byline_el = main.find(class_=re.compile(r"byline|author", re.I)) or soup.find(attrs={"rel": "author"})
    author = {
        "meta_author": meta(name="author"),
        "jsonld_author": sorted(set(ld_authors)),
        "has_person_schema": "Person" in ld_types,
        "byline_text": _clean(byline_el.get_text(" "))[:120] if byline_el else None,
    }

    # ---- word counts ----
    main_words = None
    if trafilatura is not None:
        try:
            tx = trafilatura.extract(html, url=url, include_comments=False)
            main_words = _words(tx) if tx else None
        except Exception:
            main_words = None
    import copy
    _m = copy.copy(main)
    for t in _m.find_all(["nav", "footer", "aside"]):
        t.decompose()
    main_dom_words = _words(_clean(_m.get_text(" ")))
    # Full main text for the judgment checkers and the reason-writer: one block per line,
    # nav/footer/aside already removed. Capped so one huge page can't blow the LLM budget.
    full_text = re.sub(r"[ \t]+", " ", _m.get_text("\n"))
    full_text = re.sub(r"\n\s*\n+", "\n", full_text).strip()
    TEXT_CAP = 60000

    return {
        "url": url,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "title": title,
        "meta_description": meta(name="description"),
        "canonical": canonical,
        "canonical_is_self": bool(canonical) and urlparse(urljoin(url, canonical)).path.rstrip("/") == urlparse(url).path.rstrip("/"),
        "robots_meta": meta(name="robots"),
        "h1": h1s,
        "h1_count": len(h1s),
        "heading_levels_skipped": skipped_level,
        "headings": [h for h in headings if h["level"] <= 3],
        "h2_count": sum(1 for h in headings if h["level"] == 2),
        "first_sentence_after_h1": (_clean(first_p.get_text(" "))[:200] if first_p else None),
        "lists": lists,
        "tables": {"count": len(tables), "with_th": sum(1 for t in tables if t.find("th"))},
        "dates": dates,
        "schema": {"jsonld_blocks": len(ld_blocks), "types": sorted(set(ld_types)), "parse_errors": ld_errors},
        "faq": faq,
        "links": {"internal_body": internal_body, "internal_nav_footer": internal_chrome,
                  "external": external, "internal_body_urls": internal_urls[:25]},
        "author": author,
        "hidden_blocks_over_40_words": hidden_blocks,
        "semantic_tags": {t: len(soup.find_all(t)) for t in ("main", "article", "nav", "section")},
        "text": full_text[:TEXT_CAP],
        "text_truncated": len(full_text) > TEXT_CAP,
        "word_count": {"main_trafilatura": main_words, "main_dom": main_dom_words,
                       "total_text": _words(body_text_all)},
    }


def fetch_html(url: str) -> tuple[str, dict, int]:
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    r.raise_for_status()
    return r.text, dict(r.headers), r.status_code


# Fields the step-4 pass test looks for. (name, getter -> truthy means "present")
CHECK_FIELDS = [
    ("title", lambda s: s["title"]),
    ("h1", lambda s: s["h1_count"] > 0),
    ("h2/h3 headings", lambda s: len(s["headings"]) > 0),
    ("lists (ul/ol/li counted)", lambda s: s["lists"]["li"] >= 0),
    ("tables (count recorded)", lambda s: s["tables"]["count"] >= 0),
    ("dates (any found)", lambda s: any(v for v in s["dates"].values() if v)),
    ("schema (JSON-LD found)", lambda s: s["schema"]["jsonld_blocks"] > 0),
    ("faq (block found)", lambda s: s["faq"]["faqpage_jsonld"] or bool(s["faq"]["faq_heading"]) or s["faq"]["question_count"] > 0),
    ("internal links", lambda s: s["links"]["internal_body"] + s["links"]["internal_nav_footer"] > 0),
    ("word count", lambda s: (s["word_count"]["main_trafilatura"] or s["word_count"]["main_dom"]) > 0),
]


def run_one(url: str, html_file: str | None = None) -> dict:
    HTML_DIR.mkdir(parents=True, exist_ok=True)
    STRUCT_DIR.mkdir(parents=True, exist_ok=True)
    if html_file:
        html, headers, status = Path(html_file).read_text(encoding="utf-8", errors="replace"), {}, None
    else:
        html, headers, status = fetch_html(url)
    (HTML_DIR / f"{_key(url)}.html").write_text(html, encoding="utf-8")
    s = extract_structure(html, url, headers)
    s["http_status"] = status
    # readable copy of the page text: data/text/<domain>[-<path>].txt
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    u = urlparse(url)
    slug = re.sub(r"[^A-Za-z0-9.]+", "-", (u.netloc.removeprefix("www.") + u.path).strip("/")).strip("-")
    (TEXT_DIR / f"{slug}.txt").write_text(s["text"], encoding="utf-8")
    s["text_file"] = f"data/text/{slug}.txt"
    (STRUCT_DIR / f"{_key(url)}.json").write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
    return s


def print_check(results: list[tuple[str, dict | None, str | None]]) -> None:
    names = [n for n, _ in CHECK_FIELDS]
    print("\nFIELD PRESENCE (Y = extracted, - = not on this page, ERR = fetch failed)")
    print(f"{'page':38}" + "".join(f"{i+1:>4}" for i in range(len(names))))
    for url, s, err in results:
        label = urlparse(url).netloc + urlparse(url).path
        if s is None:
            print(f"{label[:37]:38}  ERR {err}")
            continue
        print(f"{label[:37]:38}" + "".join(f"{('Y' if g(s) else '-'):>4}" for _, g in CHECK_FIELDS))
    print("\n" + "\n".join(f"  {i+1}. {n}" for i, n in enumerate(names)))
    print("\nNote: '-' on schema/faq/dates can be a true absence on the page, not a bug. "
          "Judge per page. Lists/tables/word count/title/h1/links should be Y on every page.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--file", help="parse a saved HTML file instead of fetching (needs --url for link classification)")
    ap.add_argument("--eval", action="store_true", help="run every page in eval_pages.json")
    ap.add_argument("--check", action="store_true", help="print field-presence table")
    args = ap.parse_args()

    results = []
    if args.eval:
        pages = json.loads(EVAL_FILE.read_text())
        for p in pages:
            if not p.get("url"):
                print(f"skip {p['id']}: no url", file=sys.stderr)
                continue
            try:
                results.append((p["url"], run_one(p["url"]), None))
                print(f"ok   {p['id']} {p['url']}")
            except Exception as e:
                results.append((p["url"], None, str(e)[:60]))
                print(f"FAIL {p['id']} {p['url']}: {e}", file=sys.stderr)
    elif args.url:
        s = run_one(args.url, args.file)
        results.append((args.url, s, None))
        if not args.check:
            print(json.dumps(s, indent=2, ensure_ascii=False))
    else:
        ap.error("give --url or --eval")
    if args.check:
        print_check(results)
    print(f"\nsaved to {STRUCT_DIR}", file=sys.stderr)


if __name__ == "__main__":
    main()
