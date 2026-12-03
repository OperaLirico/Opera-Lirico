#!/usr/bin/env python3
"""Discover official announcement endpoints from MUR and curated institutional websites.

This monitor respects robots.txt, checks sitemap and RSS discovery metadata, and
stores candidate URLs separately from publishable opportunities. It does not
crawl arbitrary site paths or auto-publish content.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from html.parser import HTMLParser
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
CONSERVATORY_FILE = ROOT / "data" / "italian_conservatory_seeds.json"
NETWORK_FILE = ROOT / "data" / "italian_music_network_seeds.json"
OUTPUT = ROOT / "data" / "italy_official_source_endpoints.json"
USER_AGENT = "OperaLab-OfficialSourceMonitor/1.0"
BATCH_SIZE = 6
REQUEST_DELAY = 0.3
TIMEOUT = 8
MAX_SITEMAPS_PER_SOURCE = 2
MAX_CHILD_SITEMAPS = 2
MAX_PAGES_PER_SOURCE = 80
RELEVANT_URL_RE = re.compile(
    r"bando|audizion|audition|concorso|competition|master.?class|canto|vocal|"
    r"ammission|selezion|opera.?studio|accademia|borsa|premio|young.?artist|"
    r"artisti|cantant|call.?for|iscrizion|formazione|corso",
    re.I,
)


def now_iso() -> str:
    return datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds")


def host_of(url: str) -> str:
    return (urllib.parse.urlsplit(url).hostname or "").lower().removeprefix("www.")


def site_root(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme or "https", parts.netloc, "/", "", ""))


def load_sources() -> list[dict]:
    conservatories = json.loads(CONSERVATORY_FILE.read_text(encoding="utf-8")).get("institutions", [])
    network = json.loads(NETWORK_FILE.read_text(encoding="utf-8")).get("organizations", [])
    by_host: dict[str, dict] = {}
    for row in conservatories + network:
        url = row.get("official_website", "")
        host = host_of(url)
        if not host:
            continue
        item = by_host.setdefault(host, {
            "domain": host,
            "official_website": site_root(url),
            "source_names": [],
            "regions": [],
        })
        if row.get("name") and row["name"] not in item["source_names"]:
            item["source_names"].append(row["name"])
        if row.get("region") and row["region"] not in item["regions"]:
            item["regions"].append(row["region"])
    return sorted(by_host.values(), key=lambda row: row["domain"])


class RssLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "link":
            return
        values = {key.lower(): value or "" for key, value in attrs}
        rel = values.get("rel", "").casefold().split()
        mime = values.get("type", "").casefold()
        if "alternate" in rel and ("rss" in mime or "atom" in mime):
            if values.get("href"):
                self.links.append(values["href"])


def parse_rss_links(html: str, base_url: str) -> list[str]:
    parser = RssLinkParser()
    parser.feed(html)
    return sorted({urllib.parse.urljoin(base_url, link) for link in parser.links})


def parse_sitemap_records(xml_text: str) -> tuple[str, list[dict]]:
    root = ET.fromstring(xml_text)
    tag = root.tag.rsplit("}", 1)[-1].casefold()
    if tag not in {"urlset", "sitemapindex"}:
        raise ValueError(f"unsupported sitemap root: {tag}")
    records: list[dict] = []
    seen: set[str] = set()
    for entry in list(root):
        fields = {
            child.tag.rsplit("}", 1)[-1].casefold(): (child.text or "").strip()
            for child in list(entry)
        }
        loc = fields.get("loc", "")
        if loc and loc not in seen:
            seen.add(loc)
            records.append({"url": loc, "lastmod": fields.get("lastmod", "")})
    return tag, records


def parse_sitemap(xml_text: str) -> tuple[str, list[str]]:
    kind, records = parse_sitemap_records(xml_text)
    return kind, [row["url"] for row in records]


NON_HTML_ASSET_RE = re.compile(
    r"\.(?:jpe?g|png|gif|webp|svg|avif|bmp|tiff?|mp3|wav|mp4|mov|avi|zip|rar|docx?|xlsx?|pptx?)(?:$|[?#])",
    re.I,
)
HIGH_VALUE_URL_RE = re.compile(
    r"audizion|audition|casting|master.?class|canto|cantant|opera.?studio|"
    r"selezion|open.?call|borsa|ammission",
    re.I,
)
PDF_URL_RE = re.compile(r"\.pdf(?:$|[?#])", re.I)


def sitemap_date_rank(value: str) -> int:
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", value or "")
    return int("".join(match.groups())) if match else 0


def relevant_pages(
    urls: list[str],
    limit: int = MAX_PAGES_PER_SOURCE,
    lastmod_by_url: dict[str, str] | None = None,
) -> list[str]:
    candidates: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    lastmod_by_url = lastmod_by_url or {}
    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        parts = urllib.parse.urlsplit(url)
        searchable = parts.path + ("?" + parts.query if parts.query else "")
        is_pdf = bool(PDF_URL_RE.search(searchable))
        if NON_HTML_ASSET_RE.search(searchable) or (not is_pdf and not RELEVANT_URL_RE.search(searchable)):
            continue
        priority = 0 if is_pdf else (1 if HIGH_VALUE_URL_RE.search(searchable) else 2)
        candidates.append((priority, -sitemap_date_rank(lastmod_by_url.get(url, "")), url))
    candidates.sort()
    return [url for _, _, url in candidates[:limit]]


def fetch_text(url: str) -> tuple[str, int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read(2_500_001).decode("utf-8", errors="replace"), response.status, response.geturl()
    except urllib.error.HTTPError as exc:
        return "", exc.code, url


def robots_parser(robots_url: str) -> tuple[urllib.robotparser.RobotFileParser, str]:
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(robots_url)
    text, status, _ = fetch_text(robots_url)
    if status == 404:
        parser.parse([])
        return parser, "robots_missing_assume_allowed"
    if status != 200:
        parser.parse(["User-agent: *", "Disallow: /"])
        return parser, f"robots_unavailable_http_{status}"
    parser.parse(text.splitlines())
    return parser, "robots_loaded"


def scan_source(source: dict, checked_at: str) -> dict:
    root = source["official_website"]
    robots_url = urllib.parse.urljoin(root, "/robots.txt")
    rp, robots_status = robots_parser(robots_url)
    result = {
        **source,
        "checked_at": checked_at,
        "robots_status": robots_status,
        "sitemaps_checked": [],
        "sitemap_status": "not_checked",
        "rss_feeds": [],
        "candidate_pages": [],
        "candidate_page_lastmod": {},
        "scan_status": "ok",
        "errors": [],
    }
    if robots_status.startswith("robots_unavailable"):
        result["scan_status"] = "robots_unavailable"
        return result
    if not rp.can_fetch(USER_AGENT, root):
        result["scan_status"] = "blocked_by_robots"
        return result

    sitemap_urls = rp.site_maps() or [
        urllib.parse.urljoin(root, "/sitemap.xml"),
        urllib.parse.urljoin(root, "/sitemap_index.xml"),
    ]
    discovered_urls: list[str] = []
    discovered_lastmod: dict[str, str] = {}
    checked = 0
    for sitemap_url in sitemap_urls[:MAX_SITEMAPS_PER_SOURCE]:
        if not rp.can_fetch(USER_AGENT, sitemap_url):
            continue
        text, status, final_url = fetch_text(sitemap_url)
        result["sitemaps_checked"].append({"url": sitemap_url, "http_status": status})
        checked += 1
        if status != 200 or not text:
            continue
        try:
            kind, records = parse_sitemap_records(text)
            if kind == "urlset":
                for record in records:
                    discovered_urls.append(record["url"])
                    if record.get("lastmod"):
                        discovered_lastmod[record["url"]] = record["lastmod"]
            else:
                for child_url in [row["url"] for row in records[:MAX_CHILD_SITEMAPS]]:
                    if not rp.can_fetch(USER_AGENT, child_url):
                        continue
                    child_text, child_status, _ = fetch_text(child_url)
                    result["sitemaps_checked"].append({"url": child_url, "http_status": child_status})
                    if child_status == 200 and child_text:
                        child_kind, child_records = parse_sitemap_records(child_text)
                        if child_kind == "urlset":
                            for record in child_records:
                                discovered_urls.append(record["url"])
                                if record.get("lastmod"):
                                    discovered_lastmod[record["url"]] = record["lastmod"]
            result["sitemap_status"] = "found"
        except (ET.ParseError, ValueError) as exc:
            result["errors"].append(f"sitemap_parse:{type(exc).__name__}:{exc}"[:300])
    if result["sitemap_status"] == "not_checked":
        result["sitemap_status"] = "unavailable" if checked else "not_allowed"

    result["candidate_pages"] = relevant_pages(
        list(dict.fromkeys(discovered_urls)),
        lastmod_by_url=discovered_lastmod,
    )
    result["candidate_page_lastmod"] = {
        url: discovered_lastmod[url]
        for url in result["candidate_pages"]
        if discovered_lastmod.get(url)
    }
    if result["sitemap_status"] != "found":
        homepage_text, homepage_status, final_home = fetch_text(root)
        if homepage_status == 200 and homepage_text:
            result["rss_feeds"] = parse_rss_links(homepage_text, final_home)
    result["candidate_page_count"] = len(result["candidate_pages"])
    return result


def merge_results(existing: list[dict], incoming: list[dict]) -> list[dict]:
    by_url = {row["url"]: row for row in existing if row.get("url")}
    for source in incoming:
        for url in source.get("candidate_pages", []):
            prior = by_url.get(url, {})
            by_url[url] = {
                "url": url,
                "source_domain": source["domain"],
                "source_names": source["source_names"],
                "regions": source["regions"],
                "first_discovered_at": prior.get("first_discovered_at", source["checked_at"]),
                "last_seen_at": source["checked_at"],
                "sitemap_lastmod": source.get("candidate_page_lastmod", {}).get(url, prior.get("sitemap_lastmod", "")),
                "evidence_type": "official_sitemap",
                "verification_status": "pending_official_page_review",
                "publication_status": "not_publishable",
            }
    return sorted(by_url.values(), key=lambda row: row.get("last_seen_at", ""), reverse=True)[:10000]


def source_check_interval_hours(source: dict) -> int:
    """Adapt refresh frequency to source health and signal density."""
    status = source.get("scan_status", "ok")
    if status == "blocked_by_robots":
        return 24 * 30
    if status == "robots_unavailable" or status == "error" or source.get("errors"):
        return 24
    if source.get("rss_feeds"):
        return 24
    if source.get("candidate_page_count", len(source.get("candidate_pages", []))) > 0:
        return 48
    if source.get("sitemap_status") == "found":
        return 72
    return 24 * 7


def parse_datetime(value: str, fallback_tz) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=fallback_tz)
    except (TypeError, ValueError):
        return None


def select_due_sources(
    sources: list[dict],
    source_state: dict[str, dict],
    now: datetime,
    limit: int = BATCH_SIZE,
) -> list[dict]:
    due: list[tuple[datetime, str, dict]] = []
    oldest = datetime.min.replace(tzinfo=now.tzinfo)
    for source in sources:
        previous = source_state.get(source["domain"], {})
        next_check = parse_datetime(previous.get("next_check_at", ""), now.tzinfo)
        if next_check is None or next_check <= now:
            due.append((next_check or oldest, source["domain"], source))
    due.sort(key=lambda row: (row[0], row[1]))
    return [row[2] for row in due[:max(0, limit)]]


def run_monitor() -> dict:
    sources = load_sources()
    data = {"schema_version": 1, "sources": [], "items": [], "runs": []}
    if OUTPUT.exists():
        data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    source_state = {row.get("domain"): row for row in data.get("sources", []) if row.get("domain")}
    checked_dt = datetime.now(ZoneInfo("Europe/Rome"))
    checked_at = checked_dt.isoformat(timespec="seconds")
    due_sources = select_due_sources(sources, source_state, checked_dt, limit=len(sources))
    selected = due_sources[:BATCH_SIZE]
    if not selected:
        return {
            "started_at": checked_at,
            "sources_available": len(sources),
            "due_sources_available": 0,
            "sources_checked": 0,
            "domains_checked": [],
            "sitemaps_found": 0,
            "rss_feeds_found": 0,
            "candidate_pages_seen": 0,
            "errors": [],
            "blocked_or_unavailable": 0,
            "skipped_reason": "no_sources_due",
        }
    incoming = []
    for index, source in enumerate(selected):
        try:
            incoming.append(scan_source(source, checked_at))
        except Exception as exc:
            incoming.append({
                **source, "checked_at": checked_at, "scan_status": "error",
                "errors": [f"{type(exc).__name__}: {exc}"[:300]],
                "candidate_pages": [], "rss_feeds": [], "sitemaps_checked": [],
            })
        if index < len(selected) - 1:
            time.sleep(REQUEST_DELAY)
    for result in incoming:
        interval_hours = source_check_interval_hours(result)
        result["check_interval_hours"] = interval_hours
        result["next_check_at"] = (checked_dt + timedelta(hours=interval_hours)).isoformat(timespec="seconds")
        source_state[result["domain"]] = result
    items = merge_results(data.get("items", []), incoming)
    run = {
        "started_at": checked_at,
        "sources_available": len(sources),
        "due_sources_available": len(due_sources),
        "sources_checked": len(selected),
        "domains_checked": [row["domain"] for row in selected],
        "sitemaps_found": sum(row.get("sitemap_status") == "found" for row in incoming),
        "rss_feeds_found": sum(len(row.get("rss_feeds", [])) for row in incoming),
        "candidate_pages_seen": sum(len(row.get("candidate_pages", [])) for row in incoming),
        "errors": [error for row in incoming for error in row.get("errors", [])],
        "blocked_or_unavailable": sum(row.get("scan_status") != "ok" for row in incoming),
    }
    data.update({
        "schema_version": 1,
        "updated_at": now_iso(),
        "source_count": len(sources),
        "next_source_index": (int(data.get("next_source_index", 0) or 0) + len(selected)) % max(1, len(sources)),
        "sources": sorted(source_state.values(), key=lambda row: row["domain"]),
        "items": items,
    })
    data["runs"] = ([run] + data.get("runs", []))[:90]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    original = OUTPUT.read_bytes() if args.dry_run and OUTPUT.exists() else None
    run = run_monitor()
    if args.dry_run:
        if original is None:
            OUTPUT.unlink(missing_ok=True)
        else:
            OUTPUT.write_bytes(original)
    print(json.dumps(run, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
