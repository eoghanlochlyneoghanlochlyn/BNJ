from __future__ import annotations

import datetime as dt
import json
import os
import time
from typing import Any

import requests

BASE = "https://www.fotmob.com/api/data"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.fotmob.com/",
}
TIMEOUT = 25
LEAGUE_ID = os.getenv("FOTMOB_TEST_LEAGUE_ID", "47")
MATCH_ID_OVERRIDE = os.getenv("FOTMOB_TEST_MATCH_ID", "").strip() or "6545819"
DATE = os.getenv("FOTMOB_TEST_DATE") or dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")


def probe(label: str, path: str, params: dict[str, Any]) -> Any | None:
    url = f"{BASE}/{path}"
    print(f"\n=== {label} ===")
    try:
        response = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
        content_type = response.headers.get("Content-Type", "")
        cache_control = response.headers.get("Cache-Control", "")
        print(f"URL: {response.url}")
        print(f"HTTP: {response.status_code}")
        print(f"Content-Type: {content_type}")
        print(f"Cache-Control: {cache_control}")
        response.raise_for_status()
        if "json" not in content_type.lower():
            print("FAIL: successful HTTP response was not JSON")
            return None
        payload = response.json()
        if isinstance(payload, dict):
            print(f"Top-level keys: {list(payload.keys())[:35]}")
        elif isinstance(payload, list):
            print(f"Top-level list length: {len(payload)}")
            if payload and isinstance(payload[0], dict):
                print(f"First item keys: {list(payload[0].keys())[:25]}")
        else:
            print(f"Unexpected JSON type: {type(payload).__name__}")
        print("PASS")
        return payload
    except (requests.RequestException, ValueError) as exc:
        print(f"FAIL: {type(exc).__name__}: {exc}")
        return None


def main() -> None:
    print("FotMob public API endpoint probe; no Telegram credentials or posting.")
    print(f"Date: {DATE}; league: {LEAGUE_ID}")

    matches = probe("Daily matches", "matches", {"date": DATE})
    table = probe("Table endpoint (tltable)", "tltable", {"leagueId": LEAGUE_ID})
    league = probe("League endpoint (leagues)", "leagues", {"id": LEAGUE_ID})
    fixtures = probe("Season fixtures", "fixtures", {"id": LEAGUE_ID})

    match_id = MATCH_ID_OVERRIDE
    if not match_id and isinstance(matches, dict):
        for league_item in matches.get("leagues", []):
            if not isinstance(league_item, dict):
                continue
            for match in league_item.get("matches", []):
                if isinstance(match, dict) and (match.get("id") or match.get("matchId")):
                    match_id = str(match.get("id") or match.get("matchId"))
                    break
            if match_id:
                break

    details = None
    if match_id:
        details = probe("Match details", "matchDetails", {"matchId": match_id})
    else:
        print("\n=== Match details ===\nSKIP: no match ID found; set FOTMOB_TEST_MATCH_ID to test directly.")

    live_match_id = None
    if isinstance(matches, dict):
        for league_item in matches.get("leagues", []):
            if not isinstance(league_item, dict):
                continue
            for match in league_item.get("matches", []):
                if not isinstance(match, dict):
                    continue
                status = match.get("status") or {}
                if isinstance(status, dict) and status.get("started") and not status.get("finished"):
                    live_match_id = str(match.get("id") or match.get("matchId") or "")
                    if live_match_id:
                        break
            if live_match_id:
                break

    if live_match_id:
        print(f"\nLive match found: {live_match_id}; checking matchDetails twice with a 12-second interval.")
        first = probe("Live matchDetails sample 1", "matchDetails", {"matchId": live_match_id})
        time.sleep(12)
        second = probe("Live matchDetails sample 2", "matchDetails", {"matchId": live_match_id})
        if first is not None and second is not None:
            print("Live polling path returned JSON twice. Compare payloads above for score/event changes.")
    else:
        print("\nLive polling: SKIP; no ongoing match found in the selected daily matches payload.")

    outcomes = {
        "matches": matches is not None,
        "tltable": table is not None,
        "leagues": league is not None,
        "fixtures": fixtures is not None,
        "matchDetails": details is not None if match_id else False,
    }
    print("\n=== SUMMARY ===")
    print(json.dumps(outcomes, indent=2))
    if not all(outcomes.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
