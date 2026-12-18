"""Offline end-to-end test of phase 4 (fetch_own_site.py + draft_action_items.py).
No network, no API key. Run: python3 tests/test_draft_action_items.py"""
import contextlib, csv, io, json, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tests"))
import draft_reasoning as dr
import draft_action_items as dai
import fetch_own_site as fos
import checks_v1
from fetch_structure import extract_structure, _key
_exit = sys.exit; sys.exit = lambda *a: None
with contextlib.redirect_stdout(io.StringIO()):
    import test_checks_v1 as T
sys.exit = _exit

fails = 0
def check(name, cond):
    global fails; fails += not cond; print(("PASS " if cond else "FAIL ") + name)

KW = "screen studio alternative"
DATE_FILE = "prompt1_2026-12-18.json"
OWN = "https://own.example/screen-studio-alternatives/"
A, C, F = "https://a.example/x", "https://c.example/y", "https://f.example/z"

labels = dai.run_checks.load_labels(); chunks = dr.load_chunks(); rc = dr.reason_chunks_by_reason_id(chunks)
good = extract_structure(T.GOOD, A, {}); bad = extract_structure(T.BAD, OWN, {})
theirs = checks_v1.run_all(good, labels, {"query": KW}); ours = checks_v1.run_all(bad, labels, {"query": KW})
gap_ids = [rid for rid, t in theirs.items() if t["status"] == "pass" and ours[rid]["status"] == "fail"
           and dai.run_checks.is_usable_cause(t, rc.get(rid, {}))]
pass_both = [rid for rid, t in theirs.items() if t["status"] == "pass" and ours[rid]["status"] == "pass"
             and dai.run_checks.is_usable_cause(t, rc.get(rid, {}))]
check("fixture has gap reasons (GOOD passes, BAD fails)", len(gap_ids) >= 2)
G1, G2 = gap_ids[0], gap_ids[1]
print("   gap reasons:", gap_ids[:5], "| pass both:", pass_both[:3])

tmp = Path(tempfile.mkdtemp())
dr.CHECKS_DIR = tmp / "checks"; dr.REASONING_DIR = tmp / "reasoning"; dai.STRUCT_DIR = tmp / "structure"
fos.OWN_CHECKS_DIR = tmp / "own_checks"; fos.OWN_PAGES_FILE = tmp / "own_pages.json"
dai.OUT_DIR = tmp / "action_items"; dai.PROMPTS_FILE = tmp / "prompts.json"
for d in (dr.CHECKS_DIR, dai.STRUCT_DIR): d.mkdir(parents=True)
fos.OWN_PAGES_FILE.write_text(json.dumps({"global": {"homepage": "https://own.example/"}, "by_keyword": {KW: [OWN]}}))
dai.PROMPTS_FILE.write_text(json.dumps([{"keyword": KW, "position": None, "impressions": None}]))
for u in (A, C, F):
    (dai.STRUCT_DIR / f"{_key(u)}.json").write_text(json.dumps(good))
comps = [{"name": "Alpha", "source_url": A, "source_type": "vendor_blog"},
         {"name": "Beta", "source_url": A, "source_type": "vendor_blog"},        # same page as Alpha
         {"name": "Gamma", "source_url": C, "source_type": "third_party_roundup"},
         {"name": "Delta", "source_url": "https://www.reddit.com/r/x", "source_type": "discussion_thread"},
         {"name": "Eps", "source_url": None, "source_type": None},
         {"name": "Phi", "source_url": F, "source_type": "vendor_blog"}]
(dr.CHECKS_DIR / DATE_FILE).write_text(json.dumps({"keyword": KW, "overview_present": True, "named": False,
                                                   "competitors": comps, "known_competitors_named": [comps[0]]}))

def p3(comp, verdict="PASS", grounded=True, bucket="article", skip=None):
    cid = rc[G1]["chunk_id"]
    res = ({"grounded": True, "cited_fact": "x", "cited_chunk_id": cid, "my_read": "The page answers fast.",
            "used_chunk_ids": [cid]} if grounded else {"grounded": False, "cited_fact": "", "cited_chunk_id": "",
                                                       "my_read": dr.IDK, "used_chunk_ids": []})
    rec = {"pipeline": dr.PIPELINE, "competitor": comp["name"], "keyword": KW, "source_type": comp["source_type"],
           "source_url": comp["source_url"], "check_file": DATE_FILE, "bucket": bucket, "verdict": verdict,
           "skip_reason": skip, "result": res,
           "all_passed_reasons": [{"id": G1, "sent_to_llm": True}, {"id": G2, "sent_to_llm": True}]
           + [{"id": r, "sent_to_llm": True} for r in pass_both[:1]]}
    row = {"keyword": KW, "competitor": comp["name"], "source_type": comp["source_type"]}
    p = dr.reasoning_cache_path(row); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(rec))
p3(comps[0]); p3(comps[1]); p3(comps[2])
p3(comps[3], grounded=False, bucket="discussion", skip="discussion source")
p3(comps[4], grounded=False, skip="no source URL")
p3(comps[5], verdict="FAIL (cited_fact is not an actual quote)")

# --- own page not fetched yet -> everything is "no action", zero jobs
jobs, na = dai.build_jobs("2026-12-18", None, labels, chunks)
check("own page not fetched -> 0 jobs", len(jobs) == 0 and any("not fetched" in r["notes"] for r in na))

# --- part 1: self-fetch (offline: structure from the BAD fixture)
fos.run_one = lambda url: bad
rec = fos.fetch_and_check(KW, OWN, labels); fos.save(rec)
check("self-fetch saves ok + 84 results", rec["ok"] and len(rec["results"]) == 84)
check("self-fetch lists uncovered reasons (unknown status)", isinstance(fos.coverage(rec)["not_covered"], list))
def boom(url): raise RuntimeError("403 Forbidden")
fos.run_one = boom
check("self-fetch error saved, never raises", "403" in fos.fetch_and_check(KW, OWN, labels)["error"])

# --- gates, gaps, priority
jobs, na = dai.build_jobs("2026-12-18", None, labels, chunks)
notes = {r["competitor"]: r["notes"] for r in na}
check("2 distinct pages with gaps -> 2 jobs (Alpha+Beta share page A)", len(jobs) == 2)
ja = next(j for j in jobs if j["source_url"] == A)
check("same page merged: competitors Alpha + Beta", ja["competitors"] == ["Alpha", "Beta"])
check("discussion row on hold", "on hold" in notes.get("Delta", ""))
check("no-URL row: no grounded reason", "no grounded reason" in notes.get("Eps", ""))
check("phase 3 FAIL row not used", "FAILed" in notes.get("Phi", ""))
check("gaps = only competitor-pass + CursorClip-fail", {g["id"] for g in ja["gaps"]} == {G1, G2})
if pass_both:
    check("CursorClip already passes -> logged, not a gap", ja["gap_log"].get(pass_both[0]) == "CursorClip already passes")
check("support counts distinct pages (A, C, F) -> 3 -> P1", all(g["support"] == 3 and g["priority"] == "P1" for g in ja["gaps"]))
check("priority rule 1/2/3", [dai.priority_from_count(n) for n in (1, 2, 3, 5)] == ["P3", "P2", "P1", "P1"])
u = dict(ours[G1]); u["status"] = "unknown"
g, log = dai.find_gaps([G1], theirs, {**ours, G1: u}, rc)
check("CursorClip unknown -> not a gap, not guessed", not g and "not guessed" in log[G1])

# --- prompt
pr = dai.build_prompt(ja, dai.load_examples())
check("prompt = EXAMPLES + INSTRUCTION + INPUT", all(s in pr for s in ("## EXAMPLES", "## INSTRUCTION", "## INPUT")))
check("examples marked style-only", "facts are NOT inputs" in pr)
check("example numbers are not in the input section", "7000" not in dai._numbers(ja["input_text"]))
check("GSC slot says not connected", "not connected yet" in ja["input_text"])

# --- verifier
def item(cid, **kw):
    text = next(gg["reason_text"] for gg in ja["gaps"] if gg["chunk_id"] == cid)
    quote = text.split("**Explanation:**")[1].strip().split(".")[0] + "."
    return {"task": "Open each section with a short direct answer", "where": OWN,
            "why": "The cited page answers first in each section. CursorClip's page does not.",
            "based_on_chunk_id": cid, "cited_fact": quote, **kw}
c1, c2 = rc[G1]["chunk_id"], rc[G2]["chunk_id"]
good_items = dai.attach_priority([item(c1), item(c2, task="Add the missing element the cited page has")], ja)
check("verifier PASS on honest items", dai.verify_items(good_items, ja) == "PASS")
def vf(items): return dai.verify_items(dai.attach_priority(items, ja), ja)
check("FAIL: where not CursorClip's page", vf([item(c1, where="https://other.example/")]).startswith("FAIL"))
check("FAIL: quote not from reason text", "fabricated" in vf([item(c1, cited_fact="Pages win when they are good.")]))
check("FAIL: rule id named", "rule id" in vf([item(c1, why="R009 says so. Fix it.")]))
check("FAIL: invented number", "number" in vf([item(c1, why="Add 8317 FAQs. It has 9431.")]))
check("FAIL: two items for one gap", "same gap" in vf([item(c1), item(c1, task="Other")]))
check("FAIL: more than 3 items", "max" in vf([item(c1)] * 4))
check("FAIL: no items", vf([]).startswith("FAIL"))
check("FAIL: priority not the code's", "priority" in dai.verify_items([{**good_items[0], "priority": "P3"}], ja))
check("site-wide allowed", vf([item(c1, where=dai.SITE_WIDE)]) == "PASS")

# --- LLM step with mocked client
calls = []
def client(answers):
    def create(**kw):
        calls.append(kw); a = answers[min(len(calls) - 1, len(answers) - 1)]
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input={"items": a})], stop_reason="tool_use")
    return lambda: SimpleNamespace(messages=SimpleNamespace(create=create))
ok = [item(c1)]; bad_num = [item(c1, why="Competitors have 8317 sections.")]
dai.check_citations._get_anthropic_client = client([ok])
o = dai.draft_items(ja, dai.load_examples())
check("honest -> PASS, 1 call, no retry", o["verdict"] == "PASS" and len(calls) == 1 and not o["retried"])
enum_c = calls[0]["tools"][0]["input_schema"]["properties"]["items"]["items"]["properties"]["based_on_chunk_id"]["enum"]
enum_w = calls[0]["tools"][0]["input_schema"]["properties"]["items"]["items"]["properties"]["where"]["enum"]
check("tool enums: only gap chunk ids; where = own URL or site-wide", set(enum_c) == {c1, c2} and set(enum_w) == {OWN, dai.SITE_WIDE})
check("tool caps items at 3", calls[0]["tools"][0]["input_schema"]["properties"]["items"]["maxItems"] == 3)
calls.clear(); dai.check_citations._get_anthropic_client = client([bad_num, ok])
o = dai.draft_items(ja, dai.load_examples())
check("bad then good -> PASS after 1 retry (2 calls)", o["verdict"] == "PASS" and o["retried"] and len(calls) == 2)
check("retry prompt names the failure", "REJECTED" in calls[1]["messages"][0]["content"])
calls.clear(); dai.check_citations._get_anthropic_client = client([bad_num])
o = dai.draft_items(ja, dai.load_examples())
check("bad twice -> FAIL, items dropped, max 2 calls", o["verdict"].startswith("FAIL") and o["items"] == [] and len(calls) == 2)

# --- output
for j in jobs:
    j.update({"verdict": "PASS", "items": good_items, "retried": False, "llm_calls": 1, "first_attempt": None})
jobs[1].update({"verdict": "FAIL (x)", "items": []})
d = dai.save("2026-12-18", jobs, na)
rows = list(csv.DictReader((d / "action_items.csv").open(encoding="utf-8")))
check("CSV columns", list(rows[0].keys()) == dai.CSV_COLUMNS)
check("action rows first, P1 before others, with Based on", rows[0]["Status"] == "action" and rows[0]["Priority"] == "P1" and rows[0]["Based on"])
check("failed page shown as no action, not shipped", any(r["Status"] == "no action" and "verifier twice" in r["Notes"] for r in rows))
check("every no-action row has a reason", all(r["Notes"] for r in rows if r["Status"] == "no action"))

print(f"\n{fails} failed"); sys.exit(1 if fails else 0)
