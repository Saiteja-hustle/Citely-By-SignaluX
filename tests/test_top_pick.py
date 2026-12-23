"""Offline test of the keyword Top 5 step in db/load_past_runs.py (--top-pick).
No network, no API key, no Supabase, no pytest. Uses a small fake keyword_top5.csv
written by this test and a fake database.

  python3 tests/test_top_pick.py
"""
import contextlib
import csv
import io
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "db"))
import load_past_runs as L  # noqa: E402

FAILED = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILED.append(name)


COLUMNS = ["Keyword", "Rank", "Priority", "Type", "Task", "Where", "Why", "Based on",
           "Pages backing it", "Scope", "Competitors", "Source URLs"]


def top_row(kw, rank, typ="content", backing="3"):
    return {"Keyword": kw, "Rank": rank, "Priority": "P1", "Type": typ, "Task": f"task {rank}",
            "Where": "/pricing", "Why": "why", "Based on": 'Heading: "quote"',
            "Pages backing it": backing, "Scope": "common", "Competitors": "VendorA, VendorB",
            "Source URLs": "https://a.example\nhttps://b.example"}


def write_files(root, rows):
    data = root / "data"
    folder = data / "action_items" / L.ACTION_DATE
    folder.mkdir(parents=True)
    (data / "prompts.json").write_text(json.dumps([
        {"keyword": "screen recorder", "report_id": "rep1"},
        {"keyword": "seven vendors", "report_id": "rep1"},
        {"keyword": "no overview", "report_id": "rep1"}]))
    with (folder / "keyword_top5.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return data, folder


class FakeDB:
    def __init__(self, keywords, top=None):
        self.keyword = keywords
        self.top = list(top or [])
        self.calls = []

    def api(self, method, table, query="", rows=None, prefer=None):
        self.calls.append((method, table))
        if method == "GET" and table == "keyword":
            return SimpleNamespace(json=lambda: self.keyword, headers={})
        if method == "GET" and table == "keyword_top_pick":
            date = query.split("run_date=eq.")[1].split("&")[0]
            n = sum(1 for t in self.top if t["run_date"] == date)
            return SimpleNamespace(json=lambda: [], headers={"content-range": f"0-0/{n}"})
        if method == "POST" and table == "keyword_top_pick":
            for r in rows:
                if any((t["keyword_id"], t["run_date"], t["rank"]) == (r["keyword_id"], r["run_date"], r["rank"])
                       for t in self.top):
                    raise AssertionError("unique (keyword_id, run_date, rank) broken")
            saved = [{**r, "id": len(self.top) + i + 1} for i, r in enumerate(rows)]
            self.top += saved
            return SimpleNamespace(json=lambda: [{"id": s["id"]} for s in saved], headers={})
        raise AssertionError(f"unexpected call {method} {table}")


def run(fn, *a):
    out = io.StringIO()
    code = None
    with contextlib.redirect_stdout(out):
        try:
            fn(*a)
        except SystemExit as e:
            code = e.code
    return out.getvalue(), code


GOOD = [top_row("screen recorder", r) for r in range(1, 6)] + \
       [top_row("seven vendors", 1, "technical", ""), top_row("seven vendors", 2)]
DB_KEYWORDS = [{"id": 11, "report_name": "rep1", "keyword": "screen recorder"},
               {"id": 12, "report_name": "rep1", "keyword": "seven vendors"},
               {"id": 99, "report_name": "other", "keyword": "screen recorder"}]

with tempfile.TemporaryDirectory() as tmp:
    data, folder = write_files(Path(tmp), GOOD)
    L.DATA = data
    rows = L.top_pick_rows(folder)
    keywords = L.keyword_names()

    check("reads every row of the fake Top 5 file", len(rows) == 7)
    kw, r1 = rows[0]
    check("columns map to keyword_top_pick (rank int, Where -> where_to_fix, Pages backing it -> int)",
          kw == "screen recorder" and r1["rank"] == 1 and r1["where_to_fix"] == "/pricing"
          and r1["pages_backing"] == 3 and r1["type"] == "content" and r1["based_on"] == 'Heading: "quote"'
          and r1["source_urls"] == "https://a.example\nhttps://b.example" and r1["run_date"] == L.ACTION_DATE)
    check("empty Pages backing it -> null", rows[5][1]["pages_backing"] is None and rows[5][1]["type"] == "technical")
    check("good file has no problems", L.check_top_pick(rows, keywords) == [])
    check("exact rows per keyword", L.top_pick_counts(rows) == {"screen recorder": 5, "seven vendors": 2})

    bad = rows + [("unknown kw", {**r1}), ("screen recorder", {**r1}),
                  ("seven vendors", {**r1, "rank": 9, "type": "other"})]
    probs = L.check_top_pick(bad, keywords)
    check("unknown keyword, repeated rank and bad type are refused",
          any("unknown keyword unknown kw" in p for p in probs)
          and any("rank 1 is in the file twice" in p for p in probs)
          and any("type must be content or technical" in p for p in probs))

    # --dry-run: prints counts, never builds the API, sends nothing
    def no_api(*a, **k):
        raise AssertionError("dry run must not touch Supabase")
    L.make_api = no_api
    sys.argv = ["load_past_runs.py", "--top-pick", "--load", "--dry-run"]
    out, code = run(L.main)
    check("--dry-run (even with --load) prints exact counts per keyword and sends nothing",
          code is None and "7 rows, 2 keywords" in out and "  5  screen recorder" in out
          and "  2  seven vendors" in out and "Dry run: nothing was sent" in out)

    # load: keyword matched by report_name + keyword (like action_item), all 7 added
    db = FakeDB(DB_KEYWORDS)
    out, code = run(L.load_top_pick, db.api, rows, keywords)
    check("load adds 7 rows with the right keyword_id (report rep1, not 'other')",
          code is None and len(db.top) == 7
          and {t["keyword_id"] for t in db.top} == {11, 12}
          and sum(t["keyword_id"] == 11 for t in db.top) == 5)

    # second load: refused, nothing added
    before = len(db.top)
    out, code = run(L.load_top_pick, db.api, rows, keywords)
    check("second load for the same run date is refused, nothing added",
          code and "already has 7 rows" in str(code) and len(db.top) == before
          and db.calls[-1] == ("GET", "keyword_top_pick"))

    # keyword missing from the database: refused, nothing added
    db2 = FakeDB(DB_KEYWORDS[:1])
    out, code = run(L.load_top_pick, db2.api, rows, keywords)
    check("keyword not in the database -> stopped, nothing added",
          code and "seven vendors" in str(code) and db2.top == []
          and ("POST", "keyword_top_pick") not in db2.calls)

print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED")
sys.exit(1 if FAILED else 0)
