"""
Phase 3, stage 3.4: draft the reasoning for why a citation happened.

Step 6 of the 9-step plan: the LLM writes 2-3 plain lines from the checks
that fired. Step 7: the verifier (verify() below) is unchanged.

How one citation row is handled:
  1. Row facts (competitor, keyword, source type, source URL) come from
     your real Phase 2 check files, data/checks/prompt<N>_<date>.json.
     Only the newest file per prompt is used, or the one you name with
     --date, so an old day's rows never mix into today's run.
  2. Rows that cannot be explained by the catalogue are answered
     "I don't know" in code, with no LLM call (saves credits, and the
     model can't invent a reason when there is nothing to ground it in):
       - no source URL
       - a google.com redirect link (the real page is unknown)
       - discussion sources (Reddit, YouTube): the 84-reason catalogue
         covers on-page and technical reasons only, and running its
         checks on youtube.com's own HTML would "explain" a video with
         YouTube's canonical tag
       - the page could not be fetched
       - no reason that is usable as a cause passed on the page
  3. Otherwise: fetch the page structure once (fetch_structure.py, step 4,
     cached in data/structure/), re-run all 84 checks on it in code
     (checks_v1.py, step 5 - cheap, no network, and always with THIS
     row's keyword, since R012/R022/R044 depend on the query), keep the
     reasons that PASSED and are usable as a cause (run_checks.
     is_usable_cause: "Cause candidate" label AND Direction "helps" - the
     same rule step 5's contrast() uses), rank by Confidence, and send the
     top MAX_REASONS_IN_PROMPT to the LLM. Every passing reason, cause or
     not, is logged in the saved record.
  4. The page text the LLM reads is the same structure the checks ran on
     (structure["text"]), so the model and the checks see one page, not
     two separate fetches.
  5. The LLM is forced into a tool call. cited_chunk_id and used_chunk_ids
     are restricted (JSON-schema enum) to the reason chunks actually shown,
     so the model can no longer drop the "source-of-truth-v3::" prefix.
     The rubric WHY bar is shown as the writing instruction but is NOT in
     the allowed ids: per locked.md the rubric is never citeable.
  6. verify() checks cited_fact is a real substring of the cited reason's
     text (unchanged since v2). Soft NOTEs (never FAILs) flag a rule id
     named in my_read, more than 3 lines, or a platform the row's own
     source doesn't mention.

Saved to data/reasoning/<keyword>/<competitor>__<source_type>.json.
--all skips a row only if its saved record was made by this same
pipeline for the same URL; records from the old embedding version
(Dec 15/17) are re-run automatically.

Needs: data/corpus_chunks.json (chunk_corpus.py), source-of-truth/
labels-v1.json, ANTHROPIC_API_KEY in .env. No embeddings, no
corpus_index.json, no sentence-transformers.

Usage:
  python3 draft_reasoning.py --list [--date 2026-12-18]
  python3 draft_reasoning.py "<competitor>" "<keyword>" [--date ...] [--refresh]
  python3 draft_reasoning.py --all [--date ...] [--refresh]
      --refresh re-fetches pages AND re-runs rows that already have a
      saved record.
"""

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import check_citations  # load_env() and the Anthropic client, same .env convention
import checks_v1
import run_checks  # load_labels(), load_structure(), save(), is_usable_cause()
from classify_citation import DIRECT_BUCKET_BY_SOURCE_TYPE
from fetch_structure import run_one as fetch_structure_now

BASE_DIR = Path(__file__).parent
CHUNKS_FILE = BASE_DIR / "data" / "corpus_chunks.json"
CHECKS_DIR = BASE_DIR / "data" / "checks"  # phase 2 writes prompt<N>_<date>.json here; run_checks.py writes <url-hash>.json
REASONING_DIR = BASE_DIR / "data" / "reasoning"
ENV_FILE = BASE_DIR / ".env"

PIPELINE = "step6-checks-v1"  # stamped on every saved record; --all re-runs records from any other pipeline
STYLE_CHUNK_ID_SUBSTRING = "why-bar"  # rubric-v1::why-bar: shown as instruction, never citeable (locked.md)
PAGE_WORD_LIMIT = 600
VALUE_CHAR_LIMIT = 200
MAX_REASONS_IN_PROMPT = 3  # "all are logged, only the top 2-3 go into the written reason"
DRAFT_MODEL = os.environ.get("REASONING_MODEL", "claude-haiku-5-5")
CONF_RANK = {"High": 0, "Medium-High": 1, "Medium": 2, "Low-Medium": 3, "Low": 4}
CHECK_FILE_RE = re.compile(r"^prompt(\d+)_(\d{4}-\d{2}-\d{2})\.json$")
RULE_ID_RE = re.compile(r"\bR\d{3}\b")
IDK = "I don't know"
VERSIONS = {"rubric_version": None, "source_version": None}  # set by load_chunks()

PLATFORM_TERMS = [
    "reddit", "youtube", "quora", "microsoft community",
    "stack exchange", "stackexchange", "forum", "discord", "tiktok",
]

FALLBACK_ROW = {
    "competitor": "OBS Studio",
    "source_url": None,
    "source_type": "discussion_thread",
    "keyword": "best screen recorder for mac",
}


# ------------------------------------------------------------------ rows

def check_files(date: str | None = None) -> list[Path]:
    """Phase 2 check files to read: for each prompt, the file for `date`
    if given, else the newest one. Ignores run_checks.py's url-hash files
    that share the folder."""
    if not CHECKS_DIR.exists():
        return []
    by_prompt: dict[str, list[tuple[str, Path]]] = {}
    for p in CHECKS_DIR.glob("prompt*_*.json"):
        m = CHECK_FILE_RE.match(p.name)
        if m:
            by_prompt.setdefault(m.group(1), []).append((m.group(2), p))
    picked = []
    for _, files in sorted(by_prompt.items(), key=lambda kv: int(kv[0])):
        if date:
            picked += [p for d, p in files if d == date]
        else:
            picked.append(max(files)[1])
    return picked


def iter_all_rows(date: str | None = None):
    for path in check_files(date):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        keyword = data.get("keyword")
        candidates = (data.get("competitors") or []) + (data.get("known_competitors_named") or [])
        for c in candidates:
            if not c.get("name"):
                continue
            yield {
                "competitor": c["name"],
                "source_url": c.get("source_url"),
                "source_type": c.get("source_type"),
                "keyword": keyword,
                "recurring": c.get("recurring"),
                "_found_in_file": path.name,
            }


def find_citation_row(keyword: str, competitor: str, date: str | None = None):
    for row in iter_all_rows(date):
        if row["keyword"] == keyword and row["competitor"].strip().lower() == competitor.strip().lower():
            return row
    return None


def list_all_rows(date: str | None = None) -> None:
    files = check_files(date)
    if not files:
        print(f"No phase 2 check files found in {CHECKS_DIR}" + (f" for {date}" if date else "") + ".")
        return
    print("Reading: " + ", ".join(p.name for p in files))
    for row in iter_all_rows(date):
        print(f"  keyword={row['keyword']!r:40s} competitor={row['competitor']!r:28s} "
              f"source_type={row['source_type']!r:22s} url={'yes' if row['source_url'] else 'none'}")


# ------------------------------------------------------------------ cache

def _slug(text: str) -> str:
    text = (text or "unknown").strip().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "unknown"


def reasoning_cache_path(row: dict) -> Path:
    return REASONING_DIR / _slug(row["keyword"]) / f"{_slug(row['competitor'])}__{_slug(row.get('source_type'))}.json"


def is_current(row: dict) -> bool:
    """Saved record exists, was made by this pipeline, for this same URL."""
    p = reasoning_cache_path(row)
    if not p.exists():
        return False
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    if str(rec.get("verdict", "")).startswith("FAIL"):
        return False  # a failed row is always re-run; passed rows stay saved
    return rec.get("pipeline") == PIPELINE and rec.get("source_url") == row.get("source_url")


def save_reasoning(row: dict, out: dict) -> Path:
    path = reasoning_cache_path(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "pipeline": PIPELINE,
        "model": DRAFT_MODEL if out["llm_called"] else None,
        **VERSIONS,
        "competitor": row["competitor"],
        "keyword": row["keyword"],
        "source_type": row.get("source_type"),
        "source_url": row.get("source_url"),
        "check_file": row.get("_found_in_file"),
        "bucket": out["bucket"],
        "page_fetch_ok": out["page_ok"],
        "page_fetch_error": out["page_error"],
        "llm_called": out["llm_called"],
        "skip_reason": out["skip_reason"],
        "verdict": out["verdict"],
        "retried": out.get("retried", False),
        "first_attempt": out.get("first_attempt"),
        "notes": out["notes"],
        "result": out["result"],
        "all_passed_reasons": [
            {"id": r["id"], "reason": r["reason"], "confidence": r["confidence"],
             "usable_as_cause": r["usable_as_cause"], "sent_to_llm": r["sent_to_llm"]}
            for r in out["passed"]
        ],
    }
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


# ------------------------------------------------------------------ corpus

def load_chunks() -> dict:
    """chunk_id -> chunk, from chunk_corpus.py's output (no embeddings needed)."""
    if not CHUNKS_FILE.exists():
        raise SystemExit(f"Missing {CHUNKS_FILE}. Run chunk_corpus.py first.")
    chunks = {c["chunk_id"]: c for c in json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))}
    VERSIONS["rubric_version"] = version_of(chunks, "rubric-")
    VERSIONS["source_version"] = version_of(chunks, "source-of-truth-")
    return chunks


def version_of(chunks_by_id: dict, prefix: str) -> str | None:
    """"rubric-v1@1a2b3c4d": the file's version name plus a fingerprint of the
    text actually loaded, so an edit without a rename still shows up."""
    ids = sorted(cid for cid in chunks_by_id if cid.startswith(prefix))
    if not ids:
        return None
    text = "\n".join(cid + "\n" + chunks_by_id[cid]["text"] for cid in ids)
    return f"{ids[0].split('::')[0]}@{hashlib.sha256(text.encode('utf-8')).hexdigest()[:8]}"


def reason_chunks_by_reason_id(chunks_by_id: dict) -> dict:
    """reason_id ("R001") -> chunk. Check results and labels are keyed by
    reason_id; verify() and cited_chunk_id use chunk_id."""
    return {c["reason_id"]: c for c in chunks_by_id.values() if c.get("kind") == "reason"}


def find_style_chunk(chunks_by_id: dict):
    return next((c for cid, c in chunks_by_id.items() if STYLE_CHUNK_ID_SUBSTRING in cid), None)


def resolve_bucket(source_type: str | None) -> str:
    return DIRECT_BUCKET_BY_SOURCE_TYPE.get(source_type, "article")


# ------------------------------------------------------------------ step 5 -> step 6

def get_structure(url: str, refresh: bool) -> dict:
    return fetch_structure_now(url) if refresh else run_checks.load_structure(url)


def passed_reasons(check_results: dict, reason_chunks: dict) -> list:
    """Every reason whose check PASSED, cause-usable ones first, then by
    Confidence. Non-cause passes (gates, guards, context) are kept for the
    log but never sent to the LLM."""
    rows = []
    for rid, r in check_results.items():
        if r.get("status") != "pass":
            continue
        meta = reason_chunks.get(rid, {})
        rows.append({
            "id": rid,
            "reason": r.get("reason", rid),
            "value": r.get("value"),
            "note": r.get("note"),
            "usable_as_cause": run_checks.is_usable_cause(r, meta),
            "confidence": meta.get("confidence", "?"),
            "direction": meta.get("direction", "?"),
            "sent_to_llm": False,
        })
    rows.sort(key=lambda r: (not r["usable_as_cause"], CONF_RANK.get(r["confidence"], 5), r["id"]))
    for r in [x for x in rows if x["usable_as_cause"]][:MAX_REASONS_IN_PROMPT]:
        r["sent_to_llm"] = True
    return rows


def skip_reason_before_fetch(row: dict, bucket: str) -> str | None:
    url = row.get("source_url")
    if not url:
        return "no source URL"
    if (urlparse(url).hostname or "").endswith("google.com"):
        return "google.com redirect link - the real cited page is unknown"
    if bucket == "discussion":
        return "discussion source - the 84-reason catalogue covers on-page/technical reasons only"
    return None


# ------------------------------------------------------------------ prompt + tool

def build_tool(allowed_ids: list[str]) -> dict:
    """Tool schema for this one call. cited_chunk_id / used_chunk_ids may
    only be one of the reason chunk ids shown (or empty), so the model
    cannot shorten or invent an id."""
    return {
        "name": "draft_reasoning",
        "description": (
            "Write why this citation happened, grounded only in the reasons below "
            "that passed their check on this page. Never invent a reason. 2 short "
            "lines by default, 3 only if needed, never more. Never name a rule id "
            "(like R001) in my_read."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "grounded": {
                    "type": "boolean",
                    "description": (
                        "true only if at least one reason below genuinely explains this "
                        "citation. If false, cited_fact and cited_chunk_id must be empty "
                        f"strings, used_chunk_ids empty, and my_read exactly \"{IDK}\"."
                    ),
                },
                "cited_fact": {
                    "type": "string",
                    "description": (
                        "A short quote copied EXACTLY, word for word, from the REASON TEXT of "
                        "the chunk named in cited_chunk_id. Never from the page text or the "
                        "'what the check found' line, and never shortened or reworded. "
                        "Empty if grounded is false."
                    ),
                },
                "cited_chunk_id": {"type": "string", "enum": allowed_ids + [""]},
                "my_read": {
                    "type": "string",
                    "description": (
                        "2 short lines (3 max), plain language, no filler, no rule ids. Tie "
                        "what this page actually does (the check findings) to why that gets "
                        f"it cited for this keyword. If grounded is false: exactly \"{IDK}\"."
                    ),
                },
                "used_chunk_ids": {"type": "array", "items": {"type": "string", "enum": allowed_ids}},
            },
            "required": ["grounded", "cited_fact", "cited_chunk_id", "my_read", "used_chunk_ids"],
        },
    }


def _short(v) -> str:
    t = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return t if len(t) <= VALUE_CHAR_LIMIT else t[: VALUE_CHAR_LIMIT - 1] + "…"


def build_prompt(row: dict, bucket: str, structure: dict, sent: list, reason_chunks: dict, style_chunk) -> str:
    words = (structure.get("text") or "").split()
    lines = [
        "## Citation to explain",
        f"- Competitor: {row['competitor']}",
        f"- Keyword: {row['keyword']}",
        f"- Source type: {row.get('source_type') or 'unknown'}",
        f"- Source URL: {row['source_url']}",
        f"- Bucket: {bucket}",
        "",
        "## The cited page (same fetch the checks ran on)",
        f"Title: {structure.get('title')}",
        f"Text (first {min(len(words), PAGE_WORD_LIMIT)} of {len(words)} words):",
        " ".join(words[:PAGE_WORD_LIMIT]) or "(no main text extracted)",
        "",
        "## QUOTE RULE (read before answering)",
        "cited_fact must be copied word for word from the REASON TEXT of one reason below.",
        "It must NOT come from the cited page text above, and NOT from the 'What the check found' lines.",
        "Those two only help you write my_read. Do not shorten, reword or merge sentences in the quote.",
        "Pick one whole sentence or phrase that appears exactly in the REASON TEXT of the chunk you cite.",
        "",
        f"## Reasons whose check PASSED on this page and can be a cause (top {len(sent)}, strongest first)",
    ]
    for r in sent:
        chunk = reason_chunks[r["id"]]
        lines += [
            f"### chunk_id: {chunk['chunk_id']}  (confidence {r['confidence']})",
            f"What the check found on this page (evidence about the page - NEVER quote this): {_short(r['value'])}"
            + (f" ({r['note']})" if r.get("note") else ""),
            "REASON TEXT (cited_fact must be copied exactly from here):",
            chunk["text"],
            "",
        ]
    if style_chunk:
        lines += [
            "## How to write it (instruction only - never quote or cite this)",
            style_chunk["text"],
        ]
    return "\n".join(lines)


# ------------------------------------------------------------------ verifier (step 7: unchanged)

def normalize(text: str) -> str:
    """Forgiving normalization for substring-matching a quote against a
    chunk's real text: collapses whitespace, lowercases, and flattens a
    few punctuation variants a model commonly swaps when "copying" text
    (curly quotes, em/en dashes) so those don't cause a false FAIL."""
    text = text.replace("“", '"').replace("”", '"')
    text = text.replace("‘", "'").replace("’", "'")
    text = text.replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def verify(result: dict, allowed_ids: set, chunks_by_id: dict) -> str:
    """The verifier, enforced in code rather than just asked for in the
    prompt. UNCHANGED since v2 - step 7 of the 9-step plan is "verifier
    unchanged" and this is it. Returns a human-readable verdict string
    starting with PASS or FAIL.

    Key check (v2): cited_fact must be an actual substring of the chunk
    it claims to be quoted from - not just a reference to a real
    chunk_id. That's what catches a claim that sounds sourced but isn't:
    citing a real chunk is easy to fake, quoting it verbatim and having
    that quote actually be checkable in code is much harder to fake."""
    grounded = result.get("grounded")
    cited_fact = (result.get("cited_fact") or "").strip()
    cited_chunk_id = (result.get("cited_chunk_id") or "").strip()
    my_read = (result.get("my_read") or "").strip()
    used_ids = result.get("used_chunk_ids") or []

    if grounded is False:
        if my_read.lower().startswith("i don't know"):
            return "PASS"
        return 'FAIL (grounded=false but my_read isn\'t "I don\'t know")'

    # grounded == True from here
    if not cited_fact:
        return "FAIL (grounded=true but cited_fact is empty)"
    if cited_chunk_id not in allowed_ids:
        return f"FAIL (cited_chunk_id '{cited_chunk_id}' was never shown to it)"

    chunk_text = chunks_by_id.get(cited_chunk_id, "")
    if normalize(cited_fact) not in normalize(chunk_text):
        return "FAIL (cited_fact is not an actual quote from cited_chunk_id - likely fabricated)"

    if not used_ids:
        return "FAIL (grounded=true but used_chunk_ids is empty)"
    bad = [cid for cid in used_ids if cid not in allowed_ids]
    if bad:
        return f"FAIL (referenced chunk_id(s) never shown to it: {bad})"

    return "PASS"


# ------------------------------------------------------------------ soft notes (never FAIL)

def soft_notes(row: dict, result: dict) -> list[str]:
    notes = []
    my_read = result.get("my_read") or ""
    ids = RULE_ID_RE.findall(my_read)
    if ids:
        notes.append(f"my_read names rule id(s) {sorted(set(ids))} - the WHY bar says never")
    n_lines = len([s for s in re.split(r"(?<=[.!?])\s+|\n", my_read.strip()) if s.strip()])
    if n_lines > 3:
        notes.append(f"my_read is {n_lines} sentences - the WHY bar says 2, 3 max")
    known = f"{row.get('source_url') or ''} {row.get('source_type') or ''}".lower()
    text = f"{result.get('cited_fact', '')} {my_read}".lower()
    terms = [t for t in PLATFORM_TERMS if t in text and t not in known]
    if terms:
        notes.append(f"mentions {terms}, which this row's own source doesn't show")
    return notes


# ------------------------------------------------------------------ one row

def idk_result() -> dict:
    return {"grounded": False, "cited_fact": "", "cited_chunk_id": "", "my_read": IDK, "used_chunk_ids": []}


def run_one_row(row: dict, labels: dict, reason_chunks: dict, style_chunk, refresh: bool, show_prompt: bool = False) -> dict:
    bucket = resolve_bucket(row.get("source_type"))
    out = {"bucket": bucket, "page_ok": False, "page_error": None, "llm_called": False,
           "skip_reason": None, "passed": [], "notes": [], "result": idk_result()}

    out["skip_reason"] = skip_reason_before_fetch(row, bucket)
    structure = None
    if out["skip_reason"] is None:
        try:
            structure = get_structure(row["source_url"], refresh)
            out["page_ok"] = True
        except Exception as e:  # noqa: BLE001 - any fetch error means no page to reason about
            out["page_error"] = f"{type(e).__name__}: {e}"
            out["skip_reason"] = "page could not be fetched"

    if structure is not None:
        results = checks_v1.run_all(structure, labels, {"query": row["keyword"]})
        run_checks.save(row["source_url"], row["keyword"], results)
        out["passed"] = passed_reasons(results, reason_chunks)
        if not any(r["sent_to_llm"] for r in out["passed"]):
            out["skip_reason"] = "no reason usable as a cause passed on this page"

    sent = [r for r in out["passed"] if r["sent_to_llm"]]
    allowed = [reason_chunks[r["id"]]["chunk_id"] for r in sent]
    text_by_id = {reason_chunks[r["id"]]["chunk_id"]: reason_chunks[r["id"]]["text"] for r in sent}

    if out["skip_reason"] is None:
        prompt = build_prompt(row, bucket, structure, sent, reason_chunks, style_chunk)
        if show_prompt:
            print("=" * 70 + "\nPROMPT SENT TO CLAUDE\n" + "=" * 70 + f"\n{prompt}\n" + "=" * 70 + "\n")
        response = check_citations._get_anthropic_client().messages.create(
            model=DRAFT_MODEL,
            max_tokens=1024,
            tools=[build_tool(allowed)],
            tool_choice={"type": "tool", "name": "draft_reasoning"},
            messages=[{"role": "user", "content": prompt}],
        )
        out["llm_called"] = True
        block = next((b for b in response.content if b.type == "tool_use"), None)
        if block is None:
            out["verdict"] = f"FAIL (no tool call returned, stop_reason={response.stop_reason})"
            return out
        out["result"] = block.input
        verdict = verify(out["result"], set(allowed), text_by_id)

        # One retry on a failed quote, telling the model exactly what was wrong.
        # verify() is unchanged: it judges the retry the same way as the first try.
        if verdict.startswith("FAIL"):
            out["first_attempt"] = {"verdict": verdict, "result": out["result"]}
            feedback = (
                prompt
                + "\n\n## YOUR PREVIOUS ANSWER WAS REJECTED\n"
                + f"Reason: {verdict}\n"
                + f"You quoted: \"{out['result'].get('cited_fact', '')}\"\n"
                + "That text is not an exact quote from the REASON TEXT of the chunk you cited. "
                + "Answer again. Copy a sentence or phrase exactly as written from the REASON TEXT "
                + "(not the page, not the check finding). If no sentence fits, set grounded=false."
            )
            retry = check_citations._get_anthropic_client().messages.create(
                model=DRAFT_MODEL,
                max_tokens=1024,
                tools=[build_tool(allowed)],
                tool_choice={"type": "tool", "name": "draft_reasoning"},
                messages=[{"role": "user", "content": feedback}],
            )
            out["retried"] = True
            rblock = next((b for b in retry.content if b.type == "tool_use"), None)
            if rblock is not None:
                out["result"] = rblock.input
                verdict = verify(out["result"], set(allowed), text_by_id)
        out["notes"] = soft_notes(row, out["result"])
        out["verdict"] = verdict
        return out

    out["verdict"] = verify(out["result"], set(allowed), text_by_id)
    return out


# ------------------------------------------------------------------ CLI

def main():
    ap = argparse.ArgumentParser(description="Phase 3: why was this competitor cited? (step 6)")
    ap.add_argument("names", nargs="*", help='"<competitor>" "<keyword>"')
    ap.add_argument("--list", "-l", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--date", help="phase 2 run date to read, e.g. 2026-12-18 (default: newest per prompt)")
    ap.add_argument("--refresh", action="store_true", help="re-fetch pages and re-run rows already saved")
    args = ap.parse_args()

    if args.list:
        list_all_rows(args.date)
        return

    check_citations.load_env(ENV_FILE)
    chunks_by_id = load_chunks()
    reason_chunks = reason_chunks_by_reason_id(chunks_by_id)
    style_chunk = find_style_chunk(chunks_by_id)
    labels = run_checks.load_labels()
    print(f"{len(reason_chunks)} reasons, style: {style_chunk['chunk_id'] if style_chunk else 'MISSING'}, model: {DRAFT_MODEL}\n")

    if args.all:
        run_all(labels, reason_chunks, style_chunk, args.date, args.refresh)
        return

    if len(args.names) >= 2:
        competitor, keyword = args.names[0], args.names[1]
    else:
        competitor, keyword = FALLBACK_ROW["competitor"], FALLBACK_ROW["keyword"]
    row = find_citation_row(keyword, competitor, args.date)
    if row is None:
        row = {**FALLBACK_ROW, "competitor": competitor, "keyword": keyword}
        print(f"NOTE: no real row for {competitor!r} / {keyword!r} - using a stand-in with no URL.\n")
    print(f"Row: {row}\n")

    out = run_one_row(row, labels, reason_chunks, style_chunk, args.refresh, show_prompt=True)

    print(f"Page: {'ok' if out['page_ok'] else (out['page_error'] or 'not fetched')}")
    print(f"Passed reasons: {len(out['passed'])} (* = sent to the LLM)")
    for r in out["passed"]:
        tag = "*" if r["sent_to_llm"] else ("cause" if r["usable_as_cause"] else "     ")
        print(f"  {tag:5} {r['id']} [{r['confidence']}] {r['reason'][:70]}")
    if out["skip_reason"]:
        print(f"\nNo LLM call: {out['skip_reason']}")
    res = out["result"]
    print(f"\nVERIFIER: {out['verdict']}")
    print(f"Cited fact: \"{res.get('cited_fact') or ''}\"  (from {res.get('cited_chunk_id') or '(none)'})")
    print(f"My read: {(res.get('my_read') or '').strip()}")
    print(f"Used chunks: {res.get('used_chunk_ids') or []}")
    for n in out["notes"]:
        print(f"NOTE: {n}")
    print(f"\nSaved: {save_reasoning(row, out).relative_to(BASE_DIR)}")


def run_all(labels: dict, reason_chunks: dict, style_chunk, date: str | None, refresh: bool) -> None:
    rows = list(iter_all_rows(date))
    if not rows:
        print(f"No rows found in {CHECKS_DIR}" + (f" for {date}" if date else "") + ".")
        return
    print("Reading: " + ", ".join(sorted({r['_found_in_file'] for r in rows})) + "\n")
    ran = skipped = failed = llm = 0
    for row in rows:
        label = f"{row['keyword']!r:32s} {row['competitor']!r}"
        if not refresh and is_current(row):
            skipped += 1
            print(f"  skip (saved)  {label}")
            continue
        try:
            out = run_one_row(row, labels, reason_chunks, style_chunk, refresh)
            save_reasoning(row, out)
            ran += 1
            llm += out["llm_called"]
            why = f"no LLM: {out['skip_reason']}" if out["skip_reason"] else f"{sum(r['sent_to_llm'] for r in out['passed'])} reasons sent"
            note = f"  [{len(out['notes'])} note(s)]" if out["notes"] else ""
            if out.get("retried"):
                note += "  [retried]"
            print(f"  {out['verdict'][:50]:50s} [{out['bucket']:<10}] {label}  ({why}){note}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {type(e).__name__}: {e}   {label}")
    print(f"\n{len(rows)} rows: {ran} run ({llm} LLM calls), {skipped} already saved, {failed} errored.")
    print(f"Saved under {REASONING_DIR.relative_to(BASE_DIR)}/")


if __name__ == "__main__":
    main()
