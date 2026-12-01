from __future__ import annotations

import datetime as dt
import json
import re
from html.parser import HTMLParser
from typing import Any

import requests

BASE = "https://www.fotmob.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class ScriptParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.parts = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            attrs = dict(attrs)
            self.current = {"attrs": attrs, "text": []}

    def handle_data(self, data):
        if self.current is not None:
            self.current["text"].append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.current is not None:
            self.scripts.append({
                "attrs": self.current["attrs"],
                "text": "".join(self.current["text"]),
            })
            self.current = None


def walk(node: Any, path="$"):
    if isinstance(node, dict):
        yield path, node
        for key, value in node.items():
            if isinstance(value, (dict, list)):
                yield from walk(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            if isinstance(value, (dict, list)):
                yield from walk(value, f"{path}[{index}]")


def summarize(payload: Any, kind: str) -> tuple[bool, list[str], list[str], list[str]]:
    paths = []
    match_ids = []
    match_urls = []
    for path, obj in walk(payload):
        keys = set(obj)
        if kind == "fixtures" and isinstance(obj.get("matches"), list) and obj["matches"]:
            paths.append(f"{path}.matches[{len(obj['matches'])}]")
            for item in obj["matches"]:
                if isinstance(item, dict):
                    mid = item.get("id") or item.get("matchId")
                    if mid is not None and str(mid) not in match_ids:
                        match_ids.append(str(mid))
                    page_url = item.get("pageUrl") or item.get("url")
                    if isinstance(page_url, str) and page_url.startswith("/matches/") and page_url not in match_urls:
                        match_urls.append(page_url)
        if kind == "standings":
            for key in ("table", "tables", "standings", "allTables", "leagueTable"):
                value = obj.get(key)
                if isinstance(value, (dict, list)) and value:
                    paths.append(f"{path}.{key}")
        if kind == "match":
            if "header" in keys and ("content" in keys or "general" in keys):
                paths.append(path)
    return bool(paths), paths[:12], match_ids[:5], match_urls[:5]


def inspect(url: str, kind: str) -> tuple[bool, list[str], list[str]]:
    print(f"\n[PROBE] {kind}: {url}")
    try:
        response = requests.get(url, headers=HEADERS, timeout=35)
        print(f"[HTTP] {response.status_code}; content-type={response.headers.get('content-type')}; bytes={len(response.content)}; final={response.url}")
        response.raise_for_status()
    except requests.RequestException as exc:
        print(f"[FAIL] request: {exc}")
        return False, [], []

    html = response.text
    print(f"[HTML] next_data_marker={'__NEXT_DATA__' in html}; app_state_marker={'__next' in html.lower()}; html_title={re.search(r'<title[^>]*>(.*?)</title>', html, re.I|re.S).group(1).strip()[:120] if re.search(r'<title[^>]*>(.*?)</title>', html, re.I|re.S) else 'missing'}")
    parser = ScriptParser()
    parser.feed(html)
    payloads = []
    for script in parser.scripts:
        attrs = script["attrs"]
        raw = script["text"].strip()
        if not raw:
            continue
        if attrs.get("id") == "__NEXT_DATA__" or "json" in attrs.get("type", "").lower():
            try:
                payloads.append((attrs.get("id") or attrs.get("type") or "script", json.loads(raw)))
            except (ValueError, TypeError):
                print(f"[JSON] unparseable embedded script: {attrs}")
    print(f"[SCRIPTS] total={len(parser.scripts)}; embedded_json={len(payloads)}")
    success = False
    discovered_ids = []
    discovered_urls = []
    for label, payload in payloads:
        ok, paths, ids, urls = summarize(payload, kind)
        print(f"[DATA] {label}: relevant={ok}; paths={paths or 'none'}")
        success = success or ok
        discovered_ids.extend(x for x in ids if x not in discovered_ids)
        discovered_urls.extend(x for x in urls if x not in discovered_urls)
    if not payloads:
        print(f"[HTML] raw markers: matches={'matches' in html.lower()}, standings={'standings' in html.lower()}, leagueTable={'leagueTable' in html}")
    return success, discovered_ids, discovered_urls


def main():
    fixture_url = f"{BASE}/en/matches?date=20261201"
    ok_fixtures, match_ids, match_urls = inspect(fixture_url, "fixtures")
    ok_standings, _, standings_urls = inspect(
        f"{BASE}/leagues/47/overview/premier-league", "standings"
    )
    if not match_urls:
        match_urls = standings_urls
    ok_match = False
    if match_urls:
        ok_match, _, _ = inspect(f"{BASE}{match_urls[0]}", "match")
    elif match_ids:
        print(f"\\n[PROBE] match detail skipped: ID found ({match_ids[0]}) but no canonical match page URL")
    else:
        print("\\n[PROBE] match detail skipped: no match data extracted from homepage HTML")
    print("\\n[SUMMARY]")
    print(f"fixtures_html_data={'PASS' if ok_fixtures else 'FAIL'}")
    print(f"standings_html_data={'PASS' if ok_standings else 'FAIL'}")
    print(f"match_details_html_data={'PASS' if ok_match else 'FAIL/SKIPPED'}")
    if not (ok_fixtures and ok_standings and ok_match):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
