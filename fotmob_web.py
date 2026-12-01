from __future__ import annotations

import json
import re
import urllib.robotparser
import xml.etree.ElementTree as ET
from functools import lru_cache
from urllib.parse import urljoin, urlparse

import requests

BASE = "https://www.fotmob.com"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


@lru_cache(maxsize=1)
def _robots_parser():
    response = requests.get(BASE + "/robots.txt", headers=HEADERS, timeout=20)
    response.raise_for_status()
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(BASE + "/robots.txt")
    parser.parse(response.text.splitlines())
    return parser


def _get_html(path_or_url: str) -> str:
    url = urljoin(BASE + "/", path_or_url)
    parsed = urlparse(url)
    if parsed.netloc != "www.fotmob.com":
        raise ValueError(f"Refusing non-FotMob URL: {url}")
    if not _robots_parser().can_fetch("*", url):
        raise PermissionError(f"FotMob robots.txt disallows {parsed.path}")
    response = requests.get(url, headers=HEADERS, timeout=45)
    print(f"[FOTMOB-WEB] {parsed.path}: HTTP {response.status_code}")
    response.raise_for_status()
    return response.text


def _page_props(html_text: str, label: str) -> dict:
    match = re.search(
        r'<script[^>]+id=["\\']__NEXT_DATA__["\\'][^>]*>(.*?)</script>',
        html_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        raise RuntimeError(f"{label}: __NEXT_DATA__ was not present in FotMob HTML")
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError as error:
        raise RuntimeError(f"{label}: invalid __NEXT_DATA__ JSON: {error}") from error
    if payload.get("page") in ("/404", "/_error"):
        raise LookupError(f"FotMob has no page for {label}")
    props = payload.get("props") or {}
    page_props = props.get("pageProps") or {}
    if not isinstance(page_props, dict) or not page_props:
        raise RuntimeError(f"{label}: FotMob page contained no pageProps")
    return page_props


@lru_cache(maxsize=1)
def _league_slugs() -> dict[str, str]:
    index_text = _get_html("/sitemap/en/leagues.xml")
    root = ET.fromstring(index_text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    sitemap_urls = [
        node.text.strip()
        for node in root.findall(".//sm:sitemap/sm:loc", ns)
        if node.text
    ]
    if not sitemap_urls:
        sitemap_urls = [BASE + "/sitemap/en/leagues.xml"]

    result: dict[str, str] = {}
    pattern = re.compile(r"/leagues/(\\d+)/overview/([^/?#]+)")
    for sitemap_url in sitemap_urls:
        xml_text = _get_html(sitemap_url)
        sitemap = ET.fromstring(xml_text)
        for node in sitemap.findall(".//sm:loc", ns):
            if not node.text:
                continue
            found = pattern.search(node.text.strip())
            if found:
                result[found.group(1)] = found.group(2)
    if not result:
        raise RuntimeError("FotMob league sitemap contained no league IDs/slugs")
    print(f"[FOTMOB-WEB] Loaded {len(result)} league slugs from sitemap")
    return result


@lru_cache(maxsize=128)
def league_page(competition_id: str, season: str | None = None) -> dict:
    cid = str(competition_id)
    slug = _league_slugs().get(cid)
    if not slug:
        raise LookupError(f"Competition {cid} has no public league page in FotMob sitemap")
    path = f"/leagues/{cid}/table/{slug}"
    if season:
        path += "?season=" + str(season).replace("/", "-")
    props = _page_props(_get_html(path), f"league {cid}")
    details = props.get("details")
    if not isinstance(details, dict) or str(details.get("id")) != cid:
        raise RuntimeError(f"League page identity mismatch for competition {cid}")
    return props


@lru_cache(maxsize=256)
def match_page(page_url: str) -> dict:
    url = page_url if page_url.startswith("http") else urljoin(BASE + "/", page_url.lstrip("/"))
    props = _page_props(_get_html(url), f"match page {url}")
    general = props.get("general") or {}
    if not isinstance(general, dict):
        general = {}
    content = props.get("content")
    if not isinstance(content, dict):
        content = {}
    if not general and not content and not props.get("header"):
        raise RuntimeError(f"Match page {url} did not contain usable match data")
    return props
