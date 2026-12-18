"""run_checks.py - step 5: run every reason's "Check on page" against a fetched page.

Reads the page structure that fetch_structure.py saves (data/structure/) and
runs all 84 reasons through checks_v1.py. Rule checks run in code. Judgment
checks are only flagged "needs_llm" (step 6). Checks that need data we do not
fetch say "unknown" and name the data. Nothing is guessed. No LLM, no network
unless a page's structure is missing (then it fetches it with fetch_structure).

Usage:
  python3 run_checks.py --eval                    # all pages in eval_pages.json
  python3 run_checks.py --eval --contrast         # + compare each page with CursorClip's own page
  python3 run_checks.py --url URL --query "kw"    # one page
  python3 run_checks.py --file page.html --url URL --query "kw"   # offline parse
  add --all to print every reason, not just the measured ones

Output: a table per page, and data/checks/<key>.json (gitignored).
"""
import argparse
import json
import sys
from pathlib import Path

import checks_v1
from fetch_structure import STRUCT_DIR, _key, run_one

BASE_DIR = Path(__file__).parent
LABELS_FILE = BASE_DIR / "source-of-truth" / "labels-v1.json"
CHUNKS_FILE = BASE_DIR / "data" / "corpus_chunks.json"
EVAL_FILE = BASE_DIR / "eval_pages.json"
OWN_FILE = BASE_DIR / "data" / "own_pages.json"
OUT_DIR = BASE_DIR / "data" / "checks"

SHOW_ORDER = ["pass", "fail", "info", "na", "unknown", "needs_llm", "no_check"]
CONF_RANK = {"High": 0, "Medium-High": 1, "Medium": 2, "Low-Medium": 3, "Low": 4}


def load_labels() -> dict:
    return json.loads(LABELS_FILE.read_text(encoding="utf-8"))


def load_structure(url: str, html_file: str | None = None) -> dict:
    p = STRUCT_DIR / f"{_key(url)}.json"
    if html_file is None and p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return run_one(url, html_file)


def check_page(structure: dict, labels: dict, query: str | None) -> dict:
    return checks_v1.run_all(structure, labels, {"query": query})


def short(v, n=95) -> str:
    t = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return t if len(t) <= n else t[: n - 1] + "…"


def print_page(url: str, query: str | None, res: dict, show_all: bool) -> None:
    counts = {k: sum(1 for r in res.values() if r["status"] == k) for k in SHOW_ORDER}
    print(f"\n=== {url}   (query: {query or 'none'})")
    print("    " + "  ".join(f"{k} {n}" for k, n in counts.items() if n))
    for status in SHOW_ORDER:
        if status in ("unknown", "needs_llm", "no_check", "na") and not show_all:
            continue
        for rid, r in res.items():
            if r["status"] != status:
                continue
            print(f"  {status:9} {rid} {r['reason'][:52]:52} {short(r['value'])}")
            if r["note"] and status in ("fail", "info", "pass") and show_all:
                print(f"{'':14}{r['note']}")


def save(url: str, query: str | None, res: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{_key(url)}.json").write_text(
        json.dumps({"url": url, "query": query, "results": res}, indent=2, ensure_ascii=False), encoding="utf-8")


def reason_meta() -> dict:
    if not CHUNKS_FILE.exists():
        return {}
    return {c["reason_id"]: c for c in json.loads(CHUNKS_FILE.read_text(encoding="utf-8")) if c.get("kind") == "reason"}


def own_url_for(keyword: str) -> tuple[str | None, str]:
    cfg = json.loads(OWN_FILE.read_text(encoding="utf-8"))
    urls = cfg.get("by_keyword", {}).get(keyword) or []
    if urls:
        return urls[0], f"CursorClip page for '{keyword}'"
    home = cfg.get("global", {}).get("homepage")
    return home, f"no CursorClip page for '{keyword}' yet, using the homepage"


def is_usable_cause(check: dict, meta: dict) -> bool:
    """One rule, shared by contrast() here and draft_reasoning.py (step 6):
    a reason can be written as a cause only if its label says "Cause
    candidate" AND its catalogue Direction starts with "helps". Gates
    (R037, R082, R083) and Context-only reasons (R084) also say "helps",
    so Direction alone is not enough."""
    cause = (check.get("use_as") or "").startswith("Cause candidate")
    helps = (meta.get("direction") or "").lower().startswith("helps")
    return cause and helps


def contrast(theirs: dict, ours: dict, meta: dict) -> list[dict]:
    """Checks the competitor passes and CursorClip fails, ranked (proposal for step 6)."""
    rows = []
    for rid, t in theirs.items():
        o = ours.get(rid)
        if not o or t["status"] != "pass" or o["status"] != "fail":
            continue
        m = meta.get(rid, {})
        rows.append({"id": rid, "reason": t["reason"], "theirs": t["value"], "ours": o["value"],
                     "usable_as_cause": is_usable_cause(t, m), "confidence": m.get("confidence", "?"),
                     "direction": m.get("direction", "?")})
    rows.sort(key=lambda r: (not r["usable_as_cause"], CONF_RANK.get(r["confidence"], 5), r["id"]))
    return rows


def print_contrast(label: str, rows: list[dict]) -> None:
    usable = [r for r in rows if r["usable_as_cause"]]
    print(f"  CONTRAST vs {label}: {len(rows)} gaps (they pass, we fail); {len(usable)} usable as a cause")
    for r in usable[:3]:
        print(f"    top  {r['id']} [{r['confidence']}] {r['reason'][:60]}")
        print(f"         them: {short(r['theirs'], 70)}   us: {short(r['ours'], 70)}")
    for r in [x for x in rows if not x["usable_as_cause"]][:3]:
        print(f"    skip {r['id']} (not a cause: {r['direction'][:30]}) {r['reason'][:50]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", action="store_true")
    ap.add_argument("--url")
    ap.add_argument("--file")
    ap.add_argument("--query")
    ap.add_argument("--contrast", action="store_true")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    if not (args.eval or args.url):
        ap.error("give --eval or --url")

    labels = load_labels()
    meta = reason_meta()
    jobs = []
    if args.eval:
        jobs = [(p["url"], p.get("keyword")) for p in json.loads(EVAL_FILE.read_text()) if p.get("url")]
    else:
        jobs = [(args.url, args.query)]

    own_cache = {}
    for url, kw in jobs:
        try:
            s = load_structure(url, args.file)
        except Exception as e:  # noqa: BLE001
            print(f"\n=== {url}\n  could not load page structure: {e}", file=sys.stderr)
            continue
        res = check_page(s, labels, args.query or kw)
        save(url, args.query or kw, res)
        print_page(url, args.query or kw, res, args.all)
        if args.contrast and kw:
            own_url, why = own_url_for(kw)
            if not own_url:
                print("  CONTRAST: no CursorClip URL configured")
                continue
            try:
                if own_url not in own_cache:
                    own_cache[own_url] = check_page(load_structure(own_url), labels, kw)
                print_contrast(f"{own_url} ({why})", contrast(res, own_cache[own_url], meta))
            except Exception as e:  # noqa: BLE001
                print(f"  CONTRAST: could not load {own_url}: {e}", file=sys.stderr)
    print(f"\nsaved to {OUT_DIR}", file=sys.stderr)


if __name__ == "__main__":
    main()
