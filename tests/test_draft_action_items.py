"""Offline end-to-end test of phase 4 v2 (draft_action_items.py, no own-page input).
No network, no API key. Run: python3 tests/test_draft_action_items.py"""
import contextlib, csv, io, json, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tests"))
import draft_reasoning as dr
import draft_action_items as dai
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
usable = [rid for rid, t in theirs.items() if t["status"] == "pass" and dai.run_checks.is_usable_cause(t, rc.get(rid, {}))]
not_pass = [rid for rid, t in theirs.items() if t["status"] != "pass"]
check("fixture GOOD has 3+ H2 sections (not thin)", dai.h2_sections(good) >= dai.MIN_SECTIONS)
check("fixture has usable passing reasons incl. a section reason", len(usable) >= 2 and any(r in dai.SECTION_REASONS for r in usable))
G1 = next(r for r in usable if r in dai.SECTION_REASONS); G2 = next(r for r in usable if r != G1)
NP = not_pass[0]
print("   usable:", usable[:6], "| section reason:", G1)

tmp = Path(tempfile.mkdtemp())
dr.CHECKS_DIR = tmp / "checks"; dr.REASONING_DIR = tmp / "reasoning"; dai.STRUCT_DIR = tmp / "structure"
dai.OUT_DIR = tmp / "action_items"; dai.PROMPTS_FILE = tmp / "prompts.json"
for d in (dr.CHECKS_DIR, dai.STRUCT_DIR): d.mkdir(parents=True)
dai.PROMPTS_FILE.write_text(json.dumps([{"keyword": KW, "position": None, "impressions": None}]))
for u in (A, C, F):
    (dai.STRUCT_DIR / f"{_key(u)}.json").write_text(json.dumps(good))
T_URL = "https://t.example/thin"   # thin page: same content, only 1 H2 section kept
thin = dict(good); h2s = [h for h in good["headings"] if h["level"] == 2 and h["first_para_words"]]
thin["headings"] = [h for h in good["headings"] if not (h["level"] == 2 and h["first_para_words"]) or h is h2s[0]]
(dai.STRUCT_DIR / f"{_key(T_URL)}.json").write_text(json.dumps(thin))
comps = [{"name": "Alpha", "source_url": A, "source_type": "vendor_blog"},
         {"name": "Beta", "source_url": A, "source_type": "vendor_blog"},        # same page as Alpha
         {"name": "Gamma", "source_url": C, "source_type": "third_party_roundup"},
         {"name": "Delta", "source_url": "https://www.reddit.com/r/x", "source_type": "discussion_thread"},
         {"name": "Eps", "source_url": None, "source_type": None},
         {"name": "Phi", "source_url": F, "source_type": "vendor_blog"},
         {"name": "Thinny", "source_url": T_URL, "source_type": "vendor_blog"}]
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
           + [{"id": NP, "sent_to_llm": True}]}
    row = {"keyword": KW, "competitor": comp["name"], "source_type": comp["source_type"]}
    p = dr.reasoning_cache_path(row); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(rec))
p3(comps[0]); p3(comps[1]); p3(comps[2])
p3(comps[3], grounded=False, bucket="discussion", skip="discussion source")
p3(comps[4], grounded=False, skip="no source URL")
p3(comps[5], verdict="FAIL (cited_fact is not an actual quote)")
p3(comps[6])


thin_pg = dai.cached_page(T_URL, KW, labels)
check("thin page detected (1 H2 section)", thin_pg["thin"] and thin_pg["sections"] == 1)
check("thin page still 'passes' the section check raw", thin_pg["checks"][G1]["status"] == "pass")
check("thin page pass does not count for a section reason", not dai.counts_as_pass(G1, thin_pg))

# --- gates, signals, merge, priority (no own page anywhere)
jobs, na = dai.build_jobs("2026-12-18", None, labels, chunks)
notes = {r["competitor"]: r["notes"] for r in na}
sigs = {g["id"]: g for j in jobs for g in j["signals"]}
check("no own page configured, yet items are planned (unbiased)", len(jobs) >= 1)
check("one signal per keyword + reason (merged, not per page)", len(sigs) == sum(len(j["signals"]) for j in jobs))
check("signals = competitor-pass + usable only", set(sigs) == {G1, G2})
check("not-passing reason logged, not a signal", NP not in sigs)
gA = sigs[G1]
check("merged signal lists pages A and C (Alpha+Beta share A)", [pg["url"] for pg in gA["pages"]] == [A, C]
      and gA["pages"][0]["competitors"] == ["Alpha", "Beta"])
check("section reason: thin page excluded from support (A, C, F -> 3 -> P1)", gA["support"] == 3 and gA["priority"] == "P1")
check("non-section reason: thin page counts (4 pages -> P1)", sigs[G2]["support"] == 4)
check("thin page row still gets the non-section signal", "Thinny" in sigs[G2]["rows"] and "Thinny" not in gA["rows"])
check("discussion row on hold", "on hold" in notes.get("Delta", ""))
check("no-URL row: no grounded reason", "no grounded reason" in notes.get("Eps", ""))
check("phase 3 FAIL row not used", "FAILed" in notes.get("Phi", ""))
check("priority rule 1/2/3", [dai.priority_from_count(n) for n in (1, 2, 3, 5)] == ["P3", "P2", "P1", "P1"])
check("batches of up to 3 signals", all(len(j["signals"]) <= dai.MAX_ITEMS for j in jobs))
ja = jobs[0]

# --- prompt
pr = dai.build_prompt(ja, dai.load_examples())
check("prompt = EXAMPLES + INSTRUCTION + INPUT", all(s in pr for s in ("## EXAMPLES", "## INSTRUCTION", "## INPUT")))
check("prompt says own page was not checked", "was NOT checked" in pr)
check("no CursorClip page URL in input", OWN not in ja["input_text"])
check("examples marked style-only", "facts are NOT inputs" in pr)
check("GSC slot says not connected", "not connected yet" in ja["input_text"])
check("QUOTE TEXT is the Explanation line only", all(g["quote_text"] and "**" not in g["quote_text"]
      and g["quote_text"] in g["reason_text"] for g in ja["signals"]))

# --- verifier
W = dai.where_for(KW)
def item(cid, **kw):
    q = next(g["quote_text"] for g in ja["signals"] if g["chunk_id"] == cid)
    quote = q.split(". ")[0].rstrip(".") + "."
    return {"task": "Open each section with a short direct answer", "where": W,
            "why": "The cited pages answer first in each section. That gets them quoted.",
            "based_on_chunk_id": cid, "cited_fact": quote, **kw}
c1, c2 = rc[G1]["chunk_id"], rc[G2]["chunk_id"]
good_items = dai.attach_priority([item(c1), item(c2, task="Add the element the cited pages have")], ja)
def vi(it): return dai.verify_item(dai.attach_priority([it], ja)[0], ja)
check("verifier PASS on honest items", dai.verify_items(good_items, ja) == (good_items, {}))
check("FAIL: where is a URL", vi(item(c1, where=OWN)).startswith("FAIL"))
check("FAIL: quote not real", "Explanation" in vi(item(c1, cited_fact="Pages win when they are good and short.")))
title_q = rc[G1]["heading"].split(". ", 1)[1]
check("FAIL: quote taken from the reason title line", vi(item(c1, cited_fact=title_q)).startswith("FAIL"))
short_q = " ".join(item(c1)["cited_fact"].split()[:3])
check("short real quote (3 words) from Explanation line -> PASS (no minimum)", vi(item(c1, cited_fact=short_q)) == "PASS")
check("FAIL: rule id named", "rule id" in vi(item(c1, why="R009 says so. Fix it.")))
check("FAIL: invented number", "number" in vi(item(c1, why="Add 8317 FAQs. It has 9431.")))
check("FAIL: priority not the code's", "priority" in dai.verify_item({**good_items[0], "priority": "P3"}, ja))
check("site-wide allowed", vi(item(c1, where=dai.SITE_WIDE)) == "PASS")
kept, failed = dai.verify_items(dai.attach_priority([item(c1), item(c2, why="It has 8317 tables. Add them.")], ja), ja)
check("per item: good item kept, bad item failed alone", [k["based_on_chunk_id"] for k in kept] == [c1] and c2 in failed)
kept, failed = dai.verify_items(dai.attach_priority([item(c1), item(c1, task="Other")], ja), ja)
check("second item for same signal dropped, first kept", len(kept) == 1 and "#2" in failed)
check("no items -> batch failure", "_batch" in dai.verify_items([], ja)[1])

# --- LLM step with mocked client
calls = []
def client(answers):
    def create(**kw):
        calls.append(kw); a = answers[min(len(calls) - 1, len(answers) - 1)]
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input={"items": a})], stop_reason="tool_use")
    return lambda: SimpleNamespace(messages=SimpleNamespace(create=create))
both = [item(c1), item(c2)]; bad2 = [item(c1), item(c2, why="It has 8317 tables.")]
dai.check_citations._get_anthropic_client = client([both])
o = dai.draft_items(ja, dai.load_examples())
check("honest -> PASS, 1 call, no retry", o["verdict"] == "PASS" and len(calls) == 1 and not o["retried"])
props = calls[0]["tools"][0]["input_schema"]["properties"]["items"]["items"]["properties"]
check("tool enums: signal chunk ids; where = keyword target or site-wide",
      set(props["based_on_chunk_id"]["enum"]) == {c1, c2} and set(props["where"]["enum"]) == {W, dai.SITE_WIDE})
check("tool caps items at 3", calls[0]["tools"][0]["input_schema"]["properties"]["items"]["maxItems"] == 3)
calls.clear(); dai.check_citations._get_anthropic_client = client([bad2, [item(c2)]])
o = dai.draft_items(ja, dai.load_examples())
check("one bad item -> retry only that signal -> both kept (2 calls)", o["verdict"] == "PASS" and len(o["items"]) == 2 and len(calls) == 2)
check("retry prompt names the failure and the signal to redo", "REJECTED" in calls[1]["messages"][0]["content"] and c2 in calls[1]["messages"][0]["content"])
calls.clear(); dai.check_citations._get_anthropic_client = client([bad2, bad2])
o = dai.draft_items(ja, dai.load_examples())
check("bad twice -> good item KEPT, bad one dropped (PARTIAL), max 2 calls",
      o["verdict"].startswith("PARTIAL") and [i["based_on_chunk_id"] for i in o["items"]] == [c1] and c2 in o["failed"] and len(calls) == 2)
check("retry cannot replace an already-kept item", sum(i["based_on_chunk_id"] == c1 for i in o["items"]) == 1)
calls.clear(); dai.check_citations._get_anthropic_client = client([[item(c2, why="8317.")]])
o = dai.draft_items(ja, dai.load_examples())
check("all bad twice -> FAIL, no items", o["verdict"].startswith("FAIL") and o["items"] == [] and len(calls) == 2)

# --- output
ja.update({"verdict": "PARTIAL (1 kept, 1 failed)", "items": [good_items[0]], "failed": {c2: "FAIL (number(s) ['8317'] not in the input)"},
           "retried": True, "llm_calls": 2, "first_attempt": None})
d = dai.save("2026-12-18", jobs, na)
rows = list(csv.DictReader((d / "action_items.csv").open(encoding="utf-8")))
check("CSV columns", list(rows[0].keys()) == dai.CSV_COLUMNS)
check("action row first, P1, with Based on + backing pages", rows[0]["Status"] == "action" and rows[0]["Priority"] == "P1"
      and rows[0]["Based on"] and A in rows[0]["Source URLs"] and C in rows[0]["Source URLs"])
check("one action row per signal (no duplicates per page)", sum(r["Status"] == "action" for r in rows) == 1)
check("failed signal shown with its failure reason, not hidden", any(r["Status"] == "no action" and r["Based on"] and "8317" in r["Notes"] for r in rows))
check("every no-action row has a reason", all(r["Notes"] for r in rows if r["Status"] == "no action"))
check("scope column: shared item backed by 3 pages", rows[0]["Scope"] == "shared (3 pages)")
check("scope label: 1 page -> this page only", dai.scope_label(1) == "this page only" and dai.scope_label(2) == "shared (2 pages)")
top = list(csv.DictReader((d / "keyword_top5.csv").open(encoding="utf-8")))
check("keyword_top5.csv saved with its columns", list(top[0].keys()) == dai.TOP5_COLUMNS and (d / "keyword_top5.json").exists())
check("top 5 lists only written items (1 here, fewer than 5 is fine)", len(top) == 1 and top[0]["Rank"] == "1")

# --- technical reasons never P1 (R050-R084 = site structure + technical AEO)
check("technical range is R050-R084 (35 reasons)", len(dai.TECHNICAL_REASONS) == 35
      and dai.is_technical("R050") and dai.is_technical("R084") and not dai.is_technical("R049"))
check("canonical R056 with 4 pages -> P3", dai.priority_from_count(4, "R056") == "P3")
check("content reason R009 with 4 pages -> P1", dai.priority_from_count(4, "R009") == "P1")
check("technical with 1 page -> P3", dai.priority_from_count(1, "R076") == "P3")

# --- keyword top 5 ordering and cap (no LLM)
def sig(rid, support):
    pri = dai.priority_from_count(support, rid)
    return {"id": rid, "chunk_id": "c-" + rid, "heading": rid + ". h", "support": support, "priority": pri,
            "pages": [{"url": f"https://p{i}.example/", "competitors": [f"C{i}"], "finding": "pass"} for i in range(support)]}
def it(g):
    return {"based_on_chunk_id": g["chunk_id"], "priority": g["priority"], "task": "Do " + g["id"],
            "where": dai.where_for("kw"), "why": "x. y.", "cited_fact": "q"}
S = [sig("R056", 4), sig("R002", 4), sig("R076", 3), sig("R028", 1), sig("R044", 2), sig("R009", 3), sig("R016", 1)]
jobs5 = [{"keyword": "kw", "signals": S[:3], "items": [it(g) for g in S[:3]]},
         {"keyword": "kw", "signals": S[3:], "items": [it(g) for g in S[3:]]},
         {"keyword": "other", "signals": [S[0]], "items": [it(S[0])]}]
t5 = dai.keyword_top5(jobs5)
kw5 = [r for r in t5 if r["Keyword"] == "kw"]
check("top 5 capped at 5 per keyword", len(kw5) == 5 and [r["Rank"] for r in kw5] == [1, 2, 3, 4, 5])
check("content first by priority then pages: R002(4), R009(3), R044(2), then R016/R028 (1 page)",
      [r["Task"] for r in kw5] == ["Do R002", "Do R009", "Do R044", "Do R016", "Do R028"])
check("technical never above content (both technical pushed out of a 5-content keyword)",
      all(r["Type"] == "content" for r in kw5))
kwo = [r for r in t5 if r["Keyword"] == "other"]
check("keyword with fewer than 5 items shows what it has", len(kwo) == 1 and kwo[0]["Type"] == "technical")
mixed = dai.keyword_top5([{"keyword": "m", "signals": [S[0], S[3]], "items": [it(S[0]), it(S[3])]}])
check("technical after content even with more pages (R056 4 pages after R028 1 page)",
      [r["Task"] for r in mixed] == ["Do R028", "Do R056"] and mixed[1]["Priority"] == "P3")

print(f"\n{fails} failed"); sys.exit(1 if fails else 0)
