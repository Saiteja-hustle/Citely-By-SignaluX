"""
Sanity check for the chunked source of truth. Run after chunk_corpus.py.

Checks (prints PASS/FAIL for each, exits 1 on any FAIL):
  1. 84 reason chunks, ids source-of-truth-v3::r001 ... r084, in order.
  2. All chunk_ids unique.
  3. Every reason chunk's text holds its Check on page line, word for word,
     as in source-of-truth/reasons-v1.csv.
  4. Category / direction / confidence / origin on each chunk match the CSV.
  5. labels-v1.json has exactly R001-R084 and each label's reason matches
     the chunk heading.
  6. Only reason chunks are kind "reason"; Summary / Sources / Gaps are "meta".

Usage:
  python3 validate_corpus.py
"""

import csv
import json
import sys
from pathlib import Path

BASE = Path(__file__).parent
chunks = json.loads((BASE / "data" / "corpus_chunks.json").read_text(encoding="utf-8"))
rows = list(csv.DictReader(open(BASE / "source-of-truth" / "reasons-v1.csv", encoding="utf-8")))
labels = json.loads((BASE / "source-of-truth" / "labels-v1.json").read_text(encoding="utf-8"))

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


reasons = [c for c in chunks if c["kind"] == "reason"]
want_ids = [f"source-of-truth-v3::{r['ID'].lower()}" for r in rows]
check("84 reason chunks, ids r001-r084 in order", [c["chunk_id"] for c in reasons] == want_ids)
check("all chunk_ids unique", len({c["chunk_id"] for c in chunks}) == len(chunks))
by_rid = {c["reason_id"]: c for c in reasons}
bad = [r["ID"] for r in rows if f"- **Check on page:** {r['Check_on_page']}" not in by_rid[r["ID"]]["text"]]
check("every chunk holds its Check on page verbatim", not bad, str(bad[:5]))
bad = [r["ID"] for r in rows if (by_rid[r["ID"]]["category"], by_rid[r["ID"]]["direction"], by_rid[r["ID"]]["confidence"], by_rid[r["ID"]]["origin"]) != (r["Category"], r["Direction"], r["Confidence"], r["Origin"])]
check("category/direction/confidence/origin match the CSV", not bad, str(bad[:5]))
lab_ids = [k for k in labels if not k.startswith("_")]
check("labels cover exactly R001-R084", lab_ids == [r["ID"] for r in rows])
bad = [k for k in lab_ids if by_rid[k]["heading"] != f"{k}. {labels[k]['reason']}"]
check("label reason matches chunk heading", not bad, str(bad[:5]))
meta = sorted(c["chunk_id"] for c in chunks if c["kind"] == "meta")
check("meta chunks are exactly summary, sources, gaps", meta == ["source-of-truth-v3::gaps", "source-of-truth-v3::sources", "source-of-truth-v3::summary"], str(meta))
sys.exit(1 if fails else 0)
