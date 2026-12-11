"""
Phase 3, stage 3.5 - REDEFINED 2026-12-11: action items, not fix content.

Tj's own correction: don't draft finished fix content (a full article edit,
a full reply). Draft the ACTION ITEM instead - the same shape as his real
CursorClip priority sheet: one row per task, with Priority, Task, Where,
Why, How, and a ready-to-paste Claude prompt. The sheet itself is the goal
to match, not a mockup.

Difference from 3.4 (draft_reasoning.py): 3.4 reasons about ONE citation at
a time. This stage rolls up ALL of a keyword's citations and finds the
pattern - "N competitors got cited via this bucket, for these reasons, and
here's what to do about it" - one action item per bucket, not per citation.

Input (exactly what Tj asked for):
  - Phase 2: data/checks/*.json (competitor, source_type, source_url,
    cited y/n) - read indirectly, via phase 3's saved output below, which
    already carries these facts per citation.
  - Phase 3: data/reasoning/<keyword>/*.json - draft_reasoning.py's saved
    output for every citation on this keyword (bucket, grounded fact,
    my_read). Run `python3 draft_reasoning.py --all` first to build this up.
  - Own pages (new, Tj called this "very crucial"): own_pages.py's fetch
    of CursorClip's own current page for this keyword (Article-bucket
    comparison) and the global homepage/profiles (Technical layer).

Three buckets map 1:1 to source-of-truth-v1.md's own numbered action
sections - read directly from the file (deterministic text extraction,
not a similarity search - there's no ambiguity about which chunk a
bucket's action item should quote, it's a fixed mapping):
  article    -> ### 1.5 What this means for action: on-page and technical
  discussion -> ### 2.4 What this means for action: community and video
  backlink   -> ### 3.4 What this means for action: off-page and authority
(YouTube stays in the discussion bucket, per Tj's explicit call on
2026-12-11 - the doc's own Part 2 covers YouTube, not Part 3.)

Plus one more action item, NOT bucket-based: Technical (own-page/site
fact consistency - price, size, license wording, schema). Always P1,
always present, grounded in the global own-page fetch rather than any
competitor citation.

Priority is a basic rule, not judgment, since the rubric isn't mature
yet (Tj's own words: "just a basic is good, will improve overtime"):
  3+ citations behind a bucket's pattern -> P1
  2 citations                            -> P2
  1 citation                             -> P3
Correctable by hand later; this just needs to be a reasonable starting
order, not a perfect one.

Verifier (Tj's own words, both halves):
  Rule (enforced here, in code): every action item has priority, task,
    where, why, how and ready_prompt all non-empty. FAILs and refuses to
    save otherwise, rather than shipping a half-filled row.
  Judgment (not this script's job): whether the content reads well and
    Tj would actually hand it to a client without pushback - that's
    for him to score, same as every other judgment-verified stage.

Usage:
  python3 draft_action_items.py "<keyword>"
      Builds and prints the action items for one keyword, saves to
      data/action_items/<keyword-slug>.json if the rule-verifier passes.
      Needs data/reasoning/<keyword-slug>/ to already have at least one
      saved file - run `python3 draft_reasoning.py --all` first.
"""

import json
import re
import sys
from pathlib import Path

import check_citations
import own_pages
from draft_reasoning import DRAFT_MODEL, REASONING_DIR, _slug

BASE_DIR = Path(__file__).parent
ACTION_ITEMS_DIR = BASE_DIR / "data" / "action_items"
SOURCE_OF_TRUTH_FILE = BASE_DIR / "source-of-truth" / "v1.md"

ACTION_CHUNK_HEADING = {
    "article": "### 1.5 What this means for action: on-page and technical",
    "discussion": "### 2.4 What this means for action: community and video",
    "backlink": "### 3.4 What this means for action: off-page and authority",
}
BUCKET_TASK_LABEL = {
    "article": "article edit",
    "discussion": "discussion reply / video",
    "backlink": "backlink / brand-mention ask",
}
REQUIRED_FIELDS = ["priority", "task", "where", "why", "how", "ready_prompt"]


def extract_section(heading_line: str) -> str:
    """Return the full body text under this exact '### n.n ...' heading in
    source-of-truth/v1.md, up to the next heading or a '---' rule. Plain
    text extraction, not a similarity search - each bucket maps to exactly
    one fixed action-chunk, so there's nothing to rank."""
    lines = SOURCE_OF_TRUTH_FILE.read_text(encoding="utf-8").splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == heading_line.strip():
            start = i + 1
            break
    if start is None:
        raise ValueError(f"heading not found in {SOURCE_OF_TRUTH_FILE}: {heading_line!r}")
    body = []
    for line in lines[start:]:
        if line.startswith("## ") or line.startswith("### ") or line.strip() == "---":
            break
        body.append(line)
    return "\n".join(body).strip()


def task_text(bucket: str) -> str:
    """Deterministic FALLBACK ONLY: the action-chunk's own first bolded
    lead line. Same text for every keyword that hits this bucket -
    draft_task() below is the real path; this is what it falls back to
    when there isn't enough signal to be specific, or on a FAIL verdict."""
    section = extract_section(ACTION_CHUNK_HEADING[bucket])
    m = re.search(r"\*\*(.+?)\*\*", section)
    return m.group(1).strip() if m else section.splitlines()[0].strip()


TASK_TOOL = {
    "name": "draft_task",
    "description": (
        "Write ONE concrete task sentence for this action item, specific to the real "
        "Why material given - not a restatement of the general background playbook."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "grounded": {
                "type": "boolean",
                "description": (
                    "true only if the Why material (and/or own-page note) actually gives "
                    "enough specific signal to write a task that isn't just generic "
                    "bucket-level advice. false if there isn't - still fill in `task` with "
                    "the single most relevant line from the background playbook instead."
                ),
            },
            "task": {
                "type": "string",
                "description": "One concrete sentence, 25 words or fewer.",
            },
            "based_on": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Which real competitor name(s) from the Why material this task draws "
                    "on, or 'own page' if it's based on the own-page note. Empty if grounded "
                    "is false."
                ),
            },
        },
        "required": ["grounded", "task", "based_on"],
    },
}


def verify_task(result: dict, known_competitors: list[str]) -> str:
    """Basic grounding check for a drafted task - not a literal quote-match
    like 3.4's verify() (a one-line synthesis across several citations
    isn't a single quotable fact), but the model can't claim to be
    grounded in a competitor that was never actually in this bucket's
    citations."""
    based_on = result.get("based_on") or []
    known_lower = {c.lower() for c in known_competitors}
    bogus = [b for b in based_on if b.lower() not in known_lower and b.lower() != "own page"]
    if bogus:
        return f"FAIL (based_on references {bogus!r}, not in this bucket's real citations)"
    if not (result.get("task") or "").strip():
        return "FAIL (empty task)"
    return "PASS"


def draft_task(keyword: str, bucket: str, records: list[dict], why: str, own_page_note: str) -> tuple:
    """The real path for Task: one concrete sentence grounded in the
    bucket's actual Why material, not the static chunk's first line.
    Returns (verdict, result) - same shape as 3.4's reasoning. Needs a
    live API call, same as draft_reasoning.py - no sandbox test for the
    real output, only for verify_task()'s own logic."""
    chunk_text = extract_section(ACTION_CHUNK_HEADING[bucket])
    competitors = sorted({r.get("competitor", "?") for r in records})
    prompt = (
        f"## Task to write\n"
        f'Keyword: "{keyword}". Bucket: {bucket} ({BUCKET_TASK_LABEL[bucket]}).\n\n'
        f"## Why these competitors were cited (already-verified phase-3 reasoning)\n{why}\n\n"
        f"## Our own current page\n{own_page_note}\n\n"
        f"## Background playbook for this bucket (general - don't just restate it)\n{chunk_text}\n\n"
        f"Write ONE concrete task sentence (<=25 words) specific to what's actually in the Why "
        f"material above - not a restatement of the background playbook. If the Why material and "
        f"own-page note don't give enough to be specific, set grounded to false and fall back to "
        f"the single most relevant line from the background playbook instead."
    )
    client = check_citations._get_anthropic_client()
    response = client.messages.create(
        model=DRAFT_MODEL,
        max_tokens=512,
        tools=[TASK_TOOL],
        tool_choice={"type": "tool", "name": "draft_task"},
        messages=[{"role": "user", "content": prompt}],
    )
    tool_block = next(b for b in response.content if b.type == "tool_use")
    result = tool_block.input
    verdict = verify_task(result, competitors)
    return verdict, result


def load_reasoning_for_keyword(keyword: str) -> list[dict]:
    """Every saved phase-3 reasoning record for this keyword - one per
    citation, written by draft_reasoning.py (single-row or --all)."""
    kw_dir = REASONING_DIR / _slug(keyword)
    if not kw_dir.exists():
        return []
    records = []
    for path in sorted(kw_dir.glob("*.json")):
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    return records


def group_by_bucket(records: list[dict]) -> dict:
    buckets = {"article": [], "discussion": [], "backlink": []}
    for r in records:
        b = r.get("bucket")
        if b in buckets:
            buckets[b].append(r)
        # "unknown" bucket records are skipped here - nothing in
        # source-of-truth to template an action from yet.
    return buckets


def priority_for(records: list[dict]) -> str:
    n = len(records)
    if n >= 3:
        return "P1"
    if n == 2:
        return "P2"
    return "P3"


def why_text(records: list[dict], own_page_note: str) -> str:
    lines = []
    for r in records:
        comp = r.get("competitor", "?")
        st = r.get("source_type") or "unknown source"
        my_read = ((r.get("result") or {}).get("my_read") or "").strip()
        if my_read and not my_read.lower().startswith("i don't know"):
            lines.append(f"- {comp} ({st}): {my_read}")
        else:
            lines.append(f"- {comp} ({st}): cited, but phase-3 reasoning couldn't ground a reason yet.")
    return "\n".join(lines) + "\n\n" + own_page_note


def own_page_comparison_note(keyword: str) -> str:
    results = own_pages.fetch_own_pages_for_keyword(keyword)
    if not results:
        return (
            "No own-page URL configured yet for this keyword - add one to "
            "data/own_pages.json so this can compare against what we actually have."
        )
    lines = []
    for r in results:
        if r.get("ok"):
            lines.append(f"Our own page ({r['url']}): fetched ok, {r['word_count']} words.")
        else:
            lines.append(f"Our own page ({r['url']}): fetch failed - {r.get('error')}.")
    return "\n".join(lines)


def where_text(keyword: str, bucket: str) -> str:
    if bucket == "article":
        urls = own_pages.own_page_urls_for_keyword(keyword)
        return urls[0] if urls else "(no own page configured yet - add one to data/own_pages.json)"
    return "(off-site - see Why for which competitor/source to target)"


def ready_prompt(keyword: str, bucket: str, records: list[dict]) -> str:
    competitors = ", ".join(sorted({r.get("competitor", "?") for r in records}))
    label = BUCKET_TASK_LABEL[bucket]
    return (
        f"Write a {label} task for cursorclip.com aimed at the query \"{keyword}\".\n\n"
        f"We make CursorClip, a Mac screen recorder. Say so.\n\n"
        f"Competitors currently cited for this query via this pattern: {competitors}.\n\n"
        f"Use only confirmed facts about CursorClip (price, size, features) - mark anything "
        f"not yet confirmed as [VERIFY]. Do not invent numbers or quotes. Plain, neutral tone, "
        f"no hype.\n\n"
        f"Facts: [paste]"
    )


def build_action_item(keyword: str, bucket: str, records: list[dict]) -> dict:
    note = own_page_comparison_note(keyword)
    why = why_text(records, note)
    competitors = sorted({r.get("competitor", "?") for r in records})

    task_verdict, task_result = draft_task(keyword, bucket, records, why, note)
    if task_verdict == "PASS":
        task = task_result["task"]
        if not task_result.get("grounded"):
            task = f"(generic - not enough signal yet) {task}"
    else:
        # Same discipline as 3.4: never ship a FAILed draft silently -
        # fall back to the deterministic chunk line instead.
        task = f"(fallback - {task_verdict}) {task_text(bucket)}"

    return {
        "bucket": bucket,
        "citation_count": len(records),
        "priority": priority_for(records),
        "task": task,
        "task_verdict": task_verdict,
        "where": where_text(keyword, bucket),
        "why": why,
        "how": extract_section(ACTION_CHUNK_HEADING[bucket]),
        "ready_prompt": ready_prompt(keyword, bucket, records),
    }


def technical_action_item(keyword: str) -> dict:
    """Not bucket-based, not citation-based - our own foundation. Always
    P1, always present, per Tj's GEO framing (Technical is a separate,
    cross-cutting layer, not a 4th citation-pattern bucket)."""
    config = own_pages.load_config()
    missing_profiles = [
        name for name, url in config.get("global", {}).get("off_site_profiles", {}).items() if not url
    ]
    home_results = own_pages.fetch_global_pages()
    home_lines = []
    for r in home_results:
        if r.get("ok"):
            home_lines.append(f"Homepage ({r['url']}): fetched ok, {r['word_count']} words.")
        else:
            home_lines.append(f"Homepage ({r['url']}): fetch failed - {r.get('error')}.")
    why = "\n".join(home_lines) if home_lines else "No global homepage URL configured in data/own_pages.json."
    if missing_profiles:
        why += (
            f"\n\nOff-site profiles not yet configured: {', '.join(missing_profiles)} - "
            f"add their real URLs to data/own_pages.json before this can check them too."
        )
    return {
        "bucket": "technical",
        "citation_count": None,
        "priority": "P1",
        "task": "Confirm and make price, size and free-vs-paid wording match everywhere",
        "where": "Homepage + off-site profiles (AlternativeTo, Peerlist, TrustMRR, BetaList)",
        "why": why,
        "how": (
            "1. Pick the one true price, size and license wording.\n"
            "2. Check it against the homepage and every off-site profile.\n"
            "3. Update anything that doesn't match.\n"
            "4. Add a visible 'checked on [date]' line; re-check after a week."
        ),
        "ready_prompt": (
            "I need a consistency table for CursorClip. Below are the facts on each site "
            "(price, size, license wording). Output: (1) a table of site / what it says / "
            "what is correct; (2) the single canonical wording for each; (3) a ready-to-paste "
            "edit for each profile that doesn't match. Do not guess the correct values; if two "
            "sources disagree, list them under \"Needs confirmation\".\n\n"
            "Canonical facts I confirm: [paste]\nWhat each site says today: [paste]"
        ),
    }


def generate_action_items(keyword: str) -> dict:
    records = load_reasoning_for_keyword(keyword)
    buckets = group_by_bucket(records)
    items = [technical_action_item(keyword)]
    for bucket, recs in buckets.items():
        if recs:
            items.append(build_action_item(keyword, bucket, recs))
    order = {"P1": 0, "P2": 1, "P3": 2}
    items.sort(key=lambda it: (order.get(it["priority"], 9), -(it["citation_count"] or 0)))
    return {"keyword": keyword, "action_items": items}


def verify_action_items(doc: dict) -> str:
    """Rule-based verifier - Tj's own words: 'every query & each with
    priority, task, why, how, and ready Claude prompt filled in.' Content
    quality (the Judgment half) is his to score, not this function's.

    The Technical item is always generated (it doesn't depend on citation
    data), so 'action_items' is never literally empty - the real signal
    that no citation data has been loaded yet is PASS-but-technical-only,
    printed as a NOTE in main() rather than a FAIL, since every field on
    the technical item really is filled in and the rule is satisfied."""
    items = doc.get("action_items") or []
    if not items:
        return "FAIL (no action items at all - this shouldn't happen; the technical item should always be present)"
    for i, item in enumerate(items):
        for field in REQUIRED_FIELDS:
            value = item.get(field)
            if not value or (isinstance(value, str) and not value.strip()):
                return f"FAIL (item {i} [{item.get('bucket')}] missing {field!r})"
    return "PASS"


def save_action_items(doc: dict) -> Path:
    ACTION_ITEMS_DIR.mkdir(parents=True, exist_ok=True)
    path = ACTION_ITEMS_DIR / f"{_slug(doc['keyword'])}.json"
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def print_action_items(doc: dict) -> None:
    print(f"Keyword: {doc['keyword']}\n")
    for item in doc["action_items"]:
        count = item["citation_count"]
        count_note = f", {count} citation(s)" if count is not None else ""
        print(f"[{item['priority']}] {item['task']}  ({item['bucket']}{count_note})")
        print(f"  Where: {item['where']}")
        print("  Why:")
        print("    " + item["why"].replace("\n", "\n    "))
        print("  How:")
        print("    " + item["how"].replace("\n", "\n    "))
        print("  Ready prompt:")
        print("    " + item["ready_prompt"].replace("\n", "\n    "))
        print()


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python3 draft_action_items.py "<keyword>"')
    keyword = sys.argv[1]
    doc = generate_action_items(keyword)
    if all(item["bucket"] == "technical" for item in doc["action_items"]):
        print(
            f"NOTE: no citation-pattern action items for {keyword!r} - only the Technical "
            f"baseline. Run `python3 draft_reasoning.py --all` to build up phase-3 data for "
            f"this keyword first.\n"
        )
    print_action_items(doc)
    verdict = verify_action_items(doc)
    print(f"VERIFIER: {verdict}")
    if verdict == "PASS":
        path = save_action_items(doc)
        print(f"Saved: {path.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
