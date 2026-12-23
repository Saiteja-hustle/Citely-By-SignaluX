"""Offline test of --map-to-report in db/load_past_runs.py.
No network, no API key, no Supabase, no pytest. A fake database shaped like the Dec 18 data:
golden-pair keywords 1, 3, 4, 5, 6 (no report) and report 1 keywords 8, 10, 13, 17.

  python3 tests/test_map_to_report.py
"""
import contextlib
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
D = L.ACTION_DATE
GP = "cursorclip-golden-pair"


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILED.append(name)


KEYWORDS = [
    {"id": 1, "report_name": GP, "report_id": None, "keyword": "screen studio alternative"},
    {"id": 3, "report_name": GP, "report_id": None, "keyword": "best screen recorder for mac"},
    {"id": 4, "report_name": GP, "report_id": None, "keyword": "loom cheaper alternative"},
    {"id": 5, "report_name": GP, "report_id": None, "keyword": "tella alternative"},
    {"id": 6, "report_name": GP, "report_id": None, "keyword": "video bitrate calculator"},
    {"id": 8, "report_name": "report-1", "report_id": 1, "keyword": "screen studio alternative"},
    {"id": 10, "report_name": "report-1", "report_id": 1, "keyword": "video bitrate calculator"},
    {"id": 13, "report_name": "report-1", "report_id": 1, "keyword": "screen studio alternatives"},
    {"id": 17, "report_name": "report-1", "report_id": 1, "keyword": "best screen recorder for mac"},
    {"id": 90, "report_name": "report-2", "report_id": 2, "keyword": "tella alternative"},
]
TOP_PER_KW = {1: 4, 3: 5, 4: 5, 5: 4, 6: 2}       # 20 rows, as in the sheet
ACTION_PER_KW = {1: 9, 3: 8, 4: 9, 5: 10, 6: 3}  # 39 rows, as in the database


class FakeDB:
    def __init__(self):
        self.calls = []
        self.data = {"keyword": [dict(k) for k in KEYWORDS], "keyword_top_pick": [], "action_item": []}
        n = 0
        for kid, c in TOP_PER_KW.items():
            for rank in range(1, c + 1):
                n += 1
                self.data["keyword_top_pick"].append({"id": n, "keyword_id": kid, "run_date": D, "rank": rank,
                                                      "priority": "P3", "type": "content", "task": f"t{rank}"})
        for kid, c in ACTION_PER_KW.items():
            for j in range(c):
                n += 1
                self.data["action_item"].append({"id": n, "keyword_id": kid, "run_date": D, "status": "action",
                                                 "scope": "this page only", "task": f"a{j}",
                                                 "competitors": "Loom", "source_urls": None})
        # an older run that must not be copied
        self.data["action_item"].append({"id": 999, "keyword_id": 1, "run_date": "2026-12-10", "status": "action",
                                         "task": "old", "scope": "this page only"})
        self.snapshot = json.dumps(self.data, sort_keys=True)

    def api(self, method, table, query="", rows=None, prefer=None):
        self.calls.append((method, table))
        if method == "GET":
            got = self.data[table]
            if "run_date=eq." in query:
                date = query.split("run_date=eq.")[1].split("&")[0]
                got = [r for r in got if r["run_date"] == date]
            if "keyword_id=in.(" in query:
                ids = {int(x) for x in query.split("keyword_id=in.(")[1].split(")")[0].split(",")}
                got = [r for r in got if r["keyword_id"] in ids]
            return SimpleNamespace(json=lambda g=got: [dict(r) for r in g],
                                   headers={"content-range": f"0-0/{len(got)}"})
        if method == "POST":
            ids = [r["id"] for r in self.data[table]]
            saved = [{**r, "id": max(ids) + i + 1} for i, r in enumerate(rows)]
            if table == "keyword_top_pick":
                seen = {(r["keyword_id"], r["run_date"], r["rank"]) for r in self.data[table]}
                if any((r["keyword_id"], r["run_date"], r["rank"]) in seen for r in rows):
                    raise AssertionError("unique (keyword_id, run_date, rank) broken")
            self.data[table] += saved
            return SimpleNamespace(json=lambda: [{"id": s["id"]} for s in saved], headers={})
        raise AssertionError(f"unexpected call {method} {table}")

    def originals_unchanged(self):
        old = json.loads(self.snapshot)
        return all(any(o == r for r in self.data[t]) for t in old for o in old[t])


def run(argv, db):
    out, code = io.StringIO(), None
    sys.argv = argv
    L.make_api = lambda *a, **k: db.api
    with contextlib.redirect_stdout(out):
        try:
            L.main()
        except SystemExit as e:
            code = e.code
    return out.getvalue(), code


with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp) / "data"
    data.mkdir()
    (data / "prompts.json").write_text(json.dumps([{"keyword": "screen studio alternative", "report_id": GP}]))
    L.DATA = data

    # the plan itself
    db = FakeDB()
    rows = {t: [r for r in db.data[t] if r["run_date"] == D] for t in L.MAP_TABLES}
    pairs, skipped, copies, busy = L.map_plan(db.data["keyword"], rows, 1, {GP})
    check("exact match only: 1->8, 3->17, 6->10 (not 13 'screen studio alternatives', not report 2)",
          [(f, t) for _, f, t, _ in pairs] == [(1, 8), (3, 17), (6, 10)])
    check("skips loom cheaper alternative and tella alternative",
          [kw for kw, _, _ in skipped] == ["loom cheaper alternative", "tella alternative"])
    check("exact counts: 11 keyword_top_pick (4+5+2), 20 action_item (9+8+3), older run left out",
          len(copies["keyword_top_pick"]) == 11 and len(copies["action_item"]) == 20)
    check("copies have no id and point to the report keyword",
          all("id" not in r for t in copies for r in copies[t])
          and {r["keyword_id"] for r in copies["keyword_top_pick"]} == {8, 17, 10})
    check("nothing busy on a clean database", busy == [])

    # dry run (default): reads only, prints counts per keyword and the skipped ones
    out, code = run(["load_past_runs.py", "--map-to-report", "1"], db)
    check("dry run sends only GETs and adds nothing",
          code is None and all(m == "GET" for m, _ in db.calls) and db.snapshot == json.dumps(db.data, sort_keys=True))
    check("dry run prints per-keyword counts, totals and skipped keywords",
          "Dry run: nothing was added" in out
          and "screen studio alternative                      1      8                 4            9" in out
          and "video bitrate calculator                       6     10                 2            3" in out
          and "total to add" in out and "11           20" in out
          and "Skipped" in out and "loom cheaper alternative" in out and "tella alternative" in out)

    # --load --dry-run still a dry run
    out, code = run(["load_past_runs.py", "--map-to-report", "1", "--load", "--dry-run"], db)
    check("--load with --dry-run adds nothing", ("POST", "keyword_top_pick") not in db.calls)

    # load: copies only, originals untouched, counts checked
    out, code = run(["load_past_runs.py", "--map-to-report", "1", "--load"], db)
    check("load adds 11 + 20 copies and reports all counts match",
          code is None and len(db.data["keyword_top_pick"]) == 20 + 11
          and len(db.data["action_item"]) == 40 + 20 and "All counts match." in out)
    check("existing rows are unchanged", db.originals_unchanged())

    # second run for the same date and keywords: refused, nothing added
    before = {t: len(db.data[t]) for t in L.MAP_TABLES}
    n_posts = sum(1 for m, _ in db.calls if m == "POST")
    out, code = run(["load_past_runs.py", "--map-to-report", "1", "--load"], db)
    check("second run is refused, nothing added",
          code and "already have rows" in str(code) and "best screen recorder for mac (id 17)" in str(code)
          and {t: len(db.data[t]) for t in L.MAP_TABLES} == before
          and sum(1 for m, _ in db.calls if m == "POST") == n_posts)

    # a report with no matching keyword: stopped, nothing added
    db2 = FakeDB()
    out, code = run(["load_past_runs.py", "--map-to-report", "7", "--load"], db2)
    check("report with no exact matches -> stopped, nothing added",
          code and "nothing to copy" in str(code) and not any(m == "POST" for m, _ in db2.calls))

    out, code = run(["load_past_runs.py", "--map-to-report", "x"], FakeDB())
    check("bad report id -> usage message", code and "Usage" in str(code))

print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED")
sys.exit(1 if FAILED else 0)
