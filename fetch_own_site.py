"""fetch_own_site.py - phase 4, part 1: self-fetch (rule-based, no LLM).

Fetches the client's OWN pages (CursorClip today) with the same fetcher the
competitor pages use (fetch_structure.py), then runs the same 84 step 5
checks on them (checks_v1.py). The result is a pass/fail per reason for each
own page, saved as data. Phase 4 (draft_action_items.py) reads it to find
gaps: reasons a cited competitor page passes and our own page fails.

Own URLs come only from data/own_pages.json (never guessed):
  by_keyword: the page that is our answer to one tracked keyword. Checked
              with that keyword as the query, since some checks use it.
  homepage:   checked with no query, for site-level context.

Site-level coverage: some reasons need data a page fetch does not have
(robots.txt, llms.txt, sitemap, rendered DOM, external data). Those come
back "unknown" from the checks. They are listed as "not covered" here, so
they are never silently treated as pass or fail.

Usage:
  python3 fetch_own_site.py            # fetch every own page fresh, run checks, save
  python3 fetch_own_site.py --cached   # reuse data/structure/ if the page was fetched before
  python3 fetch_own_site.py --report   # print what was saved last time (no network)

Output: data/own_checks/<keyword-slug>.json and data/own_checks/_homepage.json
(gitignored, regenerable).
"""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import checks_v1
import run_checks
from fetch_structure import run_one

BASE_DIR = Path(__file__).parent
OWN_PAGES_FILE = BASE_DIR / "data" / "own_pages.json"
OWN_CHECKS_DIR = BASE_DIR / "data" / "own_checks"
HOMEPAGE_KEY = "_homepage"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").strip().lower()).strip("-") or "unknown"


def own_checks_path(keyword: str | None) -> Path:
    return OWN_CHECKS_DIR / (f"{HOMEPAGE_KEY}.json" if keyword is None else f"{_slug(keyword)}.json")


def own_targets() -> list[tuple[str | None, str]]:
    """(keyword, url) pairs to fetch. keyword None = the homepage. Only the
    first URL per keyword is used: phase 4 compares against one page."""
    cfg = json.loads(OWN_PAGES_FILE.read_text(encoding="utf-8"))
    out = []
    for kw, urls in (cfg.get("by_keyword") or {}).items():
        urls = [u for u in urls or [] if u]
        if urls:
            out.append((kw, urls[0]))
    home = (cfg.get("global") or {}).get("homepage")
    if home:
        out.append((None, home))
    return out


def unconfigured_keywords(keywords: list[str]) -> list[str]:
    configured = {kw for kw, _ in own_targets() if kw}
    return [k for k in keywords if k not in configured]


def fetch_and_check(keyword: str | None, url: str, labels: dict, cached: bool = False) -> dict:
    """One fetch, then all 84 checks with this keyword as the query. Never
    raises: a fetch error is saved as ok=False with the error text."""
    rec = {"keyword": keyword, "url": url, "checked_at": datetime.now(timezone.utc).isoformat(),
           "ok": False, "error": None, "http_status": None, "results": {}}
    try:
        structure = run_checks.load_structure(url) if cached else run_one(url)
        rec["http_status"] = structure.get("http_status")
        rec["results"] = checks_v1.run_all(structure, labels, {"query": keyword})
        rec["ok"] = True
    except Exception as e:  # noqa: BLE001 - any fetch/parse error means no own-page data
        rec["error"] = f"{type(e).__name__}: {e}"
    return rec


def save(rec: dict) -> Path:
    OWN_CHECKS_DIR.mkdir(parents=True, exist_ok=True)
    p = own_checks_path(rec["keyword"])
    p.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def load_own_checks(keyword: str | None) -> dict | None:
    p = own_checks_path(keyword)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def coverage(rec: dict) -> dict:
    """Status counts, plus the reasons this page fetch cannot decide."""
    res = rec.get("results") or {}
    counts: dict[str, int] = {}
    for r in res.values():
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    not_covered = sorted(rid for rid, r in res.items() if r["status"] == "unknown")
    return {"counts": counts, "not_covered": not_covered}


def print_report(rec: dict) -> None:
    label = rec["keyword"] or "homepage"
    if not rec.get("ok"):
        print(f"  FAILED  {label:32s} {rec['url']}\n          {rec.get('error')}")
        return
    cov = coverage(rec)
    counts = "  ".join(f"{k} {n}" for k, n in sorted(cov["counts"].items()))
    print(f"  ok      {label:32s} {rec['url']}\n          {counts}")
    if cov["not_covered"]:
        print(f"          not covered by a page fetch ({len(cov['not_covered'])}): {', '.join(cov['not_covered'])}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Phase 4 part 1: fetch + check our own pages (no LLM)")
    ap.add_argument("--cached", action="store_true", help="reuse data/structure/ when present")
    ap.add_argument("--report", action="store_true", help="print the last saved results, no network")
    args = ap.parse_args()

    targets = own_targets()
    if not targets:
        raise SystemExit(f"No own URLs in {OWN_PAGES_FILE}.")
    if args.report:
        for kw, _ in targets:
            rec = load_own_checks(kw)
            if rec:
                print_report(rec)
            else:
                print(f"  missing {kw or 'homepage'} - run without --report first")
        return

    labels = run_checks.load_labels()
    print(f"Fetching {len(targets)} own page(s){' (cached)' if args.cached else ''}...\n")
    for kw, url in targets:
        rec = fetch_and_check(kw, url, labels, cached=args.cached)
        save(rec)
        print_report(rec)
    print(f"\nSaved under {OWN_CHECKS_DIR.relative_to(BASE_DIR)}/")


if __name__ == "__main__":
    main()
