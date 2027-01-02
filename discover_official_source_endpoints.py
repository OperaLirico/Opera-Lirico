#!/usr/bin/env python3
"""Discover official announcement endpoints from MUR and curated institutional websites.

This monitor respects robots.txt, checks sitemap and RSS discovery metadata, and
stores candidate URLs separately from publishable opportunities. It does not
crawl arbitrary site paths or auto-publish content.
"""
from __future__ import annotations

from scripts.robots_evidence import InvalidPolicy, policy_text, require_complete

import argparse
from discovery_queue import document_base
from social_sources import priority_domains
from datetime import datetime, timedelta
from html.parser import HTMLParser
import json
import html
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
OPPORTUNITY_SEED_FILE = ROOT / "data" / "italy_official_opportunity_seeds.json"
CAPTURE_FILE = ROOT / "data" / "sources.json"
CAPTURE_POLICY = ROOT / "data" / "source_fetch_policies.json"
OUTPUT = ROOT / "data" / "italy_official_source_endpoints.json"
USER_AGENT = "OperaLab-OfficialSourceMonitor/1.0"
BATCH_SIZE = 18
REQUEST_DELAY = 0.3
TIMEOUT = 8
MAX_SITEMAPS_PER_SOURCE = 2
MAX_CHILD_SITEMAPS = 2
MAX_PAGES_PER_SOURCE = 80
RELEVANT_URL_RE = re.compile(
    r"bando|audizion|audition|concorso|competition|master.?class|canto|vocal|"
    r"ammission|selezion|opera.?studio|accademia|borsa|premio|young.?artist|"
    r"artisti|cantant|call.?for|iscrizion|formazione|corso|maestr[oi].collaborator|pianist[ai].accompagnator|repetiteur|piano.competition",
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
    opportunity_seeds = json.loads(OPPORTUNITY_SEED_FILE.read_text(encoding="utf-8")) if OPPORTUNITY_SEED_FILE.exists() else {}
    # Directory-only sources use their pinned pages in the extraction queue.
    seed_sources = [row for row in opportunity_seeds.get("sources", []) if not row.get("monitor_only")]
    by_host: dict[str, dict] = {}
    for row in conservatories + network + seed_sources:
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
        names = row.get("source_names") or ([row.get("name")] if row.get("name") else [])
        regions = row.get("regions") or ([row.get("region")] if row.get("region") else [])
        for name in names:
            if name and name not in item["source_names"]:
                item["source_names"].append(name)
        for region in regions:
            if region and region not in item["regions"]:
                item["regions"].append(region)
    return sorted(by_host.values(), key=lambda row: row["domain"])


class RssLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.base = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "base" and self.base is None:
            self.base = dict(attrs).get("href")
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
    base_url = document_base(base_url, parser.base)
    return sorted({
        url for url in {urllib.parse.urljoin(base_url, link) for link in parser.links}
        if not re.search(r"/comments/feed/?$", urllib.parse.urlsplit(url).path, re.I)
        and "feed=comments" not in urllib.parse.urlsplit(url).query.casefold()
    })


def parse_sitemap_records(xml_text: str) -> tuple[str, list[dict]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as original_error:
        repaired = re.sub(
            r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-f]+;)",
            "&amp;",
            xml_text,
            flags=re.I,
        )
        try:
            root = ET.fromstring(repaired)
        except ET.ParseError:
            recovered = parse_sitemap_records_regex(xml_text)
            if recovered:
                return recovered
            raise original_error

    tag = root.tag.rsplit("}", 1)[-1].casefold()
    records: list[dict] = []
    seen: set[str] = set()
    if tag in {"urlset", "sitemapindex"}:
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

    if tag == "rss":
        for item in root.iter():
            if item.tag.rsplit("}", 1)[-1].casefold() != "item":
                continue
            fields = {
                child.tag.rsplit("}", 1)[-1].casefold(): (child.text or "").strip()
                for child in list(item)
            }
            url = fields.get("link", "")
            if url and url not in seen:
                seen.add(url)
                records.append({
                    "url": url,
                    "lastmod": fields.get("pubdate", "") or fields.get("date", ""),
                    "title": fields.get("title", ""),
                    "description": fields.get("description", ""),
                })
        return "rss", records

    if tag == "feed":
        for entry in list(root):
            if entry.tag.rsplit("}", 1)[-1].casefold() != "entry":
                continue
            fields = {}
            url = ""
            for child in list(entry):
                child_name = child.tag.rsplit("}", 1)[-1].casefold()
                if child_name == "link" and not url:
                    url = child.attrib.get("href", "") or (child.text or "").strip()
                else:
                    fields[child_name] = (child.text or "").strip()
            if url and url not in seen:
                seen.add(url)
                records.append({
                    "url": url,
                    "lastmod": fields.get("updated", "") or fields.get("published", ""),
                    "title": fields.get("title", ""),
                    "description": fields.get("summary", "") or fields.get("content", ""),
                })
        return "feed", records

    raise ValueError(f"unsupported sitemap root: {tag}")


def parse_sitemap_records_regex(xml_text: str) -> tuple[str, list[dict]] | None:
    root_match = re.search(r"<(?:[\w.-]+:)?(urlset|sitemapindex)\b", xml_text, re.I)
    if not root_match:
        return None
    kind = root_match.group(1).casefold()
    entry_tag = "url" if kind == "urlset" else "sitemap"
    entry_re = re.compile(
        rf"<(?:[\w.-]+:)?{entry_tag}\b[^>]*>(.*?)</(?:[\w.-]+:)?{entry_tag}\s*>",
        re.I | re.S,
    )
    records = []
    seen = set()
    for match in entry_re.finditer(xml_text):
        block = match.group(1)
        loc_match = re.search(r"<(?:[\w.-]+:)?loc\b[^>]*>(.*?)</(?:[\w.-]+:)?loc\s*>", block, re.I | re.S)
        if not loc_match:
            continue
        url = html.unescape(re.sub(r"<[^>]+>", "", loc_match.group(1)).strip())
        lastmod_match = re.search(r"<(?:[\w.-]+:)?lastmod\b[^>]*>(.*?)</(?:[\w.-]+:)?lastmod\s*>", block, re.I | re.S)
        lastmod = html.unescape(lastmod_match.group(1).strip()) if lastmod_match else ""
        if url and url not in seen:
            seen.add(url)
            records.append({"url": url, "lastmod": lastmod})
    return (kind, records) if records else None


def parse_sitemap(xml_text: str) -> tuple[str, list[str]]:
    kind, records = parse_sitemap_records(xml_text)
    return kind, [row["url"] for row in records]


NON_HTML_ASSET_RE = re.compile(
    r"\.(?:jpe?g|png|gif|webp|svg|avif|bmp|tiff?|mp3|wav|mp4|mov|avi|zip|rar|docx?|xlsx?|pptx?)(?:$|[?#])",
    re.I,
)
HIGH_VALUE_URL_RE = re.compile(
    r"audizion|audition|casting|master.?class|canto|cantant|opera.?studio|"
    r"assunzione|maestr[oi].collaborator|pianist[ai].accompagnator|concorso.pianistic|piano.competition|selezion|open.?call|borsa|ammission",
    re.I,
)
PDF_URL_RE = re.compile(r"\.pdf(?:$|[?#])", re.I)
RELEVANT_FEED_CONTENT_RE = re.compile(
    r"bando|audizion|audition|casting|master.?class|canto|cantant|opera.?studio|"
    r"assunzione|maestr[oi].collaborator|pianist[ai].accompagnator|concorso.pianistic|piano.competition|selezion|open.?call|borsa|ammission|concorso|iscrizion|workshop|stage di canto|laboratorio vocale",
    re.I,
)


def sitemap_date_rank(value: str) -> int:
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", value or "")
    return int("".join(match.groups())) if match else 0


def relevant_pages(
    urls: list[str],
    limit: int = MAX_PAGES_PER_SOURCE,
    lastmod_by_url: dict[str, str] | None = None,
    content_relevant_urls: set[str] | None = None,
) -> list[str]:
    candidates: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    lastmod_by_url = lastmod_by_url or {}
    content_relevant_urls = content_relevant_urls or set()
    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        parts = urllib.parse.urlsplit(url)
        searchable = parts.path + ("?" + parts.query if parts.query else "")
        is_pdf = bool(PDF_URL_RE.search(searchable))
        content_relevant = url in content_relevant_urls
        if NON_HTML_ASSET_RE.search(searchable) or (not is_pdf and not RELEVANT_URL_RE.search(searchable) and not content_relevant):
            continue
        priority = 0 if is_pdf else (1 if HIGH_VALUE_URL_RE.search(searchable) or content_relevant else 2)
        candidates.append((priority, -sitemap_date_rank(lastmod_by_url.get(url, "")), url))
    candidates.sort()
    return [url for _, _, url in candidates[:limit]]


def fetch_text(url: str) -> tuple[str, int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read(2_500_001)
            if response.status == 200 and urllib.parse.urlsplit(url).path == "/robots.txt":
                require_complete(raw, getattr(response, "headers", {}))
            return raw.decode("utf-8", errors="replace"), response.status, response.geturl()
    except urllib.error.HTTPError as exc:
        return "", exc.code, url


def robots_parser(robots_url: str) -> tuple[urllib.robotparser.RobotFileParser, str]:
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(robots_url)
    try:
        text, status, _ = fetch_text(robots_url)
    except InvalidPolicy as exc:
        parser.parse(["User-agent: *", "Disallow: /"])
        return parser, f"robots_unavailable_{exc}"
    if status == 404:
        parser.parse([])
        return parser, "robots_missing_assume_allowed"
    if status != 200:
        parser.parse(["User-agent: *", "Disallow: /"])
        return parser, f"robots_unavailable_http_{status}"
    try:
        if len(text.encode("utf-8")) > 500_000:
            raise InvalidPolicy("oversize_robots")
        parser.parse(policy_text(text).splitlines())
    except InvalidPolicy as exc:
        parser.parse(["User-agent: *", "Disallow: /"])
        return parser, f"robots_unavailable_{exc}"
    return parser, "robots_loaded"


def html_response(text):
    """Some CMSs serve their homepage with HTTP 200 on missing sitemap paths."""
    return bool(re.match(r"^(?:\s|\ufeff|<!--.*?-->|<\?xml[^>]*>)*(?:<!doctype\s+html\b|<html\b|<head\b|<meta\b)",
                         text, re.I | re.S))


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
        "candidate_page_evidence": {},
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
    discovered_evidence: dict[str, str] = {}
    content_relevant_urls: set[str] = set()
    checked = 0

    def add_url(record: dict, evidence_type: str, content_relevant: bool = False) -> None:
        url = record.get("url", "")
        if not url:
            return
        discovered_urls.append(url)
        discovered_evidence[url] = evidence_type
        if record.get("lastmod"):
            discovered_lastmod[url] = record["lastmod"]
        if content_relevant:
            content_relevant_urls.add(url)

    def ingest_feed(feed_url: str, records: list[dict]) -> None:
        if feed_url not in result["rss_feeds"]:
            result["rss_feeds"].append(feed_url)
        for record in records:
            text = record.get("title", "") + " " + record.get("description", "")
            url = record.get("url", "")
            relevant = bool(RELEVANT_FEED_CONTENT_RE.search(text))
            path_relevant = bool(RELEVANT_URL_RE.search(urllib.parse.urlsplit(url).path))
            is_pdf = bool(PDF_URL_RE.search(url))
            if relevant or path_relevant or is_pdf:
                add_url(record, "official_rss", content_relevant=relevant)

    def ingest_sitemap_records(kind: str, records: list[dict], parent_url: str) -> None:
        if kind == "urlset":
            for record in records:
                add_url(record, "official_sitemap")
        elif kind in {"rss", "feed"}:
            ingest_feed(parent_url, records)

    for sitemap_url in sitemap_urls[:MAX_SITEMAPS_PER_SOURCE]:
        if not rp.can_fetch(USER_AGENT, sitemap_url):
            continue
        text, status, final = fetch_text(sitemap_url)
        result["sitemaps_checked"].append({"url": sitemap_url, "http_status": status})
        checked += 1
        if status != 200 or not text:
            continue
        if html_response(text):
            result["sitemaps_checked"][-1].update(response_type="html", final_url=final)
            continue
        try:
            kind, records = parse_sitemap_records(text)
            if kind == "sitemapindex":
                result["sitemap_status"] = "found"
                for child_url in [row["url"] for row in records[:MAX_CHILD_SITEMAPS]]:
                    if not rp.can_fetch(USER_AGENT, child_url):
                        continue
                    child_text, child_status, _ = fetch_text(child_url)
                    result["sitemaps_checked"].append({"url": child_url, "http_status": child_status})
                    if child_status != 200 or not child_text:
                        continue
                    if html_response(child_text):
                        result["sitemaps_checked"][-1]["response_type"] = "html"
                        continue
                    try:
                        child_kind, child_records = parse_sitemap_records(child_text)
                    except (ET.ParseError, ValueError) as exc:
                        result["errors"].append(f"sitemap_parse:{type(exc).__name__}:{exc}"[:300])
                        continue
                    ingest_sitemap_records(child_kind, child_records, child_url)
            else:
                ingest_sitemap_records(kind, records, sitemap_url)
                result["sitemap_status"] = "found" if kind == "urlset" else "rss_found"
        except (ET.ParseError, ValueError) as exc:
            result["errors"].append(f"sitemap_parse:{type(exc).__name__}:{exc}"[:300])

    if result["sitemap_status"] == "not_checked":
        result["sitemap_status"] = "unavailable" if checked else "not_allowed"

    if result["sitemap_status"] not in {"found", "rss_found"}:
        homepage_text, homepage_status, final_home = fetch_text(root)
        if homepage_status == 200 and homepage_text:
            # A same-site home page can expose announcement links without a feed.
            if host_of(final_home) == source["domain"]:
                parser = RssLinkParser()
                parser.feed(homepage_text)
                base = document_base(final_home, parser.base)
                for match in re.finditer(r"""<a\b[^>]*?\shref\s*=\s*["']([^"'<>\s]+)["']""", homepage_text, re.I):
                    try:
                        link = urllib.parse.urljoin(base, html.unescape(match[1]))
                        parts = urllib.parse.urlsplit(link)
                        if (parts.scheme in ("https", "http") and not parts.username and not parts.port
                                and host_of(link) == source["domain"] and "@" not in parts.path
                                and RELEVANT_URL_RE.search(parts.path)):
                            add_url({"url":link.split("#")[0]}, "official_homepage")
                    except ValueError:
                        continue
            for feed_url in parse_rss_links(homepage_text, final_home)[:MAX_SITEMAPS_PER_SOURCE]:
                if not rp.can_fetch(USER_AGENT, feed_url):
                    continue
                feed_text, feed_status, _ = fetch_text(feed_url)
                if feed_status != 200 or not feed_text:
                    continue
                if html_response(feed_text):
                    result["errors"].append("rss_expected_xml_got_html")
                    continue
                try:
                    feed_kind, feed_records = parse_sitemap_records(feed_text)
                    if feed_kind in {"rss", "feed"}:
                        ingest_feed(feed_url, feed_records)
                except (ET.ParseError, ValueError) as exc:
                    result["errors"].append(f"rss_parse:{type(exc).__name__}:{exc}"[:300])

    result["candidate_pages"] = relevant_pages(
        list(dict.fromkeys(discovered_urls)),
        lastmod_by_url=discovered_lastmod,
        content_relevant_urls=content_relevant_urls,
    )
    result["candidate_page_lastmod"] = {
        url: discovered_lastmod[url]
        for url in result["candidate_pages"]
        if discovered_lastmod.get(url)
    }
    result["candidate_page_evidence"] = {
        url: discovered_evidence.get(url, "official_sitemap")
        for url in result["candidate_pages"]
    }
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
                "evidence_type": source.get("candidate_page_evidence", {}).get(url, "official_sitemap"),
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
    has_candidates = source.get("candidate_page_count", len(source.get("candidate_pages", []))) > 0
    if source.get("rss_feeds") and has_candidates:
        return 24
    if has_candidates:
        return 48
    if source.get("rss_feeds"):
        return 72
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



def captured_notice_candidates(config: list[dict], snapshots: list[dict], trusted: set[str], now: datetime) -> list[dict]:
    """Reuse opted-in first-party captures for review, never to register a publisher."""
    by_identity = {(f"source-{row['number']}", row["url"]): row for row in snapshots if "number" in row and "url" in row}
    seen, items = set(), []
    for pin in config:
        policy = pin.get("captured_notice_review")
        if not isinstance(policy, dict):
            continue
        landing = pin["url"]
        domain = host_of(landing)
        row = by_identity.get((pin["source_id"], landing))
        if (domain in trusted or not row or row.get("status") != "ok" or row.get("http_status") != 200
                or row.get("stale") is not False or row.get("last_attempt_status") != "ok"):
            continue
        stamp = row.get("last_success_at", "")
        try:
            age = now - datetime.fromisoformat(stamp)
        except (TypeError, ValueError):
            continue
        if not timedelta(0) <= age <= timedelta(days=7):
            continue
        # The same page may list past editions below an archive heading. An anchor
        # must occur in the current text; ambiguous labels in both sections are held.
        active, archive = set(), set()
        section = active
        for line in row.get("page_text", "").splitlines():
            label = " ".join(line.casefold().split())
            if label in {"eventi terminati", "eventi passati", "archivio", "past events"}:
                section = archive
            section.add(label)
        origin = urllib.parse.urlsplit(landing)
        for link in row.get("relevant_links", []):
            text = " ".join(link.get("text", "").split())
            label = text.casefold()
            if (link.get("link_type") != "official_document" or label not in active or label in archive
                    or not re.search(r"\b(?:bando|avviso|regolamento)\b", label)
                    or re.search(r"\b(?:modulo|domanda|estratti|allegato|application form)\b", label)
                    or not re.search(r"audizion|concors|selezion|master.?class", label)
                    or not {str(now.year), str(now.year + 1)}.intersection(re.findall(r"\b20\d{2}\b", label))):
                continue
            try:
                url = urllib.parse.urldefrag(link["url"]).url
                parts = urllib.parse.urlsplit(url)
                if (parts.scheme != "https" or parts.netloc.lower() != origin.netloc.lower()
                        or parts.query or not parts.path.lower().endswith(".pdf") or url in seen):
                    continue
            except (KeyError, ValueError):
                continue
            seen.add(url)
            items.append({
                "url": url, "discovered_from_url": landing, "source_domain": domain,
                "source_names": [row["source"]], "regions": policy.get("regions", []),
                "anchor_text": text, "first_discovered_at": now.isoformat(timespec="seconds"),
                "last_seen_at": stamp, "evidence_type": "registered_capture_notice",
                "verification_status": "pending_official_page_review", "publication_status": "not_publishable",
            })
    return items


def run_monitor() -> dict:
    sources = load_sources()
    data = {"schema_version": 1, "sources": [], "items": [], "runs": []}
    if OUTPUT.exists():
        data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    source_state = {row.get("domain"): row for row in data.get("sources", []) if row.get("domain")}
    checked_dt = datetime.now(ZoneInfo("Europe/Rome"))
    checked_at = checked_dt.isoformat(timespec="seconds")
    # Pescara moved to conservatoriope.it. Keep the old URL history, but stop polling the retired host.
    active_hosts = {x["domain"] for x in sources}
    for retired, current in (("conservatoriopescara.it", "conservatoriope.it"),
                             ("istitutobellini.it", "conservatoriocatania.it"),
                             ("istitutobraga.it", "conservatoriobraga.it")):
        if current in active_hosts and retired not in active_hosts:
            source_state.pop(retired, None)
    due_sources = select_due_sources(sources, source_state, checked_dt, limit=len(sources))
    # Reserve at most four due slots. A post never overrides a host's cooldown.
    feeds = ROOT / "data/italy_discovery_leads.json"
    leads = json.loads(feeds.read_text(encoding="utf-8")).get("items", []) if feeds.exists() else []
    matches = priority_domains(leads, due_sources)
    priority = [s for s in due_sources if s["domain"] in matches][:4]
    selected = (priority + [s for s in due_sources if s not in priority])[:BATCH_SIZE]
    opportunity_seeds = json.loads(OPPORTUNITY_SEED_FILE.read_text(encoding="utf-8")) if OPPORTUNITY_SEED_FILE.exists() else {}
    policies = json.loads(CAPTURE_POLICY.read_text(encoding="utf-8")) if CAPTURE_POLICY.exists() else {}
    pins = [entry for entry in policies.get("entries", []) if "captured_notice_review" in entry]
    snapshots = json.loads(CAPTURE_FILE.read_text(encoding="utf-8")) if pins and CAPTURE_FILE.exists() else []
    # The publisher trusts endpoint source domains, not isolated candidate items. Never
    # insert captured sites into sources or expand discovery on already publishable hosts.
    trusted = set(source_state) | active_hosts
    existing = {row["url"] for row in data.get("items", [])}
    captured = [r for r in captured_notice_candidates(pins, snapshots, trusted, checked_dt) if r["url"] not in existing]
    if not selected and not captured:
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
    from concurrent.futures import ThreadPoolExecutor
    def read_one(source):
        try:
            return scan_source(source, checked_at)
        except Exception as exc:
            return {
                **source, "checked_at": checked_at, "scan_status": "error",
                "errors": [f"{type(exc).__name__}: {exc}"[:300]],
                "candidate_pages": [], "rss_feeds": [], "sitemaps_checked": [],
            }
    # at most one scan per domain, bounded parallelism across unrelated publishers
    with ThreadPoolExecutor(max_workers=5) as pool:
        incoming = list(pool.map(read_one, selected))
    for result in incoming:
        interval_hours = source_check_interval_hours(result)
        result["check_interval_hours"] = interval_hours
        result["next_check_at"] = (checked_dt + timedelta(hours=interval_hours)).isoformat(timespec="seconds")
        source_state[result["domain"]] = result
    items = merge_results(data.get("items", []) + captured, incoming)
    items_by_url = {row.get("url"): row for row in items if row.get("url")}
    for seed in opportunity_seeds.get("pages", []):
        url = seed.get("url", "")
        if not url:
            continue
        prior = items_by_url.get(url, {})
        items_by_url[url] = {
            **prior,
            **seed,
            "first_discovered_at": prior.get("first_discovered_at", seed.get("first_discovered_at", checked_at)),
            "last_seen_at": max(prior.get("last_seen_at", ""), seed.get("last_seen_at", checked_at)),
        }
    items = sorted(items_by_url.values(), key=lambda row: row.get("last_seen_at", ""), reverse=True)[:10000]
    run = {
        "started_at": checked_at,
        "sources_available": len(sources),
        "due_sources_available": len(due_sources),
        "sources_checked": len(selected),
        "captured_notices_added": len(captured),
        "domains_checked": [row["domain"] for row in selected],
        "sitemaps_found": sum(row.get("sitemap_status") in {"found", "rss_found"} for row in incoming),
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
