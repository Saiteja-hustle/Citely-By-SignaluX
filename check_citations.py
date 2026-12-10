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
from datetime import datetime, timezone
from pathlib import Path

import requests

# --- config -----------------------------------------------------------

BASE_DIR = Path(__file__).parent
PROMPTS_FILE = BASE_DIR / "data" / "prompts.json"
CHECKS_DIR = BASE_DIR / "data" / "checks"
ENV_FILE = BASE_DIR / ".env"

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

    Note: your own search keyword will often match too (e.g. searching
    "tella alternative" surfaces "Tella" in the answer's own framing
    text) — that's expected, not a bug; it's not a competitor citation.
    """
    haystacks_lower = [h.lower() for h in _collect_haystacks(ai_overview_item, include_references=False)]
    discovered_by_name = {c["name"].lower(): c for c in (discovered_competitors or [])}

    matches = []
    for name in competitor_names:
        if not any(name.lower() in h for h in haystacks_lower):
            continue
        found = discovered_by_name.get(name.lower())
        if found:
            matches.append({
                "name": name,
                "source_type": found["source_type"],
                "source_type_label": found["source_type_label"],
                "source_url": found["source_url"],
            })
        else:
            matches.append({
                "name": name,
                "source_type": "unknown",
                "source_type_label": SOURCE_TYPE_LABELS["unknown"],
                "source_url": None,  # mentioned in running text, no distinct citation to point to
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


def _split_bullet_names(name: str) -> list[str]:
    """A bullet's headline sometimes names more than one tool, or tags the
    name with a trailing descriptor Google added:
      "Loom (Fast async videos & teams)"      -> ["Loom"]
      "Cap / CapCut (Budget & social clips)"  -> ["Cap", "CapCut"]
      "Fluvid / Nimbus"                        -> ["Fluvid", "Nimbus"]
      "OBS Studio & Cap"                       -> ["OBS Studio", "Cap"]
    Strip any trailing "(...)" tag first (its own "&", if any, is just
    descriptive text, not a second product), then split on "/" or "&".
    """
    cleaned = re.sub(r"\s*\([^()]*\)\s*$", "", name).strip()
    if not cleaned:
        cleaned = name.strip()  # degenerate case: name was ONLY "(...)"
    parts = [p.strip() for p in re.split(r"\s*[/&]\s*", cleaned)]
    return [p for p in parts if p] or [name.strip()]


def _parse_bullet_name(body: str) -> tuple[str | None, str | None]:
    """Pull the tool name (and its own inline url, if any) off the front of
    one bullet's text. Google formats these bullets several ways —
    confirmed by comparing real responses for the same brand across runs:

      A) "[Name](url) **:** description"   — name is a plain markdown link,
         only the colon is bold (most common in the "screen studio
         alternative" response)
      B) "**Name:** description"           — bold wraps the name AND colon
         together (e.g. "**Cap:**")
      C) "**Name** : description"          — bold wraps the name only, the
         colon sits outside it (e.g. "**Loom** :", the shape the first fix
         was built around)
      D) "Name[Name](url) : description"   — plain name text immediately
         re-wrapped as a link to itself, no bold at all (seen in Google's
         "asynchronous_ai_overview" response format — "Screen Studio
         [Screen Studio](url) :"). Shape A with an echoed prefix.

    Shape A was missing before this fix — it made competitors=0 look like
    an empty AI Overview when really it just used link-style bullets
    instead of bold-style ones. Shape D was missing too — a whole run
    came back 100% "no citation" because every bullet used this format
    and _parse_bullet_name only recognized bullets starting with "[" or
    "**" — this one starts with plain text, so every bullet was silently
    skipped rather than parsed.
    """
    # Shape A/D — an optional plain-text prefix (echoing the name, or
    # empty), then the name as a markdown link, then the colon. Only
    # trust the prefix when it's empty or matches the link text — a
    # prefix that says something ELSE is ambiguous, don't guess.
    m = re.match(r"([^\[\n]*?)\[([^\]]+)\]\((https?://[^)]+)\)\s*\*{0,2}\s*:\s*\*{0,2}", body)
    if m:
        prefix, link_text, url = m.group(1).strip(), m.group(2).strip(), m.group(3)
        if not prefix or _norm(prefix) == _norm(link_text):
            return link_text, url
        # else: fall through — ambiguous, don't guess which name is real.
    # Shape B — colon sits inside the bold span: "**Name:**"
    m = re.match(r"\*\*([^*]+?):\*\*", body)
    if m:
        return m.group(1).strip(), None
    # Shape C — colon sits outside the bold span: "**Name** :"
    m = re.match(r"\*\*([^*]+)\*\*\s*:", body)
    if m:
        return m.group(1).strip(), None
    return None, None


def _parse_multi_bold_names(body: str) -> list[str] | None:
    """A bullet sometimes names two+ tools with SEPARATE bold spans joined
    by a connector word, not a single bold/linked name:
      "**OBS Studio** and **Cap** : description"
    _parse_bullet_name's Shape C only grabs the first bold span ("OBS
    Studio"), silently losing "Cap" and the rest of the sentence shifts
    out of place. Detected separately so both names come back cleanly,
    sharing the one citation the whole bullet has (handled the same way
    extract_competitors_from_element already shares one citation across
    names from a "/"- or "&"-joined bullet).
    """
    m = re.match(r"^((?:\*\*[^*]+\*\*\s*(?:,|and|&|/)\s*)+\*\*[^*]+\*\*)\s*:", body)
    if not m:
        return None
    names = re.findall(r"\*\*([^*]+)\*\*", m.group(1))
    return [n.strip() for n in names if n.strip()] or None


def extract_competitors_from_element(element: dict) -> list[dict]:
    """Pull every "- <Name> : ..." bullet out of one ai_overview_element."""
    if element.get("type") != "ai_overview_element":
        return []  # skip section intros, video cards, closing CTA, etc.

    markdown = element.get("markdown") or ""
    refs_by_url = {ref.get("url"): ref for ref in (element.get("references") or [])}

    competitors = []
    for line in markdown.split("\n"):
        line = line.strip()
        if not line.startswith("-"):
            continue
        body = line[1:].strip()

        multi_names = _parse_multi_bold_names(body)
        if multi_names is not None:
            # "**A** and **B** : description" — two+ separately-bolded
            # names sharing one bullet, no individual link for either.
            # Same footnote-citation lookup as the single-name path below.
            urls = re.findall(r"\]\((https?://[^)]+)\)", line)
            cited_sources = [refs_by_url[u] for u in urls if u in refs_by_url]
            primary = cited_sources[0] if cited_sources else {}
            for one_name in multi_names:
                competitors.append({
                    "name": one_name,
                    "source_name": primary.get("source"),
                    "source_title": primary.get("title"),
                    "source_url": primary.get("url"),
                    "inline_domain": None,
                    "all_cited_sources": [s.get("source") for s in cited_sources],
                    "has_citation": bool(cited_sources),
                })
            continue

        raw_name, inline_url = _parse_bullet_name(body)
        if raw_name is None:
            continue  # this bullet isn't a "name: description" line

        # The bold/link text sometimes isn't plain ("Loom"), but has a
        # markdown link embedded somewhere inside it (bold-wrapped shapes
        # only — shape A already extracted name+url cleanly). Two forms
        # seen so far:
        #   "[Cap](https://cap.so)"              -> whole thing is the link
        #   "AutoZoom[AutoZoom](https://...)"    -> name repeated, then linked
        # In both, take the link's visible text as the name (it matches,
        # or is the only text there is) and keep its url as inline_url.
        name = raw_name
        embedded_link = re.search(r"\[([^\]]+)\]\((https?://[^)]+)\)", raw_name)
        if embedded_link:
            link_text, link_url = embedded_link.group(1).strip(), embedded_link.group(2)
            prefix = raw_name[:embedded_link.start()].strip()
            if not prefix or _norm(prefix) == _norm(link_text):
                name = link_text
                inline_url = inline_url or link_url
            # else: prefix text differs from the link text — ambiguous,
            # leave `name` as the raw bold text rather than guess wrong.

        names = _split_bullet_names(name)

        if inline_url:
            # The name's own link is the strongest, most specific signal
            # we have for THIS tool. Only trust a citation's source_name/
            # title if it's citing that exact url — a different citation
            # mentioned elsewhere in the same bullet's prose (e.g. "...in a
            # Reddit thread, users said...") can be about something else
            # entirely. Attributing ITS type to a different url printed as
            # source_url decouples the two (the OpenScreen/FocuSee bug:
            # source_url pointed at the tool's own page, but source_type
            # was borrowed from an unrelated Reddit/YouTube mention in the
            # same sentence).
            matched_ref = refs_by_url.get(inline_url)
            cited_sources = [matched_ref] if matched_ref else []
        else:
            urls = re.findall(r"\]\((https?://[^)]+)\)", line)
            cited_sources = [refs_by_url[u] for u in urls if u in refs_by_url]
        primary = cited_sources[0] if cited_sources else {}

        # If the bold name links straight to the tool's own domain, that's
        # stronger evidence of "vendor's own page" than whatever footnote
        # happened to come first — surface it separately so classification
        # can use it even when it didn't show up in references[].
        inline_domain = None
        if inline_url:
            host_match = re.match(r"https?://(?:www\.)?([^/]+)", inline_url)
            if host_match:
                inline_domain = host_match.group(1)

        # A bullet sometimes names more than one tool at once —
        # "Loom (Fast async videos & teams)" or "Cap / CapCut (Budget &
        # social clips)". Both get the SAME citation/url (they share one
        # bullet), so emit one competitor record per name rather than one
        # garbled name — this also lets a plain name like "Cap" match your
        # known-competitor list again (the combined string never would).
        for one_name in names:
            competitors.append({
                "name": one_name,
                "source_name": primary.get("source"),
                "source_title": primary.get("title"),
                # non-negotiable field — always populate a usable URL. The
                # inline link (when the bold name is itself a markdown link)
                # wins: it's the tool's own direct link, so the url must match
                # whichever source_type gets picked ("vendor_blog" uses this
                # same inline link). Otherwise fall back to the footnote citation.
                "source_url": inline_url or primary.get("url"),
                "inline_domain": inline_domain,
                "all_cited_sources": [s.get("source") for s in cited_sources],
                # Weak but free real-tool signal: did ANYONE actually cite this
                # name with its own link, anywhere (footnote or inline)? A real
                # product almost always has one; a generic phrase Google bolded
                # ("Built-in screen recorders") often has none of its own.
                "has_citation": bool(inline_url or cited_sources),
            })
    return competitors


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


def _extract_prose_links(markdown: str, refs_by_url: dict) -> dict[str, dict]:
    """
    Pull every "[Name](url)" link directly out of plain prose markdown —
    specifically the ai_overview item's OWN lead-paragraph markdown field,
    which is a SEPARATE field from any bullet inside its "items" elements
    (extract_competitors_from_element handles those). Real example pulled
    from a live response: the lead paragraph read "...include [OpenScreen]
    (url), [Cap](url), [Recordly](url)..." — Cap had a link right there,
    even though Cap's own bullet further down ("**Cap:** Open-source
    screen recorder...") had no link or citation at all. That's not a bug
    in the bullet extraction — Google genuinely gave that one sentence no
    source — it's a second, separate place citations can live that we
    weren't looking at.

    Skips footnote markers like "[1]" (link text is just digits) — those
    point at the same reference list, not a competitor name. Google's own
    "Highlight start"/"Highlight end" markup has no url attached, so the
    link regex already excludes it.

    Returns {name: {...}} keyed by the link's visible text (first
    occurrence wins), same exact-url-match discipline as the bullet
    extractor: only trust a reference that cites THIS exact url, never
    borrow an unrelated one from elsewhere in the paragraph.
    """
    found: dict[str, dict] = {}
    for m in re.finditer(r"(!?)\[([^\]]+)\]\((https?://[^)]+)\)", markdown or ""):
        is_image, name, url = m.group(1), m.group(2).strip(), m.group(3)
        if is_image or not name or name.isdigit() or name in found:
            continue
        matched_ref = refs_by_url.get(url) or {}
        host_match = re.match(r"https?://(?:www\.)?([^/]+)", url)
        found[name] = {
            "source_url": url,
            "inline_domain": host_match.group(1) if host_match else None,
            "source_name": matched_ref.get("source"),
            "source_title": matched_ref.get("title"),
        }
    return found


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


def extract_competitors(ai_overview_item: dict, brand_name: str) -> list[dict]:
    """Every named tool across all bullets in the AI Overview, skipping our own brand."""
    competitors = []
    for element in ai_overview_item.get("items") or []:
        for c in extract_competitors_from_element(element):
            if _is_own_brand(c["name"], brand_name):
                continue
            competitors.append(c)

    # The ai_overview item itself carries its OWN lead-paragraph markdown
    # and its OWN references[] — a separate field from any element's.
    # Backfill the non-negotiable url/type fields ONLY when a bullet-level
    # name is missing them (never override a bullet's own citation — that
    # one is about that exact tool specifically, more specific than a
    # summary-line mention), and add any name that only ever shows up in
    # the summary line, never expanded into its own bullet.
    top_refs_by_url = {
        ref.get("url"): ref for ref in (ai_overview_item.get("references") or [])
    }
    # The top-level markdown field is the ENTIRE answer concatenated — lead
    # paragraph, every bullet (duplicated from "items"), and trailing junk
    # (related-video cards with images/view-counts, closing follow-up
    # questions). Scanning all of it finds links that aren't competitor
    # names at all (a citation mentioned mid-bullet, e.g. "[Reddit r/macapps]
    # (url) thread", a video thumbnail's "![...](url)"). The lead paragraph
    # is reliably just the FIRST "\n\n"-separated chunk — real sections
    # start with a "\n\n### " heading, video/closing junk comes after a
    # later blank line — so only that chunk is safe to scan blind.
    lead_paragraph = (ai_overview_item.get("markdown") or "").split("\n\n", 1)[0]
    top_level_links = _extract_prose_links(lead_paragraph, top_refs_by_url)
    by_name = {c["name"].lower(): c for c in competitors}
    for name, link_info in top_level_links.items():
        if _is_own_brand(name, brand_name):
            continue
        existing = by_name.get(name.lower())
        if existing:
            if not existing.get("source_url"):
                existing["source_url"] = link_info["source_url"]
                existing["inline_domain"] = link_info["inline_domain"]
                existing["source_name"] = existing["source_name"] or link_info["source_name"]
                existing["source_title"] = existing["source_title"] or link_info["source_title"]
                existing["has_citation"] = True
        else:
            new_c = {
                "name": name,
                "source_name": link_info["source_name"],
                "source_title": link_info["source_title"],
                "source_url": link_info["source_url"],
                "inline_domain": link_info["inline_domain"],
                "all_cited_sources": [link_info["source_name"]] if link_info["source_name"] else [],
                "has_citation": True,
            }
            competitors.append(new_c)
            by_name[name.lower()] = new_c

    # Resolve each distinct citation url once — unwraps Google's redirect
    # to the real page where possible, so links are actually clickable and
    # (as a side effect) domain-based vendor_blog matching gets a real
    # domain to compare against instead of always seeing "google.com".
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

    for c in competitors:
        source_type = classify_source_type(
            c["source_name"], c["source_title"], c["name"], c.get("inline_domain")
        )
        c["source_type"] = source_type  # stable key — use this for filtering/grouping later
        c["source_type_label"] = SOURCE_TYPE_LABELS[source_type]  # human-readable, for display

    return competitors


def check_keyword(prompt: dict) -> dict:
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
    named = brand_is_named(ai_overview_item, BRAND_NAME) if ai_overview_item else False
    asynchronous = (
        ai_overview_item.get("asynchronous_ai_overview") if ai_overview_item else None
    )
    competitors = extract_competitors(ai_overview_item, BRAND_NAME) if ai_overview_item else []
    known_competitors_named = (
        find_known_competitors(ai_overview_item, KNOWN_COMPETITORS, competitors)
        if ai_overview_item else []
    )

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


# --- main ----------------------------------------------------------------

def main() -> None:
    load_env(ENV_FILE)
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
            url_display = c["source_url"] or "(no url found)"
            print(f"      known: {c['name']:<25} [{c['source_type_label']}]")
            print(f"          {url_display}")
        for c in result["competitors"]:
            # the three non-negotiable fields for 2.10/2.11: name, source
            # type, source url — always printed, even when a field is missing
            url_display = c["source_url"] or "(no url found)"
            flag = "" if c["has_citation"] else "  ⚠️ no citation — might not be a real product"
            print(f"      discovered: {c['name']:<20} [{c['source_type_label']}]{flag}")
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
