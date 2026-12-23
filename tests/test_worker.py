"""Offline test of worker.py with a fake database (phase 2 + phase 3).
No network, no API key, no Supabase, no pytest.

  python3 tests/test_worker.py

Phase 2 cases: a run is checked and marked done, citation rows are the loader's
mapping, a run with no tracked prompts fails, a citation error fails the run,
leftover running runs become failed ("worker restarted"), a run already taken is
skipped, --dry-run changes nothing and spends nothing.
Phase 3 cases: only cited vendor blog competitors (not the searched word) get
reasoning, ai + list are merged, at most 5 per keyword ranked like the Citations
tab, a failed page fetch saves "I don't know", a failed quote saves its FAIL
verdict, an LLM error saves nothing for that competitor, and the run still ends
done with the phase 2 rows untouched. Rows are only added, never changed.
--reasoning-only cases: latest saved check only, no DataForSEO call, no run row,
competitors that already have reasoning are skipped, --dry-run lists the exact
competitors and spends nothing, refused while a check is running for the report.
"""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import socket  # noqa: E402

import requests  # noqa: E402

# No network, ever: any attempt to open a connection fails the test (counted below).
network_attempts = []


def _no_network(*a, **k):
    network_attempts.append(a[1:] if a else k)
    raise OSError("network blocked in tests/test_worker.py")


socket.socket.connect = _no_network
socket.socket.connect_ex = _no_network
socket.create_connection = _no_network

# No real keys, ever: drop any already set, and never read .env or db/supabase.env
# (a machine with a real key in .env must not change what the tests see).
for name in ("ANTHROPIC_API_KEY", "DATAFORSEO_AUTH_B64", "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD",
             "SUPABASE_URL", "SUPABASE_SECRET_KEY"):
    os.environ.pop(name, None)

import worker as W  # noqa: E402

C, L = W.C, W.L
C.load_env = lambda path: None
TMP = Path(tempfile.mkdtemp())
W.WORKER_DATA = TMP / "worker"  # never write into the real data/ folder

fails = 0


def check(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name)


# ---------------------------------------------------------------- fake database

class FakeDB:
    """Enough of Supabase's REST API for worker.py: select/eq/in/gte/lt/is/order/limit/offset."""

    def __init__(self, tables):
        self.t = copy.deepcopy(tables)
        self.log = []  # (method, table)
        self.next_id = 10_000

    @staticmethod
    def _match(row, field, cond):
        op, _, val = cond.partition(".")
        v = row.get(field)
        if op == "eq":
            return str(v).lower() == val.lower() if isinstance(v, bool) else str(v) == val
        if op == "in":
            return str(v) in val.strip("()").split(",")
        if op == "is":
            return {"true": v is True, "false": v is False, "null": v is None}[val]
        if op == "gte":
            return str(v) >= val
        if op == "lt":
            return str(v) < val
        raise ValueError(cond)

    def _parse(self, query):
        filters, opts = [], {}
        for part in query.lstrip("?").split("&"):
            if not part:
                continue
            k, _, v = part.partition("=")
            if k in ("select", "order", "limit", "offset"):
                opts[k] = v
            else:
                filters.append((k, v))
        return filters, opts

    def __call__(self, method, table, query="", rows=None, prefer=None):
        self.log.append((method, table))
        filters, opts = self._parse(query)
        rows_in = self.t.setdefault(table, [])
        hit = [r for r in rows_in if all(self._match(r, f, c) for f, c in filters)]
        if method == "GET":
            for key in reversed((opts.get("order") or "").split(",")):
                if key:
                    name, _, way = key.partition(".")
                    hit.sort(key=lambda r: (r.get(name) is None, r.get(name)), reverse=(way == "desc"))
            off = int(opts.get("offset", 0))
            lim = int(opts.get("limit", 10 ** 9))
            out = [dict(r) for r in hit[off:off + lim]]
        elif method == "POST":
            out = []
            for r in rows:
                self.next_id += 1
                new = {**r, "id": self.next_id}
                rows_in.append(new)
                out.append(dict(new))
        elif method == "PATCH":
            for r in hit:
                r.update(rows)
            out = [dict(r) for r in hit]
        else:
            raise AssertionError(f"{method} is never allowed")
        return SimpleNamespace(json=lambda: out, ok=True)


# ---------------------------------------------------------------- fake paid services

def mention(name, url, source_type, cited=True, keyword_itself=False):
    return {"name": name, "source_name": name, "source_title": f"{name} page", "source_url": url,
            "source_type": source_type, "has_citation": cited, "is_search_keyword": keyword_itself,
            "recurring": False, "recurrence_days": 0, "recurrence_checked_days": 0}


AI_KW1 = [
    mention("VendorA", "https://vendor-a.example/post", "vendor_blog"),
    mention("RoundupCo", "https://roundup.example/best", "third_party_roundup"),
    mention("ThreadCo", "https://forum.example/t/1", "discussion_thread"),
    mention("TubeCo", "https://video.example/watch?v=1", "youtube_video"),
    mention("Uncited", "https://uncited.example/", "vendor_blog", cited=False),
    mention("Screen Recorder", "https://kw.example/", "vendor_blog", keyword_itself=True),
    mention("BrokenCo", "https://broken.example/post", "vendor_blog"),
    mention("LLMDown", "https://llm-down.example/post", "vendor_blog"),
    mention("BadQuote", "https://bad-quote.example/post", "vendor_blog"),
    mention("NoLink", None, "unknown", cited=False),
]
LIST_KW1 = [mention("vendora", "https://vendor-a.example/post", "vendor_blog")]  # same competitor, 'list'
KW2_NAMES = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf"]
AI_KW2 = [mention(n, f"https://{n.lower()}.example/post", "vendor_blog") for n in KW2_NAMES]


def fake_result(keyword, ai, listed, overview=True):
    return {"keyword": keyword, "checked_at": W.now_iso(), "status_code": 20000, "status_message": "Ok.",
            "cost": 0.002, "overview_present": overview, "asynchronous_ai_overview": False, "named": False,
            "raw_response": {"fake": True}, "competitors": ai, "known_competitors_named": listed}


citation_calls = []


def fake_check_keyword(prompt, brand_name, known_competitors, prior_days):
    citation_calls.append(prompt["keyword"])
    if prompt["keyword"] == "boom":
        raise RuntimeError("DataForSEO said no")
    if prompt["keyword"] == "screen recorder":
        return fake_result("screen recorder", AI_KW1, LIST_KW1)
    if prompt["keyword"] == "seven vendors":
        return fake_result("seven vendors", AI_KW2, [])
    return fake_result(prompt["keyword"], [], [], overview=False)


PAGE_HTML = """<!doctype html><html lang="en"><head><title>Best screen recorder for Mac in 2026</title>
<meta name="description" content="We compare the best screen recorders for Mac.">
<link rel="canonical" href="{url}">
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"Article","headline":"Best screen recorder",
"datePublished":"2026-12-01","dateModified":"2026-12-20","author":{{"@type":"Person","name":"Sam Lee"}}}}</script>
</head><body><header><nav><a href="/">Home</a></nav></header><main><article>
<h1>Best screen recorder for Mac</h1><p>Last updated: December 20, 2026. By Sam Lee.</p>
<p>The best screen recorder for Mac is the one that records your screen, camera and voice in one click.
Here is a short answer first, then the details for each tool we tested over four weeks.</p>
<h2>What is the best screen recorder for Mac?</h2><p>Our pick records in 4K at 60 fps and exports in seconds.</p>
<h2>How we tested</h2><ul><li>Recording quality</li><li>Export speed</li><li>Price</li></ul>
<h2>Comparison table</h2><table><tr><th>Tool</th><th>Price</th></tr><tr><td>A</td><td>$10</td></tr></table>
<h2>FAQ</h2><h3>Is there a free screen recorder for Mac?</h3><p>Yes, macOS has one built in.</p>
<h3>Can I record system audio?</h3><p>Yes, with a plug-in.</p>
""" + "<p>" + " ".join(["More detail about recording your screen on a Mac."] * 60) + "</p>" + """
<p><a href="/pricing">Pricing</a> <a href="/blog/other">Another guide</a></p></article></main>
<footer>Footer</footer></body></html>"""

fetched = []


def fake_fetch_html(url):
    fetched.append(url)
    if "broken" in url:
        raise requests.HTTPError("403 Client Error: Forbidden")
    return PAGE_HTML.format(url=url), {"Content-Type": "text/html"}, 200


llm_calls = []


def fake_client():
    def create(**kw):
        prompt = kw["messages"][0]["content"]
        llm_calls.append(prompt)
        if "- Competitor: LLMDown" in prompt:
            raise RuntimeError("Anthropic API overloaded")
        ids = kw["tools"][0]["input_schema"]["properties"]["cited_chunk_id"]["enum"]
        cid = [i for i in ids if i][0]
        if "- Competitor: BadQuote" in prompt:
            quote = "this sentence is not in any reason text at all"
        else:
            text = R_CHUNKS[cid]["text"]
            part = text.split("**Explanation:**")[1] if "**Explanation:**" in text else text
            quote = " ".join(part.split()[:8])
        answer = {"grounded": True, "cited_fact": quote, "cited_chunk_id": cid,
                  "my_read": "This page answers the question in its first lines. That makes it easy to quote.",
                  "used_chunk_ids": [cid]}
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=answer)], stop_reason="tool_use")
    return SimpleNamespace(messages=SimpleNamespace(create=create))


C.check_keyword = fake_check_keyword
C._get_anthropic_client = fake_client
import draft_reasoning as DR  # noqa: E402
import fetch_structure as FS  # noqa: E402

FS.fetch_html = fake_fetch_html
R_CHUNKS = {c["chunk_id"]: c for c in DR.load_chunks().values()}


# ---------------------------------------------------------------- the database before the run

def base_tables():
    return {
        "report": [{"id": 1, "brand_name": "MyBrand", "competitors": ["VendorA"]},
                   {"id": 2, "brand_name": "Empty", "competitors": []},
                   {"id": 3, "brand_name": "Boom", "competitors": []}],
        "keyword": [{"id": 11, "report_id": 1, "keyword": "screen recorder", "tracked": True},
                    {"id": 12, "report_id": 1, "keyword": "seven vendors", "tracked": True},
                    {"id": 13, "report_id": 1, "keyword": "no overview", "tracked": True},
                    {"id": 14, "report_id": 1, "keyword": "not tracked", "tracked": False},
                    {"id": 31, "report_id": 3, "keyword": "boom", "tracked": True}],
        # history for "seven vendors" (plus today's check, where all 7 appear):
        # Golf 3 days; Echo 2 days in 3 checks; Foxtrot 2 days in 2 checks; Charlie's old row is the
        # searched word, so it does not count -> top 5 is Golf, Echo, Foxtrot, then Alpha, Bravo by
        # name; Charlie and Delta are left out.
        "checks": [{"id": 901, "keyword_id": 12, "checked_at": "2026-12-01T10:00:00+00:00"},
                   {"id": 902, "keyword_id": 12, "checked_at": "2026-12-02T10:00:00+00:00"},
                   {"id": 903, "keyword_id": 12, "checked_at": "2026-12-02T18:00:00+00:00"}],
        "competitor_mention": [
            {"id": 9001, "check_id": 901, "name": "Golf", "found_by": "ai", "is_search_keyword": False},
            {"id": 9002, "check_id": 902, "name": "Golf", "found_by": "ai", "is_search_keyword": False},
            {"id": 9003, "check_id": 901, "name": "Foxtrot", "found_by": "ai", "is_search_keyword": False},
            {"id": 9004, "check_id": 902, "name": "Echo", "found_by": "ai", "is_search_keyword": False},
            {"id": 9005, "check_id": 903, "name": "Echo", "found_by": "list", "is_search_keyword": False},
            {"id": 9006, "check_id": 903, "name": "Charlie", "found_by": "ai", "is_search_keyword": True}],
        "run": [{"id": 1, "report_id": 1, "status": "queued", "requested_at": "2026-12-22T10:00:00+00:00"}],
    }


def quiet(fn, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(*a)
    return buf.getvalue()


def only_added(db):
    """Nothing but the run table is ever changed."""
    return all(m in ("GET", "POST") or t == "run" for m, t in db.log)


# ================================================================ phase 2 + 3: one full run

db = FakeDB(base_tables())
out = quiet(W.run_one, db, db.t["run"][0])
print(out)
run = db.t["run"][0]
check("run ends done", run["status"] == "done" and run.get("finished_at") and not run.get("error"))
check("only tracked keywords were checked", sorted(citation_calls) == ["no overview", "screen recorder", "seven vendors"])
new_checks = [c for c in db.t["checks"] if c["id"] > 10_000]
check("one checks row per tracked keyword", len(new_checks) == 3)
r1 = fake_result("screen recorder", AI_KW1, LIST_KW1)
c1 = next(c for c in new_checks if c["keyword_id"] == 11)
check("checks row is the loader's mapping (load_past_runs.check_row)",
      {k: c1[k] for k in L.check_row(r1) if k != "checked_at"} == {k: v for k, v in L.check_row(r1).items() if k != "checked_at"})
m1 = [m for m in db.t["competitor_mention"] if m["check_id"] == c1["id"]]
check("every mention saved, eligible or not (phase 2 unchanged)", len(m1) == len(AI_KW1) + len(LIST_KW1))

reasoning = db.t.get("reasoning", [])
mention_by_id = {m["id"]: m for m in db.t["competitor_mention"]}
names_kw1 = sorted(mention_by_id[r["competitor_mention_id"]]["name"] for r in reasoning
                   if mention_by_id[r["competitor_mention_id"]]["check_id"] == c1["id"])
check("only cited vendor blog competitors got reasoning (LLMDown errored, saved nothing)",
      names_kw1 == ["BadQuote", "BrokenCo", "VendorA"])
check("roundup, thread, video, uncited and the searched word got none",
      not set(names_kw1) & {"RoundupCo", "ThreadCo", "TubeCo", "Uncited", "Screen Recorder", "NoLink"})
va = [r for r in reasoning if mention_by_id[r["competitor_mention_id"]]["name"].lower() == "vendora"]
check("VendorA found by ai and list -> one reasoning row, on the 'ai' mention",
      len(va) == 1 and mention_by_id[va[0]["competitor_mention_id"]]["found_by"] == "ai")
check("VendorA passed with a real quote", va[0]["verdict"] == "PASS" and va[0]["grounded"] is True
      and va[0]["cited_chunk_id"].startswith("source-of-truth-v3::") and va[0]["cited_fact"])
check("reasoning row has the loader's columns (load_past_runs.reasoning_row)",
      set(va[0]) - {"id", "competitor_mention_id"} == set(L.reasoning_row({})) - {"created_at"})
br = next(r for r in reasoning if mention_by_id[r["competitor_mention_id"]]["name"] == "BrokenCo")
check("failed page fetch -> \"I don't know\" with its skip reason, no LLM call",
      br["my_read"] == "I don't know" and br["skip_reason"] == "page could not be fetched"
      and br["llm_called"] is False and br["page_fetch_ok"] is False and br["verdict"] == "PASS")
bq = next(r for r in reasoning if mention_by_id[r["competitor_mention_id"]]["name"] == "BadQuote")
check("made-up quote -> FAIL verdict saved after one retry", bq["verdict"].startswith("FAIL (cited_fact is not an actual quote"))
check("LLMDown's error was printed in the worker terminal", "PROBLEM 'screen recorder' / LLMDown" in out)

c2 = next(c for c in new_checks if c["keyword_id"] == 12)
names_kw2 = [mention_by_id[r["competitor_mention_id"]]["name"] for r in reasoning
             if mention_by_id[r["competitor_mention_id"]]["check_id"] == c2["id"]]
check("cap: 5 per keyword, ranked by days seen, then checks, then name",
      names_kw2 == ["Golf", "Echo", "Foxtrot", "Alpha", "Bravo"])

check("pages fetched: 3 for keyword 1 (VendorA, BrokenCo, BadQuote) + LLMDown + 5 for keyword 2",
      len(fetched) == 9 and not any(u for u in fetched if "roundup" in u or "forum" in u or "video" in u))
ok_pages = [p for p in db.t.get("page", [])]
check("a page + page_structure row per saved competitor with a page (not broken, not LLMDown)",
      len(ok_pages) == 7 and len(db.t.get("page_structure", [])) == 7
      and not any("broken" in p["url"] for p in ok_pages))
cpc = db.t.get("competitor_page_check", [])
check("84 competitor_page_check rows per fetched page",
      len(cpc) == 84 * 7 and {r["keyword_id"] for r in cpc} == {11, 12})
check("exact counts printed before the reasoning step",
      "Reasons: 9 eligible competitor(s)" in out and "9 page fetch(es)" in out and "up to 18 LLM call(s)" in out)
check("rows only added, never changed or deleted", only_added(db))
check("nothing written into the real data/ folder", not (REPO / "data" / "worker").exists())

# ================================================================ reasoning cannot start -> run still done

db = FakeDB(base_tables())
real = W.load_reasoner
W.load_reasoner = lambda: (_ for _ in ()).throw(SystemExit("Missing data/corpus_chunks.json"))
out = quiet(W.run_one, db, db.t["run"][0])
W.load_reasoner = real
check("reasoning step cannot start -> run still done, citation rows kept",
      db.t["run"][0]["status"] == "done" and len([c for c in db.t["checks"] if c["id"] > 10_000]) == 3
      and "Reasons: skipped" in out and not db.t.get("reasoning"))

# ================================================================ old phase 2 cases

db = FakeDB({**base_tables(), "run": [{"id": 5, "report_id": 2, "status": "queued", "requested_at": "x"}]})
quiet(W.run_one, db, db.t["run"][0])
check("no tracked prompts -> failed", db.t["run"][0]["status"] == "failed" and "no tracked prompts" in db.t["run"][0]["error"])

db = FakeDB({**base_tables(), "run": [{"id": 6, "report_id": 3, "status": "queued", "requested_at": "x"}]})
quiet(W.run_one, db, db.t["run"][0])
check("citation error -> failed with the short error", db.t["run"][0]["status"] == "failed"
      and "DataForSEO said no" in db.t["run"][0]["error"])

db = FakeDB({**base_tables(), "run": [{"id": 7, "report_id": 1, "status": "running", "requested_at": "x"},
                                      {"id": 8, "report_id": 2, "status": "done", "requested_at": "x"}]})
quiet(W.reset_stuck, db)
check("restart rule: leftover running run -> failed 'worker restarted'",
      db.t["run"][0]["status"] == "failed" and db.t["run"][0]["error"] == "worker restarted"
      and db.t["run"][1]["status"] == "done")

db = FakeDB({**base_tables(), "run": [{"id": 9, "report_id": 1, "status": "running", "requested_at": "x"}]})
citation_calls.clear()
out = quiet(W.run_one, db, db.t["run"][0])
check("run guard: a run already taken is skipped", "already taken" in out and not citation_calls)

db = FakeDB(base_tables())
citation_calls.clear(); fetched.clear(); llm_calls.clear()
W.L.make_api = lambda stop_on_error=True: db
sys.argv = ["worker.py", "--dry-run"]
out = quiet(W.main)
check("--dry-run: nothing changed, no paid call", only_added(db) and not any(m != "GET" for m, _ in db.log)
      and not citation_calls and not fetched and not llm_calls)
check("--dry-run prints the reasoning upper bound (3 keywords: 15 fetches, 30 LLM calls)",
      "up to 15 page fetch(es) and up to 30 LLM call(s)" in out)

# ================================================================ --reasoning-only

def seeded():
    """Saved checks, no new run: keyword 11 has an older and a latest check, keyword 12 a latest
    check, keyword 13 none. VendorA ('list' mention) and Golf already have reasoning."""
    t = base_tables()
    t["run"] = [{"id": 40, "report_id": 1, "status": "done", "requested_at": "2026-12-21T09:00:00+00:00"}]
    t["checks"] += [{"id": 950, "keyword_id": 11, "checked_at": "2026-12-20T10:00:00+00:00"},
                    {"id": 951, "keyword_id": 11, "checked_at": "2026-12-21T10:00:00+00:00"},
                    {"id": 952, "keyword_id": 12, "checked_at": "2026-12-21T10:00:00+00:00"}]
    mid = 9500
    def add(check_id, ms, found_by):
        nonlocal mid
        for m in ms:
            mid += 1
            t["competitor_mention"].append({**m, "id": mid, "check_id": check_id, "found_by": found_by})
    add(950, [mention("OldOnly", "https://old-only.example/post", "vendor_blog")], "ai")
    add(951, AI_KW1, "ai")
    add(951, LIST_KW1, "list")
    add(952, AI_KW2, "ai")
    by = {(m["check_id"], m["name"], m["found_by"]): m["id"] for m in t["competitor_mention"]}
    t["reasoning"] = [{"id": 7001, "competitor_mention_id": by[(951, "vendora", "list")], "verdict": "PASS"},
                      {"id": 7002, "competitor_mention_id": by[(952, "Golf", "ai")], "verdict": "PASS"}]
    return t


def run_main(db, *args):
    W.L.make_api = lambda stop_on_error=True: db
    sys.argv = ["worker.py", *args]
    buf = io.StringIO()
    code = None
    with contextlib.redirect_stdout(buf):
        try:
            W.main()
        except SystemExit as e:
            code = str(e)
    return buf.getvalue(), code


db = FakeDB(seeded())
citation_calls.clear(); fetched.clear(); llm_calls.clear()
out, code = run_main(db, "--reasoning-only", "--dry-run")
check("reasoning only: more than one report and no --report -> stops, lists reports",
      code and "--report" in code and "1 (MyBrand)" in code and all(m == "GET" for m, _ in db.log))

db = FakeDB(seeded())
out, code = run_main(db, "--reasoning-only", "--report", "1", "--dry-run")
print(out)
check("reasoning only --dry-run: nothing changed, no paid call, no fetch",
      code is None and all(m == "GET" for m, _ in db.log) and not citation_calls and not fetched and not llm_calls)
todo = [l for l in out.splitlines() if l.strip().startswith("to do")]
check("dry run lists the exact competitors: latest check only, vendor blog only, top 5, minus done",
      [l.split("/")[1].split()[0] for l in todo] == ["BadQuote", "BrokenCo", "LLMDown", "Echo", "Foxtrot", "Alpha", "Bravo"])
check("dry run skips VendorA (reasoning on its 'list' mention) and Golf",
      "skip (already has reasoning)  'screen recorder' / VendorA" in out
      and "skip (already has reasoning)  'seven vendors' / Golf" in out and "OldOnly" not in out)
check("dry run prints exact counts: 7 competitors, 7 fetches, up to 14 LLM calls",
      "Reasons: 7 eligible competitor(s)" in out and "7 page fetch(es)" in out and "up to 14 LLM call(s)" in out)
check("a prompt with no saved check is skipped", "'no overview': not checked yet, skipped." in out)

before_runs = copy.deepcopy(db.t["run"])
n_checks, n_mentions = len(db.t["checks"]), len(db.t["competitor_mention"])
os.environ.pop("ANTHROPIC_API_KEY", None)
out, code = run_main(db, "--reasoning-only", "--report", "1")
check("reasoning only stops before any work when ANTHROPIC_API_KEY is missing",
      code and "ANTHROPIC_API_KEY" in code and not fetched and all(m == "GET" for m, _ in db.log))
os.environ["ANTHROPIC_API_KEY"] = "test-not-a-real-key"  # the fake client never sends it
out, code = run_main(db, "--reasoning-only", "--report", "1")
print(out)
new_r = [r for r in db.t["reasoning"] if r["id"] > 10_000]
mid_name = {m["id"]: m["name"] for m in db.t["competitor_mention"]}
check("reasoning only: 6 rows added (LLMDown's error saves nothing), none for done competitors",
      sorted(mid_name[r["competitor_mention_id"]] for r in new_r)
      == ["Alpha", "BadQuote", "Bravo", "BrokenCo", "Echo", "Foxtrot"])
check("reasoning only: no DataForSEO call, no run row added or changed, no checks or mentions added",
      not citation_calls and db.t["run"] == before_runs
      and len(db.t["checks"]) == n_checks and len(db.t["competitor_mention"]) == n_mentions)
check("reasoning only: rows only added, never changed", all(m in ("GET", "POST") for m, _ in db.log)
      and {t for m, t in db.log if m == "POST"} <= {"page", "page_structure", "competitor_page_check", "reasoning"})
check("reasoning only: the LLM error is printed and it still finishes",
      "PROBLEM 'screen recorder' / LLMDown" in out and "Reasoning only: done." in out)

out, code = run_main(db, "--reasoning-only", "--report", "1", "--dry-run")
check("run it again: only LLMDown is left to do",
      [l.split("/")[1].split()[0] for l in out.splitlines() if l.strip().startswith("to do")] == ["LLMDown"])

db = FakeDB(seeded())
db.t["run"].append({"id": 41, "report_id": 1, "status": "running", "requested_at": "x"})
fetched.clear()
out, code = run_main(db, "--reasoning-only", "--report", "1")
check("reasoning only refuses while a check is queued or running for the report",
      code and "queued or running" in code and all(m == "GET" for m, _ in db.log) and not fetched)

out, code = run_main(FakeDB(seeded()), "--report", "1")
check("--report without --reasoning-only is refused", code and "together with --reasoning-only" in code)

check("no network connection was attempted by any test", not network_attempts)
check("no real key was loaded (all keys were fakes set by this test)",
      os.environ.get("ANTHROPIC_API_KEY") == "test-not-a-real-key" and not os.environ.get("SUPABASE_SECRET_KEY")
      and not os.environ.get("DATAFORSEO_AUTH_B64") and not os.environ.get("DATAFORSEO_LOGIN"))

print(f"\n{'ALL PASSED' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
