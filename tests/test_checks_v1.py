"""Offline tests for checks_v1.py. Two hand-made pages with known answers.

Run:  python3 tests/test_checks_v1.py      (no network, no pytest needed)
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import checks_v1  # noqa: E402
from fetch_structure import extract_structure  # noqa: E402

LABELS = json.loads((Path(__file__).resolve().parent.parent / "source-of-truth" / "labels-v1.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)


def para(n):
    return " ".join(["word"] * (n - 1)) + "."


GOOD = f"""<html><head><title>Screen Studio alternative: 5 options vs Screen Studio</title>
<link rel="canonical" href="https://good.example/screen-studio-alternative">
<meta name="author" content="Ana Lee">
<script type="application/ld+json">{{"@context":"https://schema.org","@graph":[
 {{"@type":"Article","datePublished":"2026-10-20","dateModified":"2026-12-10","author":{{"@type":"Person","name":"Ana Lee"}}}},
 {{"@type":"FAQPage","mainEntity":[{{"@type":"Question","name":"Is it free?"}}]}}]}}</script></head>
<body><nav><a href="/x">nav</a></nav>
<main><article><h1>Screen Studio alternative</h1>
<p>The best Screen Studio alternative for most people is CursorClip, because it costs less. We tested all five.</p>
<h2>How much does each cost?</h2><p>{para(30)}</p><p>{para(100)}</p>
<h2>What is the best pick?</h2><p>{para(35)}</p><p>{para(100)}</p>
<h2>Why does it matter?</h2><p>{para(45)}</p>
<h3>Details</h3><p>{para(150)}</p>
<h2>FAQ</h2><p>{para(30)}</p>
<table><tr><th>Tool</th><th>Price</th></tr><tr><td>A</td><td>1</td></tr></table>
<ul><li>one</li><li>two</li></ul>
<p>See <a href="/a">a</a> <a href="/b">b</a> <a href="/c">c</a> and <a href="https://other.example/">ext</a>.</p>
<p>Updated: Dec 10, 2026. It may help, it might not. Prices rose 20% in 2026.</p>
</article></main><footer>Good Co</footer></body></html>"""

BAD = f"""<html><head><title>Notes</title></head><body>
<div><h2>Intro</h2><p>{para(300)}</p><h4>Skipped</h4><p>{para(50)}</p></div></body></html>"""

g = extract_structure(GOOD, "https://good.example/screen-studio-alternative", {})
b = extract_structure(BAD, "https://bad.example/", {})
rg = checks_v1.run_all(g, LABELS, {"query": "screen studio alternative", "now": NOW})
rb = checks_v1.run_all(b, LABELS, {"query": "screen studio alternative", "now": NOW})

fails = []


def expect(name, cond, got=None):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   got: {got}"))
    if not cond:
        fails.append(name)


def st(res, rid):
    return res[rid]["status"]


expect("all 84 reasons get a result on both pages", len(rg) == 84 and len(rb) == 84)
expect("statuses are from the allowed set", {r["status"] for r in {**rg, **{k + 'b': v for k, v in rb.items()}}.values()} <= set(
    ["pass", "fail", "info", "na", "unknown", "needs_llm", "no_check"]))
# good page
expect("R002 pass (JSON-LD dateModified + visible updated)", st(rg, "R002") == "pass", rg["R002"])
expect("R004 pass (updated 7 days ago)", st(rg, "R004") == "pass" and rg["R004"]["value"]["age_days"] == 7, rg["R004"])
expect("R005 pass (published 58 days ago, inside 30-89)", st(rg, "R005") == "pass" and rg["R005"]["value"]["age_days"] == 58, rg["R005"])
expect("R012 pass (first sentence holds 'screen studio')", st(rg, "R012") == "pass", rg["R012"])
expect("R024 info with 4 H2", st(rg, "R024") == "info" and rg["R024"]["value"] == 4, rg["R024"])
expect("R028 pass (table with th)", st(rg, "R028") == "pass", rg["R028"])
expect("R031 pass (FAQPage + FAQ H2)", st(rg, "R031") == "pass" and len(rg["R031"]["value"]) == 2, rg["R031"])
expect("R033 pass ('vs' in title and a table)", st(rg, "R033") == "pass", rg["R033"])
expect("R035 pass (one H1, no skipped level)", st(rg, "R035") == "pass", rg["R035"])
expect("R056 pass (canonical is the page itself)", st(rg, "R056") == "pass", rg["R056"])
expect("R016 pass (named author)", st(rg, "R016") == "pass", rg["R016"])
expect("R044 pass (commercial query, alternatives page)", st(rg, "R044") == "pass", rg["R044"])
expect("R032 says alternatives", rg["R032"]["value"] == "alternatives", rg["R032"])
expect("R023 counts question-style headings", rg["R023"]["value"]["question_style"].startswith("2 of") or rg["R023"]["value"]["question_style"].startswith("3 of"), rg["R023"])
# bad page
expect("R002 fail (no dates anywhere)", st(rb, "R002") == "fail", rb["R002"])
expect("R004 fail (no date)", st(rb, "R004") == "fail", rb["R004"])
expect("R035 fail (no H1 and skipped level)", st(rb, "R035") == "fail", rb["R035"])
expect("R056 fail (no canonical)", st(rb, "R056") == "fail", rb["R056"])
expect("R028 fail (no table)", st(rb, "R028") == "fail", rb["R028"])
expect("R076 fail (no JSON-LD)", st(rb, "R076") == "fail", rb["R076"])
expect("R016 fail (no author)", st(rb, "R016") == "fail", rb["R016"])
expect("R033 na (not a comparison page)", st(rb, "R033") == "na", rb["R033"])
expect("R010 info (short page)", st(rb, "R010") == "info", rb["R010"])
# never guessed
expect("R078 unknown (llms.txt not fetched)", st(rg, "R078") == "unknown" and "llms.txt" in rg["R078"]["note"], rg["R078"])
expect("R063 unknown (robots.txt not fetched)", st(rg, "R063") == "unknown", rg["R063"])
expect("R041 unknown (needs rank tracker)", st(rg, "R041") == "unknown", rg["R041"])
expect("R008 needs_llm (judgment)", st(rg, "R008") == "needs_llm", rg["R008"])
expect("R012 unknown when no query", checks_v1.run_all(g, LABELS, {"now": NOW})["R012"]["status"] == "unknown")
# no-check reasons stay no_check
no_check = [k for k, v in LABELS.items() if not k.startswith("_") and v["checker_type"] == "NO CHECK"]
expect("13 NO CHECK reasons -> no_check", len(no_check) == 13 and all(st(rg, k) == "no_check" for k in no_check))
print(f"\n{len(fails)} failed")
sys.exit(1 if fails else 0)
