#!/usr/bin/env python3
"""
Stage 2.7 — Citely AEO check loop.

Reads tracked keywords from the Prompt table (data/prompts.json — a stand-in
file for now; swap this loader for a real DB read later and nothing else
in this script changes), calls the DataForSEO Google Organic Live Advanced
endpoint once per keyword, and records whether an AI Overview appeared and
whether our brand was named in it.

This script does the Address/Action/Key/Package request DataForSEO's docs
describe: Address = the live/advanced URL below, Action = POST (it's a
Create — Live mode tells Google's SERP to generate fresh, so this is a
"Generate is Create" case even though it feels like reading a result),
Key = HTTP Basic Auth built from DATAFORSEO_LOGIN/DATAFORSEO_PASSWORD,
Package = the JSON body in build_request_body().

Usage:
    python3 check_citations.py
"""

import base64
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import anthropic
import requests

# --- config -----------------------------------------------------------

BASE_DIR = Path(__file__).parent
PROMPTS_FILE = BASE_DIR / "data" / "prompts.json"
CHECKS_DIR = BASE_DIR / "data" / "checks"
REPORT_FILE = BASE_DIR / "data" / "report.json"  # stand-in for the Report table — just a started_at for now
ENV_FILE = BASE_DIR / ".env"

# Cadence (stages 2.12/2.13): daily for the report's first 7 days, weekly
# after. The number here IS the switch point — change it in one place.
CADENCE_SWITCH_DAY = 7

API_URL = "https://api.dataforseo.com/v3/serp/google/organic/live/advanced"

# The brand we're checking for. Change this in one place if it ever changes.
BRAND_NAME = "CursorClip"

# Known competitors to watch for by name — a reliable, exact-match signal
# (same technique as the CursorClip named=Yes/No check, just for a list).
# This is the trustworthy number; the bold-bullet extraction below is for
# *discovering* names not yet on this list, not for the official count.
# Seeded from what's shown up in testing so far — update this as the real
# competitor set for CursorClip gets defined.
KNOWN_COMPETITORS = [
    "Loom", "Tella", "Screen Studio", "OBS Studio", "Cap", "Camtasia",
    "Descript", "ScreenPal", "MotionShine", "Borumi", "FocuSee",
    "Cursorful", "OpenScreen", "Screenhance Studio",
]

# Locked settings, matching what was hand-verified in the Playground.
LOCATION_NAME = "United States"
LANGUAGE_CODE = "en"
DEVICE = "desktop"
OS = "macos"
DEPTH = 10

# Stages 2.10/2.11 (competitor + source extraction, source-type classification)
# run through this model instead of regex. Haiku is plenty for "read this
# paragraph, point at a citation from this closed list" — it's a reading
# task, not a reasoning task. Override via env if you want to try a
# different one.
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")

# --- stage 2.10/2.11 classification rules -------------------------------
# Competitor = a tool/domain *named inside the AI Overview answer itself*
# (each bullet Google generated). Source = the link that bullet cites.
# Source type is a best-guess label — this is a PRD "Judgment" stage, so
# treat "unknown" as "look at it yourself", not a bug.

YOUTUBE_SOURCE_NAMES = {"youtube"}

DISCUSSION_SOURCE_NAMES = {
    "reddit", "hacker news", "quora", "stackoverflow", "indie hackers",
    "product hunt discussion", "dev.to", "hashnode", "designer news",
}

# Sites whose whole purpose is comparing/listing tools — classify as a
# roundup no matter how the title is worded.
KNOWN_ROUNDUP_SOURCES = {
    "g2", "g2crowd", "capterra", "trustradius", "slant",
    "alternativeto", "saashub", "product hunt",
}

ROUNDUP_SIGNALS = (
    "alternative", " vs ", "vs.", "best ", "top ", "review", "comparison",
    "compare", "guide", "picks", "roundup",
)
ROUNDUP_TITLE_PATTERNS = (
    re.compile(r"\b\d+\s+(best|top)\b"),   # "12 Best Tella Alternatives", "Top 10 ..."
    re.compile(r"\btop\s*\d+\b"),          # "Top10 ..."
)

SOURCE_TYPE_LABELS = {
    "vendor_blog": "Vendor Blog",
    "third_party_roundup": "Third-Party Roundup",
    "discussion_thread": "Discussion Thread",
    "youtube_video": "YouTube Video",
    "unknown": "Unknown",
}


# --- tiny .env loader (no extra dependency needed) ---------------------

def load_env(path: Path) -> None:
    """Load KEY=VALUE lines from a .env file into os.environ, if present."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


# --- Prompt table (stand-in: JSON file; swap for a real DB read later) -

def load_prompts() -> list[dict]:
    with open(PROMPTS_FILE) as f:
        return json.load(f)


# --- DataForSEO call -----------------------------------------------------

def get_auth_header() -> dict:
    # Prefer a pre-encoded Base64 token (DataForSEO's API Access page shows
    # this directly as "Base64 format" — login:password already encoded).
    token = os.environ.get("DATAFORSEO_AUTH_B64")
    if not token:
        login = os.environ.get("DATAFORSEO_LOGIN")
        password = os.environ.get("DATAFORSEO_PASSWORD")
        if not login or not password:
            sys.exit(
                "Missing DATAFORSEO_AUTH_B64 (or DATAFORSEO_LOGIN/DATAFORSEO_PASSWORD).\n"
                "Add one of these to .env (see .env.example) and try again."
            )
        token = base64.b64encode(f"{login}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def build_request_body(keyword: str) -> list[dict]:
    # DataForSEO's Live endpoints take a JSON array of task objects —
    # one call can batch several keywords, but we send one at a time here
    # so each keyword's cost and status are easy to see on their own.
    return [
        {
            "keyword": keyword,
            "location_name": LOCATION_NAME,
            "language_code": LANGUAGE_CODE,
            "device": DEVICE,
            "os": OS,
            "depth": DEPTH,
            "load_async_ai_overview": True,
        }
    ]


def call_dataforseo(keyword: str) -> dict:
    headers = get_auth_header()
    body = build_request_body(keyword)
    response = requests.post(API_URL, headers=headers, json=body, timeout=60)
    response.raise_for_status()
    return response.json()


# --- parsing the response ----------------------------------------------

def extract_ai_overview_item(api_response: dict) -> dict | None:
    """Return the 'ai_overview' item from the response, or None if absent.

    The real DataForSEO API wraps each call's result inside a "tasks" array
    (api_response["tasks"][0]["result"][0]["items"]). The Playground's "copy
    JSON" button shows only that inner task object, without the "tasks"
    wrapper (api_response["result"][0]["items"]) — which is the shape the
    earlier hand-pasted examples had. Support both shapes.
    """
    try:
        if "tasks" in api_response:
            items = api_response["tasks"][0]["result"][0]["items"]
        else:
            items = api_response["result"][0]["items"]
    except (KeyError, IndexError, TypeError):
        return None
    for item in items:
        if item.get("type") == "ai_overview":
            return item
    return None


def _collect_haystacks(ai_overview_item: dict, include_references: bool = True) -> list[str]:
    """Every text-bearing field of the ai_overview item, and its nested
    elements/references — shared by brand_is_named() and
    find_known_competitors(), both of which are just "is this exact
    string anywhere in here" checks.

    include_references=False restricts this to the VISIBLE answer text
    only (markdown/title/text of the overview and its bullets) — skips
    references[].source/title/text, which name the SITE CITING something,
    not necessarily a recommended tool. (Caught a real false positive:
    "Borumi" matched only because Borumi's site wrote a "Tella vs Loom"
    comparison that got cited — Borumi wasn't actually named as an
    alternative in the answer itself.) brand_is_named() still wants the
    full set — our own brand getting cited as a source is still a
    meaningful win — so this only narrows find_known_competitors().
    """
    haystacks: list[str] = [ai_overview_item.get("markdown") or ""]

    for element in ai_overview_item.get("items") or []:
        haystacks.append(element.get("title") or "")
        haystacks.append(element.get("text") or "")
        haystacks.append(element.get("markdown") or "")
        if include_references:
            for ref in element.get("references") or []:
                haystacks.append(ref.get("source") or "")
                haystacks.append(ref.get("title") or "")
                haystacks.append(ref.get("text") or "")
            for link in element.get("links") or []:
                haystacks.append(link.get("title") or "")

    if include_references:
        for ref in ai_overview_item.get("references") or []:
            haystacks.append(ref.get("source") or "")
            haystacks.append(ref.get("title") or "")
            haystacks.append(ref.get("text") or "")

    return haystacks


def brand_is_named(ai_overview_item: dict, brand_name: str) -> bool:
    """Is our own brand mentioned anywhere in this AI Overview?"""
    needle = brand_name.lower()
    return any(needle in h.lower() for h in _collect_haystacks(ai_overview_item))


def find_known_competitors(
    ai_overview_item: dict,
    competitor_names: list[str],
    discovered_competitors: list[dict] | None = None,
    keyword: str | None = None,
) -> list[dict]:
    """
    Which names from KNOWN_COMPETITORS show up in the VISIBLE answer text
    of this AI Overview? This is the reliable count — exact match against
    a list you control, not a guess at what counts as "a real product"
    (that's what the bold-bullet extraction is for: finding names not on
    this list yet). Deliberately excludes citing-source names (a known
    competitor whose site merely wrote a comparison article elsewhere
    isn't "named as an alternative" here) — see _collect_haystacks().

    Each match carries the three non-negotiable fields (name, source_type,
    source_url) by reusing the discovery extraction's data when that same
    name turned up there too. If a known name matched ONLY via the broad
    text search — e.g. mentioned in the intro paragraph, never its own
    bullet — there's no structured citation to attach, so those fields
    come back None/"unknown" rather than a guess.

    Your own search keyword will often match too (e.g. searching "tella
    alternative" surfaces "Tella" in the answer's own framing text) —
    that's expected, not a bug; it's not a competitor citation. Flagged via
    is_search_keyword so callers can tell "no citation, might be a real
    gap" apart from "no citation because this is just the word you
    searched for" instead of printing both the same way.
    """
    haystacks_lower = [h.lower() for h in _collect_haystacks(ai_overview_item, include_references=False)]
    discovered_by_name = {c["name"].lower(): c for c in (discovered_competitors or [])}
    keyword_norm = _norm(keyword) if keyword else ""

    matches = []
    for name in competitor_names:
        if not any(name.lower() in h for h in haystacks_lower):
            continue
        name_norm = _norm(name)
        # length-guarded so a short known-competitor name can't false-positive
        # against an unrelated keyword that happens to contain those letters
        is_search_keyword = bool(keyword_norm) and len(name_norm) >= 3 and name_norm in keyword_norm
        found = discovered_by_name.get(name.lower())
        if found:
            matches.append({
                "name": name,
                "source_type": found["source_type"],
                "source_type_label": found["source_type_label"],
                "source_url": found["source_url"],
                "is_search_keyword": is_search_keyword,
            })
        else:
            matches.append({
                "name": name,
                "source_type": "unknown",
                "source_type_label": SOURCE_TYPE_LABELS["unknown"],
                "source_url": None,  # mentioned in running text, no distinct citation to point to
                "is_search_keyword": is_search_keyword,
            })
    return matches


# --- stage 2.10: extract competitor + source ----------------------------
#
# Real DataForSEO shape (confirmed against a live response, not the
# Playground sample): an "ai_overview_element"'s `title` is a SECTION
# HEADING ("Quick Async Sharing & Cross-Device Recording"), not a tool
# name. The actual named tools are bold spans inside that element's own
# `markdown`, each written as a bullet: "- **Loom** : description...".
#
# Each bold name is followed by footnote markers like [[1]](url)[[2]](url).
# Those URLs match, string-for-string, an entry in that same element's
# `references` list — so we look the URL up there to get the citing
# source's name/title. `domain` on every reference is just "google.com"
# (DataForSEO wraps every link in a redirect), so it's useless for
# classification; `references[].source` (a publisher name DataForSEO
# already extracted, e.g. "Loom", "Zapier", "ScreenKite") is what we use
# instead.

def _norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _domain_root(domain: str | None) -> str:
    """'cap.so' -> 'cap', 'screenhance.io' -> 'screenhance' — strip the TLD
    before comparing a bare domain to a tool name."""
    if not domain:
        return ""
    return _norm(domain.split(".")[0])


def classify_source_type(
    source_name: str | None,
    source_title: str | None,
    competitor_name: str,
    inline_domain: str | None = None,
) -> str:
    """
    Stage 2.11 — best-guess label for where a citation came from. Returns
    one of SOURCE_TYPE_LABELS' keys. This is a PRD "Judgment" stage —
    "unknown" means look at it yourself, not a bug.
    """
    source_lower = (source_name or "").lower()
    title_lower = (source_title or "").lower()
    name_norm = _norm(competitor_name)

    if any(y in source_lower for y in YOUTUBE_SOURCE_NAMES):
        return "youtube_video"
    if any(s in source_lower for s in KNOWN_ROUNDUP_SOURCES):
        return "third_party_roundup"
    if any(d in source_lower for d in DISCUSSION_SOURCE_NAMES):
        return "discussion_thread"
    def _is_vendor_match(other_norm: str) -> bool:
        """Exact match, or a close partial (e.g. domain root "screenhance"
        for competitor "Screenhance Studio" — same vendor, shortened name).
        Length-guarded so short names like "Cap" don't partial-match
        unrelated longer strings."""
        if not other_norm:
            return False
        if other_norm == name_norm:
            return True
        return len(other_norm) >= 4 and (
            name_norm.startswith(other_norm) or other_norm.startswith(name_norm)
        )

    # The bold tool name itself links straight to its own domain
    # ("**[Cap](https://cap.so)**") — strongest vendor-blog signal there is.
    if inline_domain and _is_vendor_match(_domain_root(inline_domain)):
        return "vendor_blog"
    # source is a human name ("Loom") OR a bare domain ("cap.so") — check both.
    if source_name:
        source_norm = _norm(source_name)
        domain_root = _domain_root(source_name)
        if _is_vendor_match(source_norm) or _is_vendor_match(domain_root):
            return "vendor_blog"
    if any(sig in title_lower for sig in ROUNDUP_SIGNALS):
        return "third_party_roundup"
    if any(pattern.search(title_lower) for pattern in ROUNDUP_TITLE_PATTERNS):
        return "third_party_roundup"
    return "unknown"


def resolve_google_redirect(url: str | None, timeout: int = 5) -> str | None:
    """DataForSEO citation urls are Google's own click-tracking redirect
    wrapper ("google.com/goto?url=...&gsessionid=..."), tied to that one
    live search session — that's why `domain` is always "google.com" and
    why pasting one of these links later doesn't open anything. Try to
    follow it to the real destination right away, while the session may
    still be live. A failed or blocked resolve just falls back to the
    wrapped url (not fatal) — it was already "no independent url" before
    this, so this can only make things better, never worse.
    """
    if not url or "google.com/goto" not in url:
        return url
    try:
        resp = requests.get(url, timeout=timeout, allow_redirects=True)
        final_url = resp.url
        if final_url and "google.com/goto" not in final_url:
            return final_url
    except requests.RequestException:
        pass
    return url


def _is_own_brand(name: str, brand_name: str) -> bool:
    """Exact match, or the brand name as a substring — catches Google
    bolding its own tool with extra words tacked on, e.g. brand
    "CursorClip" showing up in a bullet as "CursorClip Video Bitrate &
    File Size Calculator". Length-guarded like the vendor-match check so
    a short brand name can't accidentally match an unrelated competitor.
    """
    name_norm, brand_norm = name.lower(), brand_name.lower()
    if name_norm == brand_norm:
        return True
    return len(brand_norm) >= 4 and brand_norm in name_norm


_VALID_SOURCE_TYPES = {"vendor_blog", "third_party_roundup", "youtube_video", "discussion_thread", "unknown"}

_anthropic_client: anthropic.Anthropic | None = None


def _get_anthropic_client() -> anthropic.Anthropic:
    """Lazy singleton — reads ANTHROPIC_API_KEY from the environment itself
    (via load_env()'s os.environ.setdefault), never pass a key in code."""
    global _anthropic_client
    if _anthropic_client is None:
        _anthropic_client = anthropic.Anthropic()
    return _anthropic_client


REPORT_COMPETITORS_TOOL = {
    "name": "report_competitors",
    "description": (
        "Report every competing tool/product named in this Google AI Overview "
        "answer, other than the brand itself, with its citation."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "competitors": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "The competing tool/product's name, exactly as named in the text.",
                        },
                        "source_url": {
                            "type": ["string", "null"],
                            "description": (
                                "The exact url string, copied verbatim from the "
                                "candidate citation list, that this name is cited "
                                "to — or null if this name has no citation "
                                "anywhere in the text. Never invent or modify a url."
                            ),
                        },
                        "source_type": {
                            "type": "string",
                            "enum": sorted(_VALID_SOURCE_TYPES),
                            "description": (
                                "vendor_blog = the tool's own site/blog; "
                                "third_party_roundup = a comparison/listicle site "
                                "covering multiple tools; youtube_video = a "
                                "YouTube video; discussion_thread = a forum/"
                                "Reddit/community thread; unknown = can't tell "
                                "or no citation."
                            ),
                        },
                    },
                    "required": ["name", "source_url", "source_type"],
                },
            },
        },
        "required": ["competitors"],
    },
}


def _collect_citations_for_llm(ai_overview_item: dict) -> list[dict]:
    """Every citation anywhere in this ai_overview item — its own top-level
    references[], every element's references[], every element's links[] —
    deduped by url. This is the CLOSED candidate list the LLM is allowed to
    pick a source_url from; anything not in here gets rejected downstream,
    never trusted just because the model said so.
    """
    seen: dict[str, dict] = {}

    def _add(url, source, title):
        if not url or url in seen:
            return
        seen[url] = {"url": url, "source": source, "title": title}

    for ref in ai_overview_item.get("references") or []:
        _add(ref.get("url"), ref.get("source"), ref.get("title"))

    for element in ai_overview_item.get("items") or []:
        for ref in element.get("references") or []:
            _add(ref.get("url"), ref.get("source"), ref.get("title"))
        for link in element.get("links") or []:
            # links[] entries carry no "source" field of their own — fall
            # back to title so classification still has something to go on.
            _add(link.get("url"), link.get("title"), link.get("title"))

    return list(seen.values())


def _llm_extract_competitors(
    prose_text: str, candidates: list[dict], brand_name: str, keyword: str
) -> list[dict]:
    """Stages 2.10/2.11 — read the AI Overview's full answer text and point
    at a citation for each named competitor, via a forced tool call so the
    model can only answer in this exact shape. Returns the raw list from
    the tool call, unvalidated; extract_competitors() below checks every
    source_url against the real candidate list and every source_type
    against the fixed enum before trusting either.
    """
    client = _get_anthropic_client()
    candidate_lines = "\n".join(
        f"- url: {c['url']} | source: {c.get('source') or '(none)'} | title: {c.get('title') or '(none)'}"
        for c in candidates
    ) or "(no citations found)"

    prompt = f"""Here is the full text of a Google AI Overview answer for the search query "{keyword}". Our brand is "{brand_name}" — do not report it as a competitor.

ANSWER TEXT:
{prose_text}

CANDIDATE CITATIONS (the only urls you may use for source_url):
{candidate_lines}

List every OTHER tool/product named as an option or alternative in the answer text, with the citation (if any) that names it. If a name has no citation anywhere in the text, use source_url: null and source_type: "unknown"."""

    response = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=2048,
        tools=[REPORT_COMPETITORS_TOOL],
        tool_choice={"type": "tool", "name": "report_competitors"},
        messages=[{"role": "user", "content": prompt}],
    )

    for block in response.content:
        if getattr(block, "type", None) == "tool_use" and block.name == "report_competitors":
            return block.input.get("competitors") or []
    return []


def extract_competitors(ai_overview_item: dict, brand_name: str, keyword: str) -> list[dict]:
    """Every named tool across the whole AI Overview, skipping our own brand.

    Stages 2.10/2.11 (which name goes with which citation, and what kind of
    source that citation is) run through an LLM call now — see
    _llm_extract_competitors() — because Google's AI-generated prose kept
    producing new bullet/bolding shapes regex never fully covered. It's a
    reading task: read the paragraph, point at a citation from a closed
    list. Everything after the LLM call is still plain deterministic code,
    unchanged: resolving the real url behind Google's redirect, filtering
    our own brand, and the known-competitor-list match in
    find_known_competitors().
    """
    prose_text = ai_overview_item.get("markdown") or ""
    candidates = _collect_citations_for_llm(ai_overview_item)
    candidate_urls = {c["url"] for c in candidates}
    candidates_by_url = {c["url"]: c for c in candidates}

    try:
        raw_competitors = _llm_extract_competitors(prose_text, candidates, brand_name, keyword)
    except Exception as e:
        print(f"    [extract_competitors] Anthropic call failed, returning no competitors: {e}")
        raw_competitors = []

    competitors: list[dict] = []
    seen_names: set[str] = set()
    # (normalized name, the competitor dict already added for it) — lets a
    # later near-duplicate name ("Telestream ScreenFlow 10" after
    # "ScreenFlow") get folded into the entry already there instead of
    # appearing as a second, separate product.
    seen_norms: list[tuple[str, dict]] = []

    for raw in raw_competitors:
        name = (raw.get("name") or "").strip()
        if not name or _is_own_brand(name, brand_name):
            continue
        if name.lower() in seen_names:
            continue  # exact repeat of a name already seen — first wins
        seen_names.add(name.lower())

        source_url = raw.get("source_url")
        if source_url not in candidate_urls:
            source_url = None  # never trust a url the model didn't copy verbatim from the list

        source_type = raw.get("source_type")
        if source_type not in _VALID_SOURCE_TYPES or source_url is None:
            # no citation to back it up — never show a type ("YouTube Video",
            # "Vendor Blog") next to "no url found": a type claim with
            # nothing behind it is exactly as unsupported as a guessed url
            source_type = "unknown"

        matched = candidates_by_url.get(source_url) if source_url else None

        name_norm = _norm(name)
        # Same length-guard as _is_vendor_match: only treat this as the SAME
        # product as one already added when one normalized name is a real
        # substring of the other, both at least 4 chars — so short names
        # ("Cap", "OBS") can't swallow an unrelated longer one, and
        # "Telestream ScreenFlow 10" folds into an already-added "ScreenFlow"
        # instead of appearing as a second, separate product.
        existing_dup = next(
            (c for norm, c in seen_norms
             if len(name_norm) >= 4 and len(norm) >= 4 and (name_norm in norm or norm in name_norm)),
            None,
        )
        if existing_dup is not None:
            # Don't drop a real citation just because the name it came in
            # under lost the merge — if the entry already on file has no
            # url yet and this mention does, upgrade it in place.
            if existing_dup["source_url"] is None and source_url is not None:
                existing_dup["source_url"] = source_url
                existing_dup["source_name"] = matched.get("source") if matched else None
                existing_dup["source_title"] = matched.get("title") if matched else None
                existing_dup["has_citation"] = True
                existing_dup["source_type"] = source_type
                existing_dup["source_type_label"] = SOURCE_TYPE_LABELS[source_type]
            continue

        c = {
            "name": name,
            "source_name": matched.get("source") if matched else None,
            "source_title": matched.get("title") if matched else None,
            "source_url": source_url,
            "inline_domain": None,
            "all_cited_sources": [matched["source"]] if matched and matched.get("source") else [],
            "has_citation": source_url is not None,
            "source_type": source_type,
            "source_type_label": SOURCE_TYPE_LABELS[source_type],
        }
        competitors.append(c)
        seen_norms.append((name_norm, c))

    # Resolve each distinct citation url once — unwraps Google's redirect
    # to the real page where possible, so links are actually clickable.
    url_cache: dict[str, str | None] = {}
    for c in competitors:
        raw_url = c["source_url"]
        if not raw_url:
            continue
        if raw_url not in url_cache:
            url_cache[raw_url] = resolve_google_redirect(raw_url)
        resolved = url_cache[raw_url]
        if resolved and resolved != raw_url:
            c["source_url"] = resolved
            host_match = re.match(r"https?://(?:www\.)?([^/]+)", resolved)
            if host_match:
                c["inline_domain"] = host_match.group(1)

    return competitors


# --- stage 2.14: recurrence check ---------------------------------------
#
# "Has this same gap shown up in an earlier Check row" — a flag, not a new
# table (PRD 2.14: Writes: "(a flag)"). Reads the saved check files already
# sitting in data/checks/ — those ARE the Check-table history for now — and
# tags each competitor with whether it showed up on an earlier day within
# the window, never guessing at days that were never actually checked.

RECURRENCE_WINDOW_DAYS = 7


def _parse_check_date(path: Path) -> date | None:
    """promptN_YYYY-MM-DD.json -> that date. None for anything that
    doesn't match, so a stray file in data/checks/ can't crash the scan."""
    m = re.search(r"_(\d{4}-\d{2}-\d{2})\.json$", path.name)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d").date()
    except ValueError:
        return None


def _load_prior_days_competitor_names(
    prompt_id: int, before_date: date, window_days: int = RECURRENCE_WINDOW_DAYS
) -> dict:
    """
    Every competitor name (known + discovered) that showed up for this
    prompt on each of the window_days calendar days strictly BEFORE
    before_date. Returns {date: {name_lower, ...}} — one entry per day that
    actually HAS a saved check. A day with no run just isn't a key here,
    so it's never mistaken for "checked and nothing recurred."
    """
    window_start = before_date - timedelta(days=window_days)
    by_day: dict = {}
    for path in CHECKS_DIR.glob(f"prompt{prompt_id}_*.json"):
        check_date = _parse_check_date(path)
        if not check_date or not (window_start <= check_date < before_date):
            continue
        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        names = set()
        for c in data.get("known_competitors_named") or []:
            names.add(c["name"].lower())
        for c in data.get("competitors") or []:
            names.add(c["name"].lower())
        by_day[check_date] = names
    return by_day


def _tag_recurrence(competitors: list[dict], prior_days: dict) -> None:
    """Mutates each competitor dict in place. recurring = this name showed
    up on at least one earlier checked day in the window. recurrence_days
    = how many of those checked days ("4 of 5", not "4 of 7" — a day with
    no run doesn't count against it). recurrence_checked_days = how many
    days actually had a saved check, so "0 of 0" reads as no history yet,
    not as "never recurs"."""
    for c in competitors:
        name_lower = c["name"].lower()
        hit_days = sum(1 for names in prior_days.values() if name_lower in names)
        c["recurring"] = hit_days > 0
        c["recurrence_days"] = hit_days
        c["recurrence_checked_days"] = len(prior_days)


def _recurrence_display(c: dict) -> str:
    """Printed suffix for the recurrence flag. Blank when there's no prior
    history yet (first run, or this prompt's first week) — "0/0" would
    read as "never recurs," which isn't true, it just hasn't been checked
    before."""
    checked = c.get("recurrence_checked_days", 0)
    if checked == 0:
        return ""
    if c.get("recurring"):
        return f"  [recurring {c['recurrence_days']}/{checked} days]"
    return f"  [new — not seen in last {checked} day(s)]"


def check_keyword(
    prompt: dict,
    brand_name: str = BRAND_NAME,
    known_competitors: list[str] | None = None,
    prior_days: dict | None = None,
) -> dict:
    """Check one keyword. The command line uses the defaults (CursorClip,
    KNOWN_COMPETITORS, history from data/checks/). worker.py passes the
    report's brand name and competitors, and the history from the database."""
    if known_competitors is None:
        known_competitors = KNOWN_COMPETITORS
    keyword = prompt["keyword"]
    api_response = call_dataforseo(keyword)

    # Prefer the per-task status/cost (inside "tasks"[0]) over the top-level
    # batch summary — with one task per call they're usually identical, but
    # the per-task value is the one that's actually correct if they ever differ.
    if "tasks" in api_response:
        task = (api_response.get("tasks") or [{}])[0]
        status_code = task.get("status_code")
        status_message = task.get("status_message")
        cost = task.get("cost")
    else:
        status_code = api_response.get("status_code")
        status_message = api_response.get("status_message")
        cost = api_response.get("cost")

    ai_overview_item = extract_ai_overview_item(api_response)
    overview_present = ai_overview_item is not None
    named = brand_is_named(ai_overview_item, brand_name) if ai_overview_item else False
    asynchronous = (
        ai_overview_item.get("asynchronous_ai_overview") if ai_overview_item else None
    )
    competitors = extract_competitors(ai_overview_item, brand_name, keyword) if ai_overview_item else []
    known_competitors_named = (
        find_known_competitors(ai_overview_item, known_competitors, competitors, keyword)
        if ai_overview_item else []
    )

    # Stage 2.14 — tag each name with whether it showed up on an earlier
    # checked day within the window, before this run gets saved as today's.
    today = datetime.now(timezone.utc).date()
    if prior_days is None:
        prior_days = _load_prior_days_competitor_names(prompt["prompt_id"], today)
    _tag_recurrence(competitors, prior_days)
    _tag_recurrence(known_competitors_named, prior_days)

    return {
        "prompt_id": prompt["prompt_id"],
        "keyword": keyword,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "status_code": status_code,
        "status_message": status_message,
        "cost": cost,
        "overview_present": overview_present,
        "named": named,
        "asynchronous_ai_overview": asynchronous,
        "known_competitors_named": known_competitors_named,  # reliable count — from KNOWN_COMPETITORS
        "competitors": competitors,  # discovery extraction — may include names not on the known list yet
        "raw_response": api_response,
    }


# --- saving (stand-in for the Check table until stages 2.8/2.9) --------

def save_check(result: dict) -> Path:
    CHECKS_DIR.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_path = CHECKS_DIR / f"prompt{result['prompt_id']}_{date_str}.json"
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)
    return out_path


# --- stages 2.12/2.13: daily, then weekly, cadence ----------------------
#
# One gate, checked once per run — not per keyword, the PRD treats this as
# a pipeline-level switch ("2.12-2.13: Wrap 2.6-2.11 in a scheduled job").
# The switch is automatic ("the switch happens on schedule, no manual
# trigger") and applies ONLY to the unattended scheduled trigger — a run
# you kick off yourself (locally, or GitHub's "Run workflow" button) always
# goes ahead, because that's an explicit ask, not the cadence deciding for
# you. Detected via TRIGGER_EVENT_NAME, which the workflow sets to GitHub's
# own github.event_name ("schedule" for cron, "workflow_dispatch" for the
# button) — absent entirely for a local run, which also always goes ahead.

def _load_or_create_report_start(path: Path) -> date:
    """The stand-in Report row: just a started_at date, created once on
    the very first run anywhere (locally or in CI) and read from then on.
    Day 0 of the cadence is whatever day this file first gets written."""
    if path.exists():
        data = json.loads(path.read_text())
        return datetime.strptime(data["started_at"], "%Y-%m-%d").date()
    today = datetime.now(timezone.utc).date()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"started_at": today.strftime("%Y-%m-%d")}, indent=2))
    return today


def _cadence_decision(report_started_at: date, today: date, event_name: str | None) -> tuple[bool, str]:
    """(should_run, reason) — reason always printed, so a skipped scheduled
    run shows up in the GitHub Actions log, not as silence."""
    if event_name != "schedule":
        return True, "manual run — cadence gate doesn't apply"
    days_elapsed = (today - report_started_at).days
    if days_elapsed < CADENCE_SWITCH_DAY:
        return True, f"daily cadence — day {days_elapsed} of the first {CADENCE_SWITCH_DAY}"
    if days_elapsed % 7 == 0:
        return True, f"weekly cadence — day {days_elapsed}, matches the report's start weekday"
    next_in = 7 - (days_elapsed % 7)
    return False, f"weekly cadence active — day {days_elapsed}, next run in {next_in} day(s)"


# --- main ----------------------------------------------------------------

def main() -> None:
    load_env(ENV_FILE)

    report_started_at = _load_or_create_report_start(REPORT_FILE)
    today = datetime.now(timezone.utc).date()
    should_run, reason = _cadence_decision(
        report_started_at, today, os.environ.get("TRIGGER_EVENT_NAME")
    )
    print(f"Cadence: {reason}")
    if not should_run:
        return

    prompts = load_prompts()

    print(f"Checking {len(prompts)} tracked keyword(s) against '{BRAND_NAME}'...\n")

    results = []
    for prompt in prompts:
        keyword = prompt["keyword"]
        try:
            result = check_keyword(prompt)
        except requests.HTTPError as e:
            print(f"  [{keyword}] HTTP error: {e}")
            continue
        except SystemExit:
            raise
        except Exception as e:
            print(f"  [{keyword}] failed: {e}")
            continue

        path = save_check(result)
        results.append(result)

        overview_flag = "Yes" if result["overview_present"] else "No"
        named_flag = "Yes" if result["named"] else "No"
        print(
            f"  [{keyword}] overview={overview_flag}  "
            f"{BRAND_NAME} named={named_flag}  "
            f"known_competitors={len(result['known_competitors_named'])}  "
            f"discovered={len(result['competitors'])}  "
            f"cost=${result['cost']}  -> saved to {path.name}"
        )
        for c in result["known_competitors_named"]:
            if c["source_url"]:
                url_display = c["source_url"]
            elif c.get("is_search_keyword"):
                url_display = "(same as search keyword — not a competitor citation)"
            else:
                url_display = "(no url found)"
            print(f"      known: {c['name']:<25} [{c['source_type_label']}]{_recurrence_display(c)}")
            print(f"          {url_display}")
        for c in result["competitors"]:
            # the three non-negotiable fields for 2.10/2.11: name, source
            # type, source url — always printed, even when a field is missing
            url_display = c["source_url"] or "(no url found)"
            flag = "" if c["has_citation"] else "  ⚠️ no citation — might not be a real product"
            print(f"      discovered: {c['name']:<20} [{c['source_type_label']}]{flag}{_recurrence_display(c)}")
            print(f"          {url_display}")

    print("\nSummary:")
    for r in results:
        flag = "⚠️  NAMED" if r["named"] else "ok"
        print(
            f"  {r['keyword']:<35} overview={r['overview_present']!s:<6} "
            f"known_competitors={len(r['known_competitors_named']):<3} {flag}"
        )


if __name__ == "__main__":
    main()
