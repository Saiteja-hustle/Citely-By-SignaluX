#!/usr/bin/env python3
"""
Phase 3, stage 3.5 (action items): fetch CursorClip's OWN pages too.

Tj's own words on why this is crucial: "Why" in a real action item isn't
just "competitor X got cited for reason Y" - it's "competitor X does Y and
OUR page doesn't" (e.g. "Screenhance's page has an 8-question FAQ and the
AI's description matches it. CursorClip's roundup has a 7-question FAQ
that does not answer these."). You can't write that second half without
reading our own page. Same deterministic fetch+read as competitor pages
(fetch_page.py) - at any cost, any real URL - just pointed at our own
site instead of a competitor's.

Two kinds of "own page" here, matching the two kinds of task in the real
CursorClip sheet:

  - by_keyword: the one page (or pages) that's CursorClip's current
    answer to a specific tracked keyword - e.g. /blog/cursorclip-vs-loom/
    for "loom cheaper alternative". Used to ground Article-bucket "Why"
    reasoning (what's on our page vs. what's on the cited page).

  - global: the homepage, plus off-site profiles (AlternativeTo, Peerlist,
    TrustMRR, BetaList, ...). Used for the Technical layer - a cross-
    keyword check (price/size/wording consistency, schema, entity info)
    that has nothing to do with any one competitor's citation pattern.

Real URLs only, from data/own_pages.json - never guessed. Where Tj hasn't
filled a URL in yet, this script says so instead of fetching nothing
silently.

Usage:
  python3 own_pages.py "<keyword>"     fetch (cached) the by_keyword page(s)
  python3 own_pages.py --global        fetch (cached) the global page(s)
  python3 own_pages.py --list          show what's configured, what's missing
  add --refresh to any of the above to ignore the cache
"""

import json
import sys
from pathlib import Path

from fetch_page import fetch_page_cached

BASE_DIR = Path(__file__).parent
CONFIG_FILE = BASE_DIR / "data" / "own_pages.json"


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        raise SystemExit(f"Missing {CONFIG_FILE}. Create it with your real own-page URLs first.")
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def own_page_urls_for_keyword(keyword: str) -> list[str]:
    """Real URLs only - never guessed. Empty list means the config has
    no entry yet (or an empty one) for this exact keyword string."""
    config = load_config()
    urls = config.get("by_keyword", {}).get(keyword, [])
    return [u for u in urls if u]  # drop "" placeholders


def global_urls() -> list[str]:
    config = load_config()
    g = config.get("global", {})
    urls = [g.get("homepage")] + list(g.get("off_site_profiles", {}).values())
    return [u for u in urls if u]  # drop None/"" placeholders not filled in yet


def fetch_own_pages_for_keyword(keyword: str, refresh: bool = False) -> list[dict]:
    """Fetch (cached) every configured own-page URL for this keyword.
    Returns one dict per URL: {"url": ..., **fetch_page_cached's result}.
    Empty list if nothing is configured for this keyword yet - callers
    should treat that as "no own-page comparison available", not an
    error, since not every keyword/page mapping may be filled in yet."""
    urls = own_page_urls_for_keyword(keyword)
    return [{"url": u, **fetch_page_cached(u, refresh=refresh)} for u in urls]


def fetch_global_pages(refresh: bool = False) -> list[dict]:
    urls = global_urls()
    return [{"url": u, **fetch_page_cached(u, refresh=refresh)} for u in urls]


def _print_fetch_results(results: list[dict]) -> None:
    if not results:
        print("  (none configured)")
        return
    for r in results:
        if r.get("ok"):
            status = f"ok ({r['word_count']} words){' [cached]' if r.get('_from_cache') else ''}"
        else:
            status = f"FAILED - {r.get('error')}"
        print(f"  {status:55s} {r['url']}")


def list_config() -> None:
    config = load_config()
    print("Global (Technical layer):")
    g = config.get("global", {})
    print(f"  homepage: {g.get('homepage') or '(not filled in)'}")
    profiles = g.get("off_site_profiles", {})
    if not profiles:
        print("  off_site_profiles: (none configured)")
    for name, url in profiles.items():
        print(f"  off_site_profiles.{name}: {url or '(not filled in)'}")
    print("\nBy keyword (Article-bucket comparison):")
    by_kw = config.get("by_keyword", {})
    for keyword, urls in by_kw.items():
        filled = [u for u in urls if u]
        print(f"  {keyword!r}: {filled if filled else '(not filled in yet)'}")


def main() -> None:
    args = sys.argv[1:]
    refresh = "--refresh" in args
    args = [a for a in args if a != "--refresh"]

    if not args or args[0] in ("--list", "-l"):
        list_config()
        return

    if args[0] == "--global":
        print(f"Fetching global own-pages{' (--refresh)' if refresh else ''}:")
        _print_fetch_results(fetch_global_pages(refresh=refresh))
        return

    keyword = args[0]
    urls = own_page_urls_for_keyword(keyword)
    if not urls:
        print(f"No own-page URL configured yet for keyword {keyword!r}.")
        print(f"Add it to {CONFIG_FILE.relative_to(BASE_DIR)} under by_keyword, then re-run.")
        return
    print(f"Fetching own page(s) for {keyword!r}{' (--refresh)' if refresh else ''}:")
    _print_fetch_results(fetch_own_pages_for_keyword(keyword, refresh=refresh))


if __name__ == "__main__":
    main()
