"""
Phase 2 (reasoning) + Phase 3 (action items) review export.

Point: everything phase 2 and phase 3 already produce lives in separate
per-row JSON files under data/reasoning/ and data/action_items/. This
pulls both into two flat CSVs you can open in Cursor, Numbers, Excel,
or paste into Google Sheets - so you can eyeball, row by row:
  - phase 2: which source-of-truth chunk got cited, the literal quote,
    the verifier's verdict
  - phase 3: for that same keyword/bucket, the why/task/how it produced

What this does NOT do: re-run phase 2. It only reads what's already
saved under data/reasoning/ (run `python3 draft_reasoning.py --all`
first if that's empty or stale).

What this DOES do: re-run phase 3 (generate_action_items) for every
keyword that has phase-2 data, since action items aren't cached per-
keyword the way reasoning is cached per-row - so this calls Claude once
per keyword (same calls draft_action_items.py would make if you ran it
by hand for each keyword). Needs ANTHROPIC_API_KEY in .env, same as
draft_action_items.py.

Usage:
    python3 export_review_sheet.py

Writes:
    data/review_phase2_reasoning.csv
    data/review_phase3_action_items.csv
"""
import csv
import json
import sys
from pathlib import Path

import draft_action_items as dai

BASE_DIR = Path(__file__).parent
REASONING_DIR = BASE_DIR / "data" / "reasoning"
PHASE2_CSV = BASE_DIR / "data" / "review_phase2_reasoning.csv"
PHASE3_CSV = BASE_DIR / "data" / "review_phase3_action_items.csv"

PHASE2_FIELDS = [
    "keyword", "competitor", "source_type", "source_url", "bucket",
    "page_fetch_ok", "page_fetch_error", "verdict", "grounded",
    "cited_chunk_id", "cited_fact", "my_read", "used_chunk_ids",
]

PHASE3_FIELDS = [
    "keyword", "bucket", "priority", "citation_count", "task_verdict",
    "task", "where", "why", "how", "ready_prompt",
]


def load_phase2_rows() -> list[dict]:
    rows = []
    if not REASONING_DIR.exists():
        return rows
    for path in sorted(REASONING_DIR.glob("*/*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        result = record.get("result") or {}
        rows.append({
            "keyword": record.get("keyword"),
            "competitor": record.get("competitor"),
            "source_type": record.get("source_type"),
            "source_url": record.get("source_url"),
            "bucket": record.get("bucket"),
            "page_fetch_ok": record.get("page_fetch_ok"),
            "page_fetch_error": record.get("page_fetch_error"),
            "verdict": record.get("verdict"),
            "grounded": result.get("grounded"),
            "cited_chunk_id": result.get("cited_chunk_id"),
            "cited_fact": result.get("cited_fact"),
            "my_read": result.get("my_read"),
            "used_chunk_ids": ", ".join(result.get("used_chunk_ids") or []),
        })
    return rows


def keywords_with_reasoning() -> list[str]:
    seen = {}
    for path in sorted(REASONING_DIR.glob("*/*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        seen[record.get("keyword")] = True
    return sorted(seen)


def load_phase3_rows(keywords: list[str]) -> list[dict]:
    rows = []
    for keyword in keywords:
        doc = dai.generate_action_items(keyword)
        verdict = dai.verify_action_items(doc)
        print(f"  {verdict:6s} {keyword!r} ({len(doc['action_items'])} items)")
        if verdict == "PASS":
            dai.save_action_items(doc)
        for item in doc["action_items"]:
            rows.append({
                "keyword": keyword,
                "bucket": item["bucket"],
                "priority": item["priority"],
                "citation_count": item["citation_count"],
                "task_verdict": item.get("task_verdict", ""),
                "task": item["task"],
                "where": item["where"],
                "why": item["why"],
                "how": item["how"],
                "ready_prompt": item["ready_prompt"],
            })
    return rows


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    print("Phase 2 (reasoning) rows:")
    phase2_rows = load_phase2_rows()
    print(f"  {len(phase2_rows)} rows from {REASONING_DIR.relative_to(BASE_DIR)}/")
    if not phase2_rows:
        print("  Nothing found. Run `python3 draft_reasoning.py --all` first.")
        sys.exit(1)
    write_csv(PHASE2_CSV, PHASE2_FIELDS, phase2_rows)
    print(f"  Wrote {PHASE2_CSV.relative_to(BASE_DIR)}\n")

    keywords = keywords_with_reasoning()
    print(f"Phase 3 (action items) - regenerating for {len(keywords)} keyword(s) with phase-2 data:")
    phase3_rows = load_phase3_rows(keywords)
    write_csv(PHASE3_CSV, PHASE3_FIELDS, phase3_rows)
    print(f"  Wrote {PHASE3_CSV.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
