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

# Locked settings, matching what was hand-verified in the Playground.
LOCATION_NAME = "United States"
LANGUAGE_CODE = "en"
DEVICE = "desktop"
OS = "macos"
DEPTH = 10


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


def brand_is_named(ai_overview_item: dict, brand_name: str) -> bool:
    """
    Search every text-bearing field of the ai_overview item (and its nested
    elements/references) for the brand name, case-insensitive.
    """
    needle = brand_name.lower()
    haystacks: list[str] = []

    haystacks.append(ai_overview_item.get("markdown") or "")

    for element in ai_overview_item.get("items") or []:
        haystacks.append(element.get("title") or "")
        haystacks.append(element.get("text") or "")
        haystacks.append(element.get("markdown") or "")
        for ref in element.get("references") or []:
            haystacks.append(ref.get("source") or "")
            haystacks.append(ref.get("title") or "")
            haystacks.append(ref.get("text") or "")
        for link in element.get("links") or []:
            haystacks.append(link.get("title") or "")

    for ref in ai_overview_item.get("references") or []:
        haystacks.append(ref.get("source") or "")
        haystacks.append(ref.get("title") or "")
        haystacks.append(ref.get("text") or "")

    return any(needle in h.lower() for h in haystacks)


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
            f"cost=${result['cost']}  -> saved to {path.name}"
        )

    print("\nSummary:")
    for r in results:
        flag = "⚠️  NAMED" if r["named"] else "ok"
        print(f"  {r['keyword']:<35} overview={r['overview_present']!s:<6} {flag}")


if __name__ == "__main__":
    main()
