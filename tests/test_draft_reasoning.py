"""Offline end-to-end test of draft_reasoning.py step 6. Mocks the network
(structure fetch) and the Anthropic client. Run: python3 tests/test_draft_reasoning.py  (no network, no API key, no pytest)"""
import json, sys, tempfile, importlib
from pathlib import Path
from types import SimpleNamespace
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tests"))
import draft_reasoning as dr
from fetch_structure import extract_structure
_exit = sys.exit; sys.exit = lambda *a: None
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    import test_checks_v1 as T  # its module-level sys.exit is neutralised
sys.exit = _exit

chunks = dr.load_chunks(); rc = dr.reason_chunks_by_reason_id(chunks); style = dr.find_style_chunk(chunks)
labels = dr.run_checks.load_labels()
good = extract_structure(T.GOOD, "https://good.example/screen-studio-alternative", {}); good["text"] = good.get("text") or "x"
dr.get_structure = lambda url, refresh: good          # no network
dr.run_checks.save = lambda *a, **k: None              # don't write data/checks

calls = []
def mock_client(answer):
    def create(**kw):
        calls.append(kw)
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=answer(kw))], stop_reason="tool_use")
    return lambda: SimpleNamespace(messages=SimpleNamespace(create=create))

fails = 0
def check(name, cond):
    global fails; fails += not cond; print(("PASS " if cond else "FAIL ") + name)

row = {"competitor": "GoodCo", "keyword": "screen studio alternative", "source_type": "vendor_blog",
       "source_url": "https://good.example/screen-studio-alternative", "_found_in_file": "prompt1_2026-12-18.json"}

# 1. honest answer quoting a sent reason verbatim
def honest(kw):
    tool = kw["tools"][0]; ids = tool["input_schema"]["properties"]["cited_chunk_id"]["enum"]
    cid = ids[0]; text = next(c["text"] for c in rc.values() if c["chunk_id"] == cid)
    quote = text.split("**Explanation:**")[1].strip().split(".")[0] + "."
    return {"grounded": True, "cited_fact": quote, "cited_chunk_id": cid,
            "my_read": "The page answers the query in its first lines and backs it with a table. That makes it easy to lift.",
            "used_chunk_ids": [cid]}
dr.check_citations._get_anthropic_client = mock_client(honest)
out = dr.run_one_row(row, labels, rc, style, refresh=False)
sent = [r for r in out["passed"] if r["sent_to_llm"]]
check("honest quote -> PASS", out["verdict"] == "PASS")
check("LLM called once", out["llm_called"] and len(calls) == 1)
check("only cause-usable reasons sent", all(r["usable_as_cause"] for r in sent) and 1 <= len(sent) <= 3)
check("gates/guards/context never sent (R037 R082 R083 R084 R073)", not ({"R037","R082","R083","R084","R073"} & {r["id"] for r in sent}))
enum = calls[0]["tools"][0]["input_schema"]["properties"]["cited_chunk_id"]["enum"]
check("rubric WHY bar NOT citeable (not in enum)", style["chunk_id"] not in enum)
check("enum = exactly the sent chunk ids + ''", set(enum) == {rc[r["id"]]["chunk_id"] for r in sent} | {""})
prompt = calls[0]["messages"][0]["content"]
check("prompt has WHY bar as instruction", "never quote or cite this" in prompt and style["text"][:40] in prompt)
check("query-dependent check used THIS row's keyword (R012 present in results)", any(r["id"] == "R012" for r in out["passed"]))
print("   sent:", [(r["id"], r["confidence"]) for r in sent], "| all passed:", len(out["passed"]))

# 2. model cites the rubric chunk (locked rule) -> must FAIL
dr.check_citations._get_anthropic_client = mock_client(lambda kw: {"grounded": True, "cited_fact": style["text"][20:80],
    "cited_chunk_id": style["chunk_id"], "my_read": "x.", "used_chunk_ids": [style["chunk_id"]]})
check("citing the rubric -> FAIL", dr.run_one_row(row, labels, rc, style, False)["verdict"].startswith("FAIL"))

# 3. fabricated quote -> FAIL
dr.check_citations._get_anthropic_client = mock_client(lambda kw: {**honest(kw), "cited_fact": "AI loves this page a lot."})
check("fabricated quote -> FAIL", "fabricated" in dr.run_one_row(row, labels, rc, style, False)["verdict"])

# 4. soft notes: rule id + 4 sentences
dr.check_citations._get_anthropic_client = mock_client(lambda kw: {**honest(kw), "my_read": "R001 fits. A. B. C."})
o = dr.run_one_row(row, labels, rc, style, False)
check("rule id + too long -> 2 NOTEs, verdict still PASS", len(o["notes"]) == 2 and o["verdict"] == "PASS")

# 5. skips: no LLM call, I don't know, PASS
calls.clear()
for name, r in [("no url", {**row, "source_url": None}),
                ("google redirect", {**row, "source_url": "https://google.com/goto?url=CAES"}),
                ("youtube", {**row, "source_type": "youtube_video", "source_url": "https://www.youtube.com/watch?v=x"}),
                ("reddit", {**row, "source_type": "discussion_thread", "source_url": "https://www.reddit.com/r/x"})]:
    o = dr.run_one_row(r, labels, rc, style, False)
    check(f"skip {name}: no LLM, I don't know, PASS", not o["llm_called"] and o["result"]["my_read"] == dr.IDK and o["verdict"] == "PASS")
check("zero LLM calls for skips", len(calls) == 0)

# 6. fetch error -> skip, error recorded
def boom(url, refresh): raise RuntimeError("403 Forbidden")
dr.get_structure = boom
o = dr.run_one_row(row, labels, rc, style, False)
check("fetch error -> skip + error saved", o["skip_reason"] == "page could not be fetched" and "403" in o["page_error"])
dr.get_structure = lambda url, refresh: good

# 7. no tool block returned
dr.check_citations._get_anthropic_client = lambda: SimpleNamespace(messages=SimpleNamespace(
    create=lambda **kw: SimpleNamespace(content=[], stop_reason="max_tokens")))
check("no tool call -> FAIL, no crash", dr.run_one_row(row, labels, rc, style, False)["verdict"].startswith("FAIL (no tool call"))

# 7b. stricter prompt wording: quote rule + labelled reason text
calls.clear()
dr.check_citations._get_anthropic_client = mock_client(honest)
dr.run_one_row(row, labels, rc, style, False)
pr = calls[0]["messages"][0]["content"]
cf = calls[0]["tools"][0]["input_schema"]["properties"]["cited_fact"]["description"]
check("prompt has QUOTE RULE + REASON TEXT label + never-quote-check-finding", "QUOTE RULE" in pr and "REASON TEXT" in pr and "NEVER quote this" in pr)
check("tool description says never from the page text", "Never from the page text" in cf)

# 7c. one retry on a failed quote: bad first, good second -> PASS, retried, exactly 2 calls
calls.clear()
state = {"n": 0}
def bad_then_good(kw):
    state["n"] += 1
    return {**honest(kw), "cited_fact": "Screen Studio is a macOS screen recorder."} if state["n"] == 1 else honest(kw)
dr.check_citations._get_anthropic_client = mock_client(bad_then_good)
o = dr.run_one_row(row, labels, rc, style, False)
check("bad then good -> PASS after retry", o["verdict"] == "PASS" and o.get("retried") is True)
check("retry = exactly 2 LLM calls", len(calls) == 2)
check("retry prompt tells the model what was wrong", "REJECTED" in calls[1]["messages"][0]["content"] and "Screen Studio is a macOS screen recorder." in calls[1]["messages"][0]["content"])
check("first failed attempt kept for review", o["first_attempt"]["verdict"].startswith("FAIL"))

# 7d. bad twice -> FAIL, still only ONE retry (2 calls total)
calls.clear()
dr.check_citations._get_anthropic_client = mock_client(lambda kw: {**honest(kw), "cited_fact": "not in the reason text at all"})
o = dr.run_one_row(row, labels, rc, style, False)
check("bad twice -> FAIL, never more than 1 retry", o["verdict"].startswith("FAIL") and len(calls) == 2)

# 7e. a PASS never retries
calls.clear()
dr.check_citations._get_anthropic_client = mock_client(honest)
o = dr.run_one_row(row, labels, rc, style, False)
check("PASS -> no retry, 1 call", len(calls) == 1 and not o.get("retried"))

# 8. date selection + newest-per-prompt + cache staleness
with tempfile.TemporaryDirectory() as d:
    d = Path(d); dr.CHECKS_DIR = d; dr.REASONING_DIR = d / "reasoning"
    for name, comp in [("prompt1_2026-12-15.json", "Old"), ("prompt1_2026-12-18.json", "New"), ("prompt2_2026-12-17.json", "P2")]:
        (d / name).write_text(json.dumps({"keyword": "k", "competitors": [{"name": comp, "source_url": "https://a.example/"}]}))
    (d / "0123abcd4567ef89.json").write_text(json.dumps({"url": "u", "results": {}}))
    check("default = newest per prompt", [r["competitor"] for r in dr.iter_all_rows()] == ["New", "P2"])
    check("--date picks only that day", [r["competitor"] for r in dr.iter_all_rows("2026-12-15")] == ["Old"])
    r = next(dr.iter_all_rows())
    p = dr.reasoning_cache_path(r); p.parent.mkdir(parents=True)
    p.write_text(json.dumps({"source_url": r["source_url"], "verdict": "PASS"}))   # old embedding-era record
    check("old-pipeline record is NOT treated as current", not dr.is_current(r))
    p.write_text(json.dumps({"pipeline": dr.PIPELINE, "source_url": r["source_url"]}))
    check("same pipeline + same URL is current", dr.is_current(r))
    check("same pipeline + different URL is NOT current", not dr.is_current({**r, "source_url": "https://b.example/"}))
    p.write_text(json.dumps({"pipeline": dr.PIPELINE, "source_url": r["source_url"], "verdict": "FAIL (cited_fact is not an actual quote)"}))
    check("saved FAIL is NOT current (gets re-run)", not dr.is_current(r))

print(f"\n{fails} failed"); sys.exit(1 if fails else 0)
