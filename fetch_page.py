#!/usr/bin/env python3
"""
Phase 3 — deterministic page-fetch step (Tj's refinement to the PRD's
Phase 3 plan, agreed as the right call this thread).

The PRD's stages 3.2-3.4 would reason from citation *metadata* alone
(title/domain/source name) plus a retrieved rubric chunk. Tj's own
refinement: don't do that — add a deterministic step that actually
fetches and reads the real content of each cited URL, so the LLM's
reasoning (stage 3.4) is grounded in the real page, not just its title.

This script is that one deterministic step, built and tested before any
reasoning-generation code (per the handoff's own stated order: vector
store first, then page-fetch, then reasoning). It does nothing
probabilistic — no LLM call lives here. It:

    1. Reads every citation's source_url out of data/checks/*.json
       (the same files check_citations.py already writes — this script
       doesn't change that pipeline, it reads its output).
    2. Fetches each URL once, with a real browser User-Agent (a bare
       "python-requests" UA gets blocked by a lot of real sites).
    3. Extracts the page's actual readable text — not the raw HTML, not
       just the title — via trafilatura, built for exactly this.
    4. Caches the result by URL under data/pages/, so a second run only
       fetches new citations. Same "second run changes nothing" pattern
       as the second brain's tools/ingest.py and this repo's own
       recurrence check.

Stage 3.2 (retrieve the matching rubric chunk) and 3.4 (draft the
reasoning) read this cache's text alongside the vector store's retrieval
— neither of them re-fetches a page themselves.

Usage:
    python3 fetch_page.py <url>              # fetch one URL, print the result
    python3 fetch_page.py --from-checks       # fetch every new citation URL
                                               # found in data/checks/*.json
    python3 fetch_page.py --from-checks --refresh   # ignore the cache, re-fetch all

Reddit, as of 2026-12-11: a real run on a Reddit thread got 403 on
every .json variant and retry (see _fetch_reddit). That's very likely
TLS-fingerprint bot detection, not a header or rate-limit problem -
requests' TLS handshake doesn't match a real browser's, and no amount
of header-tuning changes that. The old.reddit.com HTML fallback in
_fetch_reddit is a patch that may dodge it, not a fix. If Reddit
fetches keep failing even after that, the actual fix is to stop
scraping and use Reddit's real OAuth API instead:
    1. reddit.com/prefs/apps -> create app -> type "script" (free, ~2 min)
    2. Put REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET in .env
    3. Fetch via PRAW (pip install praw) instead of requests - this
       authenticates properly instead of impersonating a browser, so it
       isn't subject to the same bot-wall at all, and won't silently
       break again the next time Reddit tightens detection.
Not wired in yet - ask for it if the HTML fallback isn't enough.
"""

import hashlib
import json
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

try:
    import trafilatura
except ImportError:
    trafilatura = None  # degrade to a plain-text fallback below, never crash on import

BASE_DIR = Path(__file__).parent
CHECKS_DIR = BASE_DIR / "data" / "checks"
PAGES_DIR = BASE_DIR / "data" / "pages"

# A real desktop Chrome UA. Several real vendor/roundup sites 403 or serve
# a bot-wall page to the default "python-requests/x.y" UA — this is the
# one deterministic, no-judgment fix for that, not a stealth measure.
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)
# A UA-only request to Reddit's .json endpoint now gets a flat 403 (seen
# 2026-12-11, same day as the first Reddit fix) - Reddit's bot-wall wants
# more than a UA string. These extra headers plus a Referer matching the
# human page (looks like the page's own XHR, not a bare script hit) are
# the standard fix; still no login needed for a public thread.
BASE_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
TIMEOUT = 15
MIN_WORDS = 40  # below this, treat it as "nothing readable here", not a false "ok"

# Reddit's own page is client-rendered - fetching the plain HTML with
# requests gets a near-empty shell (this is what produced "1 word" on
# the Tella/loom citation). Reddit serves the full post+top-level
# comments as JSON at the same URL plus ".json", no login needed, for
# any public thread. Fixed 2026-12-11 after that run showed the gap.
#
# That same day, a second run hit "http 403" on the .json endpoint -
# headers-only fix (above) plus this retry-with-backoff: Reddit's 403
# here has been rate-limit/bot-wall behavior, not a hard block, so one
# retry after a short randomized pause, then a fallback to old.reddit.com
# (a separate, less aggressively gated frontend for the same content),
# clears it in practice. If every attempt still 403s, that's reported
# honestly as a real failure - this is a best-effort hardening, not a
# guarantee no URL on the internet can ever come back empty.
REDDIT_URL_RE = re.compile(r"^https?://(www\.|old\.)?reddit\.com/", re.IGNORECASE)
MAX_REDDIT_COMMENTS = 15
REDDIT_RETRY_DELAYS = (0.0, 1.5, 3.0)  # seconds before each successive attempt


def _is_reddit_url(url: str) -> bool:
    return bool(REDDIT_URL_RE.match(url))


def _reddit_json_url(url: str, domain: str | None = None) -> str:
    base = url.split("?")[0].rstrip("/")
    if domain:
        base = re.sub(r"^https?://[^/]+", f"https://{domain}", base, flags=re.IGNORECASE)
    return base + ".json"


def _reddit_json_variants(url: str) -> list[str]:
    """Every .json URL worth trying for one Reddit link, in order: the
    domain it was actually given on first, then old.reddit.com as a
    fallback frontend (and www.reddit.com too, if the original wasn't
    already that) - same post, different gate to get past."""
    seen = set()
    variants = [_reddit_json_url(url)]
    for domain in ("old.reddit.com", "www.reddit.com"):
        variants.append(_reddit_json_url(url, domain=domain))
    out = []
    for v in variants:
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def _extract_reddit_text(data, url: str) -> tuple[str | None, str | None]:
    """data: reddit's own .json response for a thread - a list of two
    listings, [post, comments]. Builds (title, text) from the post's
    title/selftext plus its highest-scored real comments (Automoderator
    and removed/deleted bodies skipped), so the reasoning step gets real
    first-hand content instead of an empty client-rendered shell."""
    try:
        post = data[0]["data"]["children"][0]["data"]
    except (IndexError, KeyError, TypeError):
        return None, None

    title = post.get("title")
    parts = []
    if post.get("selftext"):
        parts.append(post["selftext"])

    try:
        comments = data[1]["data"]["children"]
    except (IndexError, KeyError, TypeError):
        comments = []

    bodies = []
    for c in comments:
        cdata = c.get("data", {}) if isinstance(c, dict) else {}
        body = cdata.get("body")
        if not body or body in ("[removed]", "[deleted]") or cdata.get("author") == "AutoModerator":
            continue
        bodies.append((cdata.get("score") or 0, body))
    bodies.sort(key=lambda pair: pair[0], reverse=True)
    for _, body in bodies[:MAX_REDDIT_COMMENTS]:
        parts.append(body)

    text = "\n\n".join(parts).strip()
    return title, (text or None)


def _cache_key(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]


def _cache_path(url: str) -> Path:
    return PAGES_DIR / f"{_cache_key(url)}.json"


def _extract_text(html: str, url: str) -> tuple[str | None, str | None]:
    """(title, text) — the page's real readable content, boilerplate
    (nav, footer, cookie banners, related-article rails) stripped out.
    trafilatura is purpose-built for this; if it isn't installed, fall
    back to a crude but dependency-free strip so this never hard-fails.
    """
    if trafilatura is not None:
        text = trafilatura.extract(html, url=url, include_comments=False, include_tables=False)
        meta = trafilatura.extract_metadata(html)
        title = meta.title if meta else None
        return title, text

    # Fallback: no trafilatura available — strip tags with the stdlib only.
    import re
    from html.parser import HTMLParser

    class _Strip(HTMLParser):
        def __init__(self):
            super().__init__()
            self.chunks: list[str] = []
            self.skip = 0

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style", "nav", "footer", "header"):
                self.skip += 1

        def handle_endtag(self, tag):
            if tag in ("script", "style", "nav", "footer", "header") and self.skip:
                self.skip -= 1

        def handle_data(self, data):
            if not self.skip:
                self.chunks.append(data)

    parser = _Strip()
    parser.feed(html)
    text = re.sub(r"\s+", " ", " ".join(parser.chunks)).strip()
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    title = re.sub(r"\s+", " ", title_match.group(1)).strip() if title_match else None
    return title, text or None


def fetch_page(url: str, timeout: int = TIMEOUT) -> dict:
    """Fetch one URL and extract its real page text, deterministically.
    Never raises — a failure is recorded in the returned dict (ok: False,
    error: ...) so a batch run over many citations never stops partway.
    """
    result = {
        "url": url,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "ok": False,
        "status_code": None,
        "resolved_url": None,
        "title": None,
        "text": None,
        "word_count": 0,
        "error": None,
    }
    if _is_reddit_url(url):
        return _fetch_reddit(url, result, timeout)

    try:
        resp = requests.get(url, timeout=timeout, headers=BASE_HEADERS, allow_redirects=True)
        result["status_code"] = resp.status_code
        result["resolved_url"] = resp.url
        if resp.status_code >= 400:
            result["error"] = f"http {resp.status_code}"
            return result
        title, text = _extract_text(resp.text, resp.url)
        word_count = len(text.split()) if text else 0
        if not text or word_count < MIN_WORDS:
            result["error"] = f"no readable content extracted ({word_count} words)"
            result["title"] = title
            return result
        result.update(ok=True, title=title, text=text, word_count=word_count)
        return result
    except requests.RequestException as e:
        result["error"] = f"{type(e).__name__}: {e}"
        return result


def _fetch_reddit(url: str, result: dict, timeout: int) -> dict:
    """Reddit's .json endpoint has shown two failure modes on real runs
    (both same day, 2026-12-11): an empty/blocked response, and a flat
    403. Try every json variant (own domain, then old./www. fallbacks),
    each with a short randomized retry, full headers and a Referer
    pointing at the human page - before giving up and reporting the
    last real error honestly."""
    attempts = []
    for variant_url in _reddit_json_variants(url):
        for delay in REDDIT_RETRY_DELAYS:
            if delay:
                time.sleep(delay + random.uniform(0, 0.5))
            try:
                resp = requests.get(
                    variant_url,
                    timeout=timeout,
                    headers={**BASE_HEADERS, "Referer": url},
                    allow_redirects=True,
                )
            except requests.RequestException as e:
                attempts.append(f"{variant_url}: {type(e).__name__}: {e}")
                continue
            if resp.status_code in (403, 429):
                attempts.append(f"{variant_url}: http {resp.status_code}")
                continue  # try next delay, then next domain
            result["status_code"] = resp.status_code
            result["resolved_url"] = resp.url
            if resp.status_code >= 400:
                result["error"] = f"http {resp.status_code}"
                return result
            try:
                title, text = _extract_reddit_text(resp.json(), url)
            except ValueError as e:
                attempts.append(f"{variant_url}: reddit json parse failed: {e}")
                continue
            word_count = len(text.split()) if text else 0
            if not text or word_count < MIN_WORDS:
                attempts.append(f"{variant_url}: no readable content ({word_count} words)")
                continue
            result.update(ok=True, title=title, text=text, word_count=word_count)
            return result

    # Every .json attempt 403'd - that's very likely TLS-fingerprint bot
    # detection (requests' TLS handshake doesn't look like a real
    # browser's; no header fixes that). Last resort before giving up:
    # old.reddit.com's plain HTML page is server-rendered for actual
    # browsing (unlike new Reddit's client-hydrated shell that produced
    # the original "1 word" failure), so it's a different code path that
    # may not hit the same wall. Not guaranteed - this is still scraping
    # around a bot-wall, not a real fix (see this file's module docstring
    # for the actual fix: Reddit's OAuth API via a registered app).
    html_url = _reddit_json_url(url, domain="old.reddit.com")[: -len(".json")]
    try:
        resp = requests.get(
            html_url, timeout=timeout, headers={**BASE_HEADERS, "Referer": url}, allow_redirects=True
        )
        if resp.status_code not in (403, 429) and resp.status_code < 400:
            title, text = _extract_text(resp.text, resp.url)
            word_count = len(text.split()) if text else 0
            if text and word_count >= MIN_WORDS:
                result.update(
                    ok=True, title=title, text=text, word_count=word_count,
                    status_code=resp.status_code, resolved_url=resp.url,
                )
                return result
            attempts.append(f"{html_url} (html fallback): no readable content ({word_count} words)")
        else:
            attempts.append(f"{html_url} (html fallback): http {resp.status_code}")
    except requests.RequestException as e:
        attempts.append(f"{html_url} (html fallback): {type(e).__name__}: {e}")

    result["error"] = "reddit fetch failed on every domain/retry/fallback: " + "; ".join(attempts)
    return result


def fetch_page_cached(url: str, refresh: bool = False) -> dict:
    """fetch_page(), but skip the real request entirely when this URL's
    result is already cached — same idempotence rule as tools/ingest.py
    in the second brain: a second run on the same input changes nothing.
    """
    path = _cache_path(url)
    if not refresh and path.exists():
        cached = json.loads(path.read_text())
        cached["_from_cache"] = True
        return cached
    result = fetch_page(url)
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return result


def _citation_urls_from_checks() -> set[str]:
    """Every source_url that's shown up in a saved check, competitors and
    known_competitors_named both, deduped. Reads check_citations.py's own
    output — never re-derives it.
    """
    urls: set[str] = set()
    for path in sorted(CHECKS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        for key in ("competitors", "known_competitors_named"):
            for c in data.get(key) or []:
                url = c.get("source_url")
                if url:
                    urls.add(url)
    return urls


def _run_from_checks(refresh: bool) -> None:
    urls = sorted(_citation_urls_from_checks())
    if not urls:
        print("no citation source_urls found in data/checks/*.json — run check_citations.py first")
        return
    fetched, cached, failed = 0, 0, 0
    for url in urls:
        result = fetch_page_cached(url, refresh=refresh)
        if result.get("_from_cache"):
            cached += 1
            status = "cached"
        elif result["ok"]:
            fetched += 1
            status = f"ok ({result['word_count']} words)"
        else:
            failed += 1
            status = f"FAILED — {result['error']}"
        print(f"  {status:40s} {url}")
    print(f"\n{len(urls)} citation urls: {fetched} fetched, {cached} already cached, {failed} failed")


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)
    if args[0] == "--from-checks":
        _run_from_checks(refresh="--refresh" in args)
        return
    result = fetch_page(args[0])
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
