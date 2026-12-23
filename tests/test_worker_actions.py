"""Offline test of the worker's action items step (phase 4) with a fake database.
No network, no API key, no Supabase, no DataForSEO, no real LLM call, no pytest.

  python3 tests/test_worker_actions.py

Cases: --actions-only --dry-run prints exact counts per keyword and changes nothing;
the latest saved check of each tracked prompt is used and its date is the run date;
keyword_id comes from the check; rows use the loader's mapping; priority is set by
code (pages backing it); the same gates as the pipeline (no reasoning, FAIL verdict,
bucket on hold, no saved checks, thin page); an item that fails the verifier twice
becomes a no-action row; an LLM error on one keyword is printed and skipped; a
keyword that already has rows for that date is skipped; Check now runs the step
after reasoning and the run still ends done when the step cannot start.
"""
import contextlib
import copy
import io
import os
import socket
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

network_attempts = []


def _no_network(*a, **k):
    network_attempts.append(a[1:] if a else k)
    raise OSError("network blocked in tests/test_worker_actions.py")


socket.socket.connect = _no_network
socket.socket.connect_ex = _no_network
socket.create_connection = _no_network
for name in ("ANTHROPIC_API_KEY", "DATAFORSEO_AUTH_B64", "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD",
             "SUPABASE_URL", "SUPABASE_SECRET_KEY"):
    os.environ.pop(name, None)

import worker as W  # noqa: E402
import draft_action_items as DAI  # noqa: E402
import draft_reasoning as DR  # noqa: E402

C, L = W.C, W.L
C.load_env = lambda path: None
dataforseo_calls = []
C.check_keyword = lambda *a, **k: dataforseo_calls.append(a) or (_ for _ in ()).throw(AssertionError("DataForSEO"))

fails = 0


def check(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name)


# ---------------------------------------------------------------- fake database

class FakeDB:
    """Enough of Supabase's REST API: select/eq/in/is/gte/lt/order/limit/offset, URL-encoded values."""

    def __init__(self, tables):
        self.t = copy.deepcopy(tables)
        self.log = []
        self.next_id = 50_000

    @staticmethod
    def _match(row, field, cond):
        op, _, val = cond.partition(".")
        val = unquote(val)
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

    def __call__(self, method, table, query="", rows=None, prefer=None):
        self.log.append((method, table))
        filters, opts = [], {}
        for part in query.lstrip("?").split("&"):
            if part:
                k, _, v = part.partition("=")
                (opts.__setitem__(k, v) if k in ("select", "order", "limit", "offset") else filters.append((k, v)))
        rows_in = self.t.setdefault(table, [])
        hit = [r for r in rows_in if all(self._match(r, f, c) for f, c in filters)]
        if method == "GET":
            for key in reversed((opts.get("order") or "").split(",")):
                if key:
                    n, _, way = key.partition(".")
                    hit.sort(key=lambda r: (r.get(n) is None, r.get(n)), reverse=(way == "desc"))
            off, lim = int(opts.get("offset", 0)), int(opts.get("limit", 10 ** 9))
            out = [dict(r) for r in hit[off:off + lim]]
        elif method == "POST":
            out = []
            for r in rows:
                self.next_id += 1
                rows_in.append({**r, "id": self.next_id})
                out.append(dict(rows_in[-1]))
        elif method == "PATCH":
            for r in hit:
                r.update(rows)
            out = [dict(r) for r in hit]
        else:
            raise AssertionError(f"{method} is never allowed")
        return SimpleNamespace(json=lambda: out, ok=True)


# ---------------------------------------------------------------- the data

RC = DR.reason_chunks_by_reason_id(DR.load_chunks())
G1, G2 = "R009", "R002"          # usable causes; R009 reads sections (thin-page rule), R002 does not
assert G1 in DAI.SECTION_REASONS and G2 not in DAI.SECTION_REASONS
QUOTE = {RC[r]["chunk_id"]: " ".join(DAI.explanation_text(RC[r]["text"]).split()[:8]) for r in (G1, G2)}

KW1, KW2 = "screen studio alternative", "loom cheaper alternative"
A, B, T, N = "https://a.example/p?x=1&y=2", "https://b.example/q", "https://t.example/thin", "https://n.example/nochk"
GOOD_HEADINGS = [{"level": 1, "text": "h1", "first_para_words": 0}] + \
    [{"level": 2, "text": f"h{i}", "first_para_words": 20} for i in range(4)]
THIN_HEADINGS = [{"level": 2, "text": "only", "first_para_words": 20}]


def pcheck(page_id, kid, rid, status="pass"):
    return {"page_id": page_id, "keyword_id": kid, "reason_id": rid, "checker_type": "RULE",
            "use_as": "Cause candidate", "status": status, "value": {"found": rid}, "note": None}


def reasoning(rid_id, mention_id, verdict="PASS", grounded=True, bucket="article"):
    cid = RC[G1]["chunk_id"]
    return {"id": rid_id, "competitor_mention_id": mention_id, "bucket": bucket, "verdict": verdict,
            "grounded": grounded, "cited_fact": "x", "cited_chunk_id": cid if grounded else "",
            "used_chunk_ids": [cid] if grounded else [], "skip_reason": None if grounded else "discussion source",
            "my_read": "The page answers fast." if grounded else DR.IDK,
            "passed_reasons": [{"id": G1, "sent_to_llm": True}, {"id": G2, "sent_to_llm": True}]}


def m(mid, check_id, name, url, st, found_by="ai"):
    return {"id": mid, "check_id": check_id, "name": name, "source_url": url, "source_type": st,
            "found_by": found_by, "has_citation": True, "is_search_keyword": False}


def base_tables():
    return {
        "report": [{"id": 1, "brand_name": "CursorClip", "competitors": []}],
        "run": [],
        # 101/102 are the app's keyword rows (report_id 1); 7 is an old pipeline row, never used
        "keyword": [{"id": 101, "report_id": 1, "keyword": KW1, "tracked": True, "impressions": None, "position": None},
                    {"id": 102, "report_id": 1, "keyword": KW2, "tracked": True, "impressions": 40, "position": 9.5},
                    {"id": 7, "report_id": None, "keyword": KW1, "tracked": False}],
        "checks": [{"id": 900, "keyword_id": 101, "checked_at": "2026-12-18T10:00:00+00:00", "overview_present": True, "named": False},
                   {"id": 901, "keyword_id": 101, "checked_at": "2026-12-22T09:30:00+00:00", "overview_present": True, "named": False},
                   {"id": 902, "keyword_id": 102, "checked_at": "2026-12-22T09:31:00+00:00", "overview_present": True, "named": True}],
        "competitor_mention": [
            m(1, 901, "Alpha", A, "vendor_blog"), m(2, 901, "Alpha", A, "vendor_blog", "list"),  # ai + list: one row
            m(3, 901, "Bravo", B, "vendor_blog"), m(4, 901, "Thinny", T, "vendor_blog"),
            m(5, 901, "Reddit", "https://www.reddit.com/r/x", "discussion_thread"),
            m(6, 901, "Failco", B, "vendor_blog"), m(7, 901, "Nochecks", N, "vendor_blog"),
            m(8, 901, "Noreason", B, "vendor_blog"),
            m(20, 902, "Alpha", A, "vendor_blog"),
            m(30, 900, "Oldco", A, "vendor_blog")],                     # Dec 18 check: never read
        "reasoning": [reasoning(501, 1), reasoning(502, 3), reasoning(503, 4),
                      reasoning(504, 5, grounded=False, bucket="discussion"),
                      reasoning(505, 6, verdict="FAIL (cited_fact is not an actual quote)"),
                      reasoning(506, 7), reasoning(507, 20), reasoning(508, 30)],
        "page": [{"id": 11, "url": A}, {"id": 10, "url": A}, {"id": 12, "url": B}, {"id": 13, "url": T},
                 {"id": 14, "url": N}],
        "page_structure": [{"page_id": 11, "headings": GOOD_HEADINGS}, {"page_id": 12, "headings": GOOD_HEADINGS},
                           {"page_id": 13, "headings": THIN_HEADINGS}, {"page_id": 14, "headings": GOOD_HEADINGS}],
        "competitor_page_check": [pcheck(11, 101, G1), pcheck(11, 101, G2), pcheck(12, 101, G1),
                                  pcheck(12, 101, G2, "fail"), pcheck(13, 101, G1), pcheck(13, 101, G2, "fail"),
                                  pcheck(10, 101, G1, "fail"),           # older page of A: not the newest
                                  pcheck(11, 102, G1), pcheck(11, 102, G2)],
        "action_item": [], "keyword_top_pick": [],
    }


# ---------------------------------------------------------------- fake LLM

llm = {"calls": [], "fail_kw": None, "bad_quote": set()}


def fake_create(**kw):
    prompt = kw["messages"][0]["content"]
    llm["calls"].append(prompt)
    keyword = next(line.split(": ", 1)[1] for line in prompt.splitlines() if line.startswith("Keyword: "))
    if keyword == llm["fail_kw"]:
        raise RuntimeError("Anthropic API overloaded")
    tool = kw["tools"][0]["input_schema"]["properties"]["items"]["items"]["properties"]
    items = [{"task": "Open each section with a short direct answer.", "where": f"page targeting: {keyword}",
              "why": "Alpha opens its sections with short answers. Short answers get pages cited.",
              "based_on_chunk_id": cid,
              "cited_fact": "made up words" if cid in llm["bad_quote"] else QUOTE[cid]}
             for cid in tool["based_on_chunk_id"]["enum"]]
    return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input={"items": items})])


C._get_anthropic_client = lambda: SimpleNamespace(messages=SimpleNamespace(create=fake_create))


def run_main(db, *args):
    W.L.make_api = lambda stop_on_error=True: db
    sys.argv = ["worker.py", *args]
    buf, code = io.StringIO(), None
    with contextlib.redirect_stdout(buf):
        try:
            W.main()
        except SystemExit as e:
            code = e.code
    return buf.getvalue(), code


# ---------------------------------------------------------------- dry run

db = FakeDB(base_tables())
out, code = run_main(db, "--actions-only", "--report", "1", "--dry-run")
check("dry run: no LLM call, no write, no DataForSEO call",
      not llm["calls"] and all(mt == "GET" for mt, _ in db.log) and not dataforseo_calls and code is None)
line1 = next(l for l in out.splitlines() if l.startswith(f"  Actions {KW1!r}"))
line2 = next(l for l in out.splitlines() if l.startswith(f"  Actions {KW2!r}"))
check("dry run: run date is the latest check's date (Dec 22, not Dec 18, not today)",
      "(run date 2026-12-22)" in line1 and "(run date 2026-12-22)" in line2)
check("dry run: exact counts for keyword 1 (2 signals, 1 call, 2 items, 5 no-action, 2 Top 5)",
      "2 signal(s), 1 LLM call(s) (+ at most 1 retry), up to 2 item(s), 5 no-action row(s)" in line1
      and "up to 2 Top 5 row(s)" in line1)
check("dry run: exact counts for keyword 2 (2 signals, 1 call, 0 no-action)",
      "2 signal(s), 1 LLM call(s) (+ at most 1 retry), up to 2 item(s), 0 no-action row(s)" in line2)
check("dry run: total line", "Actions total: 4 signal(s), 2 LLM call(s) (+ at most 2 retry), up to 4 item(s), "
                             "5 no-action row(s), up to 4 Top 5 row(s). No DataForSEO call." in out)
check("dry run: priority by pages backing it (R009 on 2 pages -> P2; R002 on 1 page -> P3)",
      f"P2  {G1}" in out and f"P3  {G2}" in out)
check("gate: FAIL verdict -> no action", "Failco: phase 3 reasoning FAILed the verifier" in out)
check("gate: discussion bucket -> no action", "Reddit: bucket 'discussion' is on hold" in out)
check("gate: no reasoning row -> no action", "Noreason: no phase 3 record" in out)
check("gate: no saved checks for the page -> no action", "Nochecks: competitor page structure not saved" in out)
check("thin page: a 1-section page does not count for a section reason",
      "Thinny: no usable reason" in out and "thin page (1 H2 section(s), need 3)" in out)
check("ai + list mention of the same competitor is one row", out.count("Alpha:") == 0 and "(2 page(s))" in out)
check("the Dec 18 check is never read", "Oldco" not in out)

# ---------------------------------------------------------------- real run (fake LLM)

os.environ["ANTHROPIC_API_KEY"] = "test-not-a-real-key"
llm["calls"].clear()
db = FakeDB(base_tables())
out, code = run_main(db, "--actions-only", "--report", "1")
ai, tp = db.t["action_item"], db.t["keyword_top_pick"]
check("real run: 2 LLM calls (one per keyword), no retry", len(llm["calls"]) == 2)
check("real run: only GET and POST, POST only to action_item and keyword_top_pick",
      {mt for mt, _ in db.log} <= {"GET", "POST"} and {t for mt, t in db.log if mt == "POST"} == {"action_item", "keyword_top_pick"})
check("real run: keyword_id from the check (101/102, never the old row 7)",
      {r["keyword_id"] for r in ai + tp} == {101, 102})
check("real run: run_date is the check's date", {r["run_date"] for r in ai + tp} == {"2026-12-22"})
k1 = [r for r in ai if r["keyword_id"] == 101]
acts = sorted((r["based_on_chunk_id"], r["priority"], r["scope"], r["pages_backing"]) for r in k1 if r["status"] == "action")
check("real run: keyword 1 items with the loader's mapping (chunk id, priority, scope, pages)",
      acts == sorted([(RC[G1]["chunk_id"], "P2", "shared (2 pages)", 2), (RC[G2]["chunk_id"], "P3", "this page only", 1)]))
check("real run: cited_fact saved from the item", all(r["cited_fact"] == QUOTE[r["based_on_chunk_id"]]
                                                       for r in k1 if r["status"] == "action"))
check("real run: keyword 1 no-action rows = 5", sum(r["status"] == "no action" for r in k1) == 5)
check("real run: Top 5 ranks 1..2 per keyword, content type",
      sorted((r["keyword_id"], r["rank"]) for r in tp) == [(101, 1), (101, 2), (102, 1), (102, 2)]
      and {r["type"] for r in tp} == {"content"})
check("real run: Top 5 rank 1 is the P2 item", next(r for r in tp if r["keyword_id"] == 101 and r["rank"] == 1)["priority"] == "P2")
check("real run: phase 1 numbers reach the prompt", "position 9.5, impressions 40" in llm["calls"][1])
check("real run: message", "Actions only: done." in out and "2 keyword(s) saved, 0 problem(s), 2 LLM call(s)" in out)

llm["calls"].clear()
out, code = run_main(db, "--actions-only", "--report", "1")
check("run again: both keywords skipped (rows exist for 2026-12-22), no LLM call, no write",
      out.count("already has action_item and keyword_top_pick rows for 2026-12-22") == 2
      and not llm["calls"] and len(db.t["action_item"]) == len(ai))

# ---------------------------------------------------------------- failures

llm["calls"].clear()
llm["fail_kw"] = KW1
db = FakeDB(base_tables())
out, code = run_main(db, "--actions-only", "--report", "1")
check("LLM error on one keyword: printed and skipped, nothing saved for it, the other is saved",
      f"PROBLEM actions {KW1!r}: RuntimeError: Anthropic API overloaded" in out
      and {r["keyword_id"] for r in db.t["action_item"]} == {102} and "Actions only: done." in out)
llm["fail_kw"] = None

llm["calls"].clear()
llm["bad_quote"] = {RC[G2]["chunk_id"]}
db = FakeDB(base_tables())
out, code = run_main(db, "--actions-only", "--report", "1")
k1 = [r for r in db.t["action_item"] if r["keyword_id"] == 101]
dropped = [r for r in k1 if r["status"] == "no action" and r["based_on_chunk_id"] == RC[G2]["chunk_id"]]
check("verifier: a bad quote is retried once (2 calls per keyword), then dropped as a no-action row",
      len(llm["calls"]) == 4 and len(dropped) == 1 and "failed the verifier twice" in dropped[0]["notes"])
check("verifier: the good item in the same batch is kept", any(r["status"] == "action" and r["based_on_chunk_id"] == RC[G1]["chunk_id"] for r in k1))
llm["bad_quote"] = set()

db = FakeDB(base_tables())
db.t["run"].append({"id": 41, "report_id": 1, "status": "running", "requested_at": "x"})
out, code = run_main(db, "--actions-only", "--report", "1")
check("actions only refuses while a check is queued or running", code and "queued or running" in code
      and all(mt == "GET" for mt, _ in db.log))

out, code = run_main(FakeDB(base_tables()), "--actions-only", "--reasoning-only")
check("--actions-only with --reasoning-only is refused", code and "not both" in code)

# ---------------------------------------------------------------- Check now: step after reasoning

order = []
W.run_reasoning = lambda api, nc: order.append("reasoning")
real_actions = W.run_actions
W.run_actions = lambda api, nc: (order.append("actions"), real_actions(api, nc))
W.load_drafter = lambda: (_ for _ in ()).throw(SystemExit("Missing data/corpus_chunks.json"))
C.check_keyword = lambda prompt, **k: {"keyword": prompt["keyword"], "overview_present": False, "named": False,
                                       "cost": 0, "competitors": [], "known_competitors_named": []}
db = FakeDB(base_tables())
db.t["run"].append({"id": 42, "report_id": 1, "status": "queued", "requested_at": "x"})
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    W.run_one(db, db.t["run"][0])
check("Check now: actions run after reasoning", order == ["reasoning", "actions"])
check("Check now: the step cannot start -> printed, the run still ends done",
      "Actions: skipped, could not run: SystemExit: Missing data/corpus_chunks.json" in buf.getvalue()
      and db.t["run"][0]["status"] == "done")

check("no network connection was attempted by any test", not network_attempts)
check("no DataForSEO call from --actions-only", not dataforseo_calls)

print(f"\n{'ALL PASSED' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
