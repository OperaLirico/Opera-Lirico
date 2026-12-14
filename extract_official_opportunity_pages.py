#!/usr/bin/env python3
"""Fetch and classify official sitemap candidates without auto-publishing them."""
from __future__ import annotations

import argparse
from datetime import datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path
from zoneinfo import ZoneInfo

from discover_italian_vocal_web import ITALIAN_MONTHS, extract_event_dates, event_date_status

ROOT = Path(__file__).resolve().parent
ENDPOINTS = ROOT / "data" / "italy_official_source_endpoints.json"
OPPORTUNITY_SEED_FILE = ROOT / "data" / "italy_official_opportunity_seeds.json"
OUTPUT = ROOT / "data" / "italy_official_page_reviews.json"
USER_AGENT = "OperaLab-OfficialPageReview/1.0"
BATCH_SIZE = 72
EXTRACTOR_VERSION = 5
TIMEOUT = 10
DELAY = 0.3
MAX_BYTES = 5_000_000
MAX_PDF_PAGES = 10
MAX_TEXT = 20_000
VOICE_RE = re.compile(
    r"canto lirico|canto|cantant|soprano|mezzosoprano|contralto|tenore|tenor|baritono|basso|"
    r"vocal|voice|opera singer|opera studio|cantante liric",
    re.I,
)
OPPORTUNITY_RE = re.compile(
    r"bando|audizion|audition|casting|selezion|concorso|competition|open call|"
    r"master.?class|iscrizion|ammission|workshop|stage di canto|laboratorio vocale|"
    r"borsa di studio|premio|prova di ammissione|young artist",
    re.I,
)
FACULTY_ADMIN_RE = re.compile(
    r"reclutamento.{0,80}docent|bando docenti|personale docente|incarico di insegnamento|"
    r"graduatoria d[’']istituto|concorso pubblico.{0,100}docent|"
    r"bando.{0,100}insegnament|selezione.{0,100}insegnament|docenza",
    re.I,
)
INSTRUMENTAL_ONLY_RE = re.compile(
    r"violino|violin|violoncello|cello|pianoforte|flauto|clarinetto|oboe|fagotto|"
    r"tromba|trombone|arpa|chitarra|percussioni",
    re.I,
)

ORCHESTRA_RE = re.compile(r"orchestra|orchestrale|strumentisti|musicisti|professori d[’']orchestra", re.I)
SINGER_SPECIFIC_RE = re.compile(
    r"cantant|soprano|soprani|mezzosoprano|contralto|tenore|tenor|baritono|basso|voci liriche|"
    r"opera singer|singer|vocalist|voce lirica",
    re.I,
)
MONTH_PATTERN = "|".join(ITALIAN_MONTHS)
DATE_MENTION_RE = re.compile(
    rf"(?<!\d)(?:20\d{{2}}-\d{{1,2}}-\d{{1,2}}|"
    rf"\d{{1,2}}[./-]\d{{1,2}}[./-]20\d{{2}}|"
    rf"\d{{1,2}}(?:\s*(?:e|al|,|/|–|-)\s*\d{{1,2}})?\s+(?:di\s+)?"
    rf"(?:{MONTH_PATTERN})\s+20\d{{2}})(?!\d)",
    re.I,
)
DEADLINE_CONTEXT_RE = re.compile(
    r"scadenza|entro(?: e non oltre)?|termine ultimo|domande.{0,80}(?:entro|scadenz)|"
    r"iscrizioni.{0,80}(?:entro|scadenz)|presentare.{0,60}domand|invio.{0,60}domand|"
    r"deadline|applications? close|apply by",
    re.I,
)
EVENT_CONTEXT_RE = re.compile(
    r"audizion|si terr|si svolger|avr[aà] luogo|dal.{0,30}al|master.?class|"
    r"corso|stage|lezion|svolgimento|date dell",
    re.I,
)


def now_iso() -> str:
    return datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds")


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


class PageParser(HTMLParser):
    SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside"}
    SKIP_CLASSES = {"sidebar", "widget-area", "related-posts", "related-content", "site-navigation", "main-navigation", "breadcrumb", "cookie-banner", "cookie-notice", "cookie-consent"}
    SKIP_IDS = {"secondary", "sidebar", "site-header", "site-footer", "navigation", "menu"}
    CONTENT_CLASSES = {
        "entry-content", "post-content", "article-content", "main-content",
        "page-content", "site-main", "content-area", "primary-content", "primary",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.content_heading_parts: list[str] = []
        self.fallback_heading_parts: list[str] = []
        self.content_text_parts: list[str] = []
        self.fallback_text_parts: list[str] = []
        self.meta_description = ""
        self.in_title = False
        self.in_heading = False
        self.skip_depth = 0
        self.content_depth = 0
        self.tag_stack: list[tuple[str, bool, bool]] = []
        self.anchor_stack: list[dict] = []
        self.links: list[dict] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        values = {key.lower(): value or "" for key, value in attrs}
        classes = set(values.get("class", "").casefold().split())
        identifiers = set(values.get("id", "").casefold().split())
        is_skip = tag in self.SKIP_TAGS or bool(classes & self.SKIP_CLASSES) or bool(identifiers & self.SKIP_IDS)
        is_content = tag in {"main", "article"} or bool((classes | identifiers) & self.CONTENT_CLASSES)
        self.tag_stack.append((tag, is_skip, is_content))
        if is_skip:
            self.skip_depth += 1
        if is_content:
            self.content_depth += 1
        if tag == "a":
            self.anchor_stack.append({
                "href": values.get("href", ""),
                "title": values.get("title", ""),
                "text": [],
                "in_content": bool(self.content_depth and not self.skip_depth),
            })
        if tag == "title":
            self.in_title = True
        if tag in {"h1", "h2"}:
            self.in_heading = True
        if tag == "meta" and values.get("name", "").casefold() in {"description", "og:description"}:
            self.meta_description = values.get("content", "")[:1000]

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "a" and self.anchor_stack:
            anchor = self.anchor_stack.pop()
            anchor["text"] = clean_text(" ".join(anchor["text"]))
            if anchor.get("href"):
                self.links.append(anchor)
        if tag == "title":
            self.in_title = False
        if tag in {"h1", "h2"}:
            self.in_heading = False
        for index in range(len(self.tag_stack) - 1, -1, -1):
            stacked_tag, is_skip, is_content = self.tag_stack.pop()
            if is_skip and self.skip_depth:
                self.skip_depth -= 1
            if is_content and self.content_depth:
                self.content_depth -= 1
            if stacked_tag == tag:
                break

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        for anchor in self.anchor_stack:
            anchor["text"].append(data)
        if self.in_title:
            self.title_parts.append(data)
        if self.in_heading:
            if self.content_depth:
                self.content_heading_parts.append(data)
            else:
                self.fallback_heading_parts.append(data)
        if not self.skip_depth:
            self.fallback_text_parts.append(data)
            if self.content_depth:
                self.content_text_parts.append(data)


def extract_html_page(html: str, base_url: str = "") -> dict:
    parser = PageParser()
    parser.feed(html)
    content_text = parser.content_text_parts or parser.fallback_text_parts
    content_headings = parser.content_heading_parts or parser.fallback_heading_parts
    base_host = (urllib.parse.urlsplit(base_url).hostname or "").casefold().removeprefix("www.")
    pdf_links: list[str] = []
    related_announcement_links: list[dict] = []
    for anchor in parser.links:
        href = urllib.parse.urljoin(base_url, anchor["href"])
        parts = urllib.parse.urlsplit(href)
        anchor_label = " ".join((anchor.get("text", ""), anchor.get("title", "")))
        is_pdf = bool(re.search(r"\.pdf(?:$|[?#])", parts.path + ("?" + parts.query if parts.query else ""), re.I))
        labelled_pdf = bool(re.search(r"\bpdf\b", anchor_label, re.I))
        same_site = bool(parts.hostname) and (
            parts.hostname.casefold().removeprefix("www.") == base_host
            or (base_host and parts.hostname.casefold().removeprefix("www.").endswith("." + base_host))
        )
        if href.startswith(("http://", "https://")) and same_site and (is_pdf or labelled_pdf):
            if href not in pdf_links:
                pdf_links.append(href)
        signal_text = anchor_label + " " + parts.path
        if (
            href.startswith(("http://", "https://"))
            and same_site
            and anchor.get("in_content")
            and not is_pdf
            and VOICE_RE.search(signal_text)
            and OPPORTUNITY_RE.search(signal_text)
            and href.rstrip("/") != base_url.rstrip("/")
        ):
            if href not in {row["url"] for row in related_announcement_links}:
                related_announcement_links.append({"url": href, "anchor_text": clean_text(anchor_label)[:240]})
    return {
        "title": clean_text(" ".join(parser.title_parts))[:500],
        "heading": clean_text(" ".join(content_headings))[:500],
        "meta_description": clean_text(parser.meta_description)[:1000],
        "text": clean_text(" ".join(content_text))[:MAX_TEXT],
        "pdf_links": pdf_links[:20],
        "related_announcement_links": related_announcement_links[:20],
    }


def classify_date_mentions(text: str) -> list[dict]:
    mentions: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for match in DATE_MENTION_RE.finditer(text or ""):
        dates = extract_event_dates(match.group(0))
        before = text[max(0, match.start() - 45):match.start()]
        after = text[match.end():min(len(text), match.end() + 45)]
        before_local = re.split(r"[.!?;\n]", before)[-1]
        after_local = re.split(r"[.!?;\n]", after)[0]
        context = before_local + " " + after_local
        if re.match(r"T\d{2}:\d{2}", text[match.end():]):
            role = "unknown"
        elif DEADLINE_CONTEXT_RE.search(before_local) or DEADLINE_CONTEXT_RE.search(after_local):
            role = "application_deadline"
        elif EVENT_CONTEXT_RE.search(context):
            role = "event_date"
        else:
            role = "unknown"
        evidence = clean_text(text[max(0, match.start() - 90):min(len(text), match.end() + 90)])[:220]
        for date in dates:
            key = (date, role)
            if key in seen:
                continue
            seen.add(key)
            mentions.append({"date": date, "role": role, "evidence": evidence})
    return mentions


def classify_page(title: str, description: str, text: str, url: str) -> dict:
    primary_text = text if len(clean_text(text)) >= 80 else description
    combined = " ".join((title, primary_text[:MAX_TEXT]))
    has_voice = bool(VOICE_RE.search(combined))
    has_singer_specific = bool(SINGER_SPECIFIC_RE.search(combined))
    has_opportunity = bool(OPPORTUNITY_RE.search(combined))
    is_faculty_admin = bool(FACULTY_ADMIN_RE.search(combined))
    orchestra_only = bool(ORCHESTRA_RE.search(combined)) and not has_singer_specific
    instrumental_only = (bool(INSTRUMENTAL_ONLY_RE.search(combined)) and not has_voice) or orchestra_only
    if is_faculty_admin:
        classification = "excluded_faculty_admin"
    elif instrumental_only:
        classification = "excluded_instrumental_only"
    elif has_voice and has_opportunity:
        classification = "potential_vocal_opportunity"
    elif has_voice:
        classification = "vocal_reference"
    else:
        classification = "not_vocal"
    dates = extract_event_dates(combined)
    date_mentions = classify_date_mentions(combined)
    deadlines = sorted({row["date"] for row in date_mentions if row["role"] == "application_deadline"})
    event_dates = sorted({row["date"] for row in date_mentions if row["role"] == "event_date"})
    return {
        "classification": classification,
        "has_voice_signal": has_voice,
        "has_singer_specific_signal": has_singer_specific,
        "has_opportunity_signal": has_opportunity,
        "event_date_candidates": dates,
        "application_deadline_candidates": deadlines,
        "classified_event_date_candidates": event_dates,
        "date_mentions": date_mentions,
        "event_date_status": event_date_status(dates),
    }


def get_robots(root: str) -> tuple[urllib.robotparser.RobotFileParser | None, str]:
    robots_url = urllib.parse.urljoin(root, "/robots.txt")
    request = urllib.request.Request(robots_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            text = response.read(500_000).decode("utf-8", errors="replace")
        parser = urllib.robotparser.RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(text.splitlines())
        return parser, "loaded"
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            parser = urllib.robotparser.RobotFileParser()
            parser.set_url(robots_url)
            parser.parse([])
            return parser, "missing_assume_allowed"
        return None, f"http_{exc.code}"
    except Exception as exc:
        return None, f"error_{type(exc).__name__}"


def fetch_page(url: str) -> tuple[bytes, int, str, str, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,*/*"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                return b"", response.status, response.headers.get("Content-Type", ""), response.geturl(), "too_large"
            return body, response.status, response.headers.get("Content-Type", ""), response.geturl(), response.headers.get("Last-Modified", "")
    except urllib.error.HTTPError as exc:
        return b"", exc.code, exc.headers.get("Content-Type", ""), url, ""
    except Exception as exc:
        return b"", 0, "", url, f"{type(exc).__name__}: {exc}"[:300]


def scan_pdf(data: bytes) -> tuple[str, str]:
    """Bound CPU and raster size. OCR is discovery evidence only."""
    import shutil
    import subprocess
    import tempfile
    if not all(shutil.which(x) for x in ("pdftoppm", "tesseract")):
        return "", "pdf_no_text_requires_ocr"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["pdftoppm", "-l", "3", "-scale-to", "1800", "-", "page"],
                           input=data, cwd=tmp, timeout=12, check=True, capture_output=True)
            lines = []
            for page in sorted(Path(tmp).glob("page-*.ppm")):
                result = subprocess.run(["tesseract", str(page), "stdout", "-l", "ita+eng"],
                                        timeout=10, check=True, capture_output=True)
                lines.append(result.stdout.decode("utf-8", "replace"))
            text = clean_text(" ".join(lines))
            return text[:MAX_TEXT], "pdf_ocr_pending" if text else "pdf_ocr_empty"
    except (OSError, subprocess.SubprocessError) as error:
        return "", "pdf_ocr_error:" + type(error).__name__


def extract_pdf(data: bytes) -> tuple[str, str]:
    try:
        from pypdf import PdfReader
    except ImportError:
        return "", "pdf_parser_unavailable"
    try:
        reader = PdfReader(BytesIO(data), strict=False)
        text = "\n".join((page.extract_text() or "") for page in reader.pages[:MAX_PDF_PAGES])
        cleaned = clean_text(text)
        return (cleaned[:MAX_TEXT], "pdf_text") if cleaned else scan_pdf(data)
    except Exception as exc:
        return "", f"pdf_parse_error:{type(exc).__name__}"


def page_text(body: bytes, content_type: str, url: str) -> tuple[dict, str]:
    is_pdf = "pdf" in content_type.casefold() or url.casefold().endswith(".pdf") or body.startswith(b"%PDF-")
    if is_pdf:
        text, status = extract_pdf(body)
        return {
            "title": "",
            "heading": "",
            "meta_description": "",
            "text": text,
        }, status
    charset_match = re.search(r"charset=([\w-]+)", content_type, re.I)
    encoding = charset_match.group(1) if charset_match else "utf-8"
    html = body.decode(encoding, errors="replace")
    return extract_html_page(html, url), "html"


def extraction_start_index(data: dict) -> int:
    if data.get("extractor_version") != EXTRACTOR_VERSION:
        return 0
    return int(data.get("next_page_index", 0) or 0)


def is_currently_reviewed(row: dict) -> bool:
    """Only skip pages successfully fetched or explicitly disallowed by robots."""
    return (
        int(row.get("extractor_version", 0) or 0) >= EXTRACTOR_VERSION
        and row.get("fetch_status") in {"ok", "blocked_by_robots"}
    )


PDF_CANDIDATE_RE = re.compile(r"\.pdf(?:$|[?#])", re.I)
HIGH_VALUE_PAGE_RE = re.compile(
    r"audizion|audition|casting|master.?class|canto|cantant|opera.?studio|"
    r"selezion|open.?call|borsa|ammission|concorso",
    re.I,
)


def rotating_batch_advance(selected: list[dict]) -> int:
    """Advance the cursor only by pages taken from the rotating general queue."""
    return sum(1 for row in selected if not row.get("_selected_as_priority", False))


def select_page_batch(
    items: list[dict],
    start_index: int,
    batch_size: int = BATCH_SIZE,
    reviewed_urls: set[str] | None = None,
) -> list[dict]:
    if not items or batch_size < 1:
        return []
    reviewed_urls = reviewed_urls or set()
    selected: list[dict] = []
    selected_urls: set[str] = set()

    def recency(row: dict) -> str:
        return row.get("sitemap_lastmod") or row.get("last_seen_at") or row.get("first_discovered_at") or ""

    pdfs = [
        row for row in items
        if row.get("url") not in reviewed_urls
        and (row.get("evidence_type") == "official_page_pdf_link" or PDF_CANDIDATE_RE.search(row.get("url", "")))
    ]
    pdfs.sort(key=recency, reverse=True)
    for row in pdfs[:max(1, batch_size // 2)]:
        selected.append({**row, "_selected_as_priority": True})
        selected_urls.add(row.get("url", ""))

    high_value = [
        row for row in items
        if row.get("url") not in reviewed_urls
        and row.get("url") not in selected_urls
        and (
            row.get("evidence_type") == "official_related_announcement_link"
            or HIGH_VALUE_PAGE_RE.search(row.get("url", ""))
        )
        and not (
            row.get("evidence_type") == "official_page_pdf_link"
            or PDF_CANDIDATE_RE.search(row.get("url", ""))
        )
    ]
    high_value.sort(key=lambda row: (row.get("_related_lead",False),recency(row)), reverse=True)
    for row in high_value[:max(1, batch_size // 4)]:
        selected.append({**row, "_selected_as_priority": True})
        selected_urls.add(row.get("url", ""))

    start = start_index % len(items)
    for offset in range(len(items)):
        row = items[(start + offset) % len(items)]
        url = row.get("url", "")
        if url in selected_urls:
            continue
        selected.append({**row, "_selected_as_priority": False})
        selected_urls.add(url)
        if len(selected) >= batch_size:
            break
    return selected[:batch_size]


def merge_page_reviews(existing: list[dict], incoming: list[dict]) -> list[dict]:
    by_url = {row["url"]: row for row in existing if row.get("url")}
    for row in incoming:
        prior = by_url.get(row["url"], {})
        item = {**prior, **row}
        item["first_seen_at"] = prior.get("first_seen_at", row["extracted_at"])
        if row.get("content_sha256") and prior.get("content_sha256") and prior.get("content_sha256") != row.get("content_sha256"):
            if prior.get("review_status") in {"verified", "approved", "published"}:
                item["review_status"] = "needs_re_review"
                item["publication_status"] = "not_publishable"
            else:
                item["review_status"] = "pending_source_verification"
                item["publication_status"] = "not_publishable"
        else:
            item["review_status"] = prior.get("review_status") or row.get("review_status", "pending_source_verification")
            item["publication_status"] = prior.get("publication_status", "not_publishable")
        by_url[row["url"]] = item
    for item in by_url.values():
        if item.get("content_excerpt"):
            item["content_excerpt"] = item["content_excerpt"][:700]
        if item.get("meta_description"):
            item["meta_description"] = item["meta_description"][:500]
    return sorted(by_url.values(), key=lambda row: row.get("last_seen_at", ""), reverse=True)[:15000]


def run_extraction(batch_size: int = BATCH_SIZE) -> dict:
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    endpoint_doc = json.loads(ENDPOINTS.read_text(encoding="utf-8"))
    opportunity_seeds = json.loads(OPPORTUNITY_SEED_FILE.read_text(encoding="utf-8")) if OPPORTUNITY_SEED_FILE.exists() else {}
    data = {"schema_version": 1, "pages": [], "runs": []}
    if OUTPUT.exists():
        data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    candidates_by_url = {row.get("url"): row for row in endpoint_doc.get("items", []) if row.get("url")}
    for seed in opportunity_seeds.get("pages", []):
        if seed.get("url"):
            candidates_by_url.setdefault(seed["url"], seed)
    previous = {row["url"]: row for row in data.get("pages", [])}
    candidates = list(candidates_by_url.values())
    # News feeds point to aggregators. Use publisher matches to prioritize
    # already trusted endpoints without treating a feed URL as evidence.
    leads_path = ROOT / "data/italy_discovery_leads.json"
    if leads_path.exists():
        leads = json.loads(leads_path.read_text(encoding="utf-8"))["items"]
        domains = {lead.get("publisher_domain") for lead in leads
                   if lead.get("category") != "institutional_vocal_reference"
                   and lead.get("freshness_status") == "recent"}
        candidates = [{**row, "_related_lead": row.get("source_domain") in domains}
                      for row in candidates]
    start = extraction_start_index(data)
    selected = select_page_batch(
        candidates,
        start,
        batch_size=batch_size,
        reviewed_urls={
            row.get("url", "")
            for row in data.get("pages", [])
            if is_currently_reviewed(row)
        },
    )
    sources = {row["domain"]: row for row in endpoint_doc.get("sources", [])}
    sources.update({row["domain"]: row for row in opportunity_seeds.get("sources", []) if row.get("domain")})
    robots_cache: dict[str, tuple[urllib.robotparser.RobotFileParser | None, str]] = {}
    extracted_at = now_iso()
    incoming: list[dict] = []
    errors: list[dict] = []
    for index, candidate in enumerate(selected):
        domain = candidate.get("source_domain", "")
        source = sources.get(domain, {})
        root = source.get("official_website", f"https://{domain}/")
        if domain not in robots_cache:
            robots_cache[domain] = get_robots(root)
        robot, robot_status = robots_cache[domain]
        if robot is None or not robot.can_fetch(USER_AGENT, candidate["url"]):
            incoming.append({
                "url": candidate["url"], "source_domain": domain,
                "regions": candidate.get("regions", []), "source_names": candidate.get("source_names", []),
                "extracted_at": extracted_at, "last_seen_at": extracted_at,
                "fetch_status": "robots_unavailable" if robot is None else "blocked_by_robots",
                "robots_status": robot_status,
                "extractor_version": EXTRACTOR_VERSION,
                "classification": "not_reviewed", "review_status": "pending_source_verification",
                "publication_status": "not_publishable",
            })
            continue
        body, status, content_type, final_url, last_modified = fetch_page(candidate["url"])
        if status != 200 or not body:
            error = last_modified if status in (0, 200) and last_modified else ("empty_body" if status == 200 else f"HTTP {status}")
            errors.append({"url": candidate["url"], "error": error})
            incoming.append({
                "url": candidate["url"], "source_domain": domain,
                "regions": candidate.get("regions", []), "source_names": candidate.get("source_names", []),
                "extracted_at": extracted_at, "last_seen_at": extracted_at,
                "fetch_status": "fetch_error", "fetch_error": error,
                "extractor_version": EXTRACTOR_VERSION,
                "classification": "not_reviewed", "review_status": "pending_source_verification",
                "publication_status": "not_publishable",
            })
        elif (prior := previous.get(candidate["url"])) and prior.get("content_sha256") == sha256(body).hexdigest() and prior.get("extractor_version") == EXTRACTOR_VERSION and prior.get("final_url") == final_url and prior.get("extraction_status") in ("html", "pdf_text"):
            incoming.append({**prior, "last_seen_at": extracted_at, "fetch_status": "ok"})
        else:
            extracted, extraction_status = page_text(body, content_type, final_url)
            classification = classify_page(extracted["title"] or extracted["heading"], extracted["meta_description"], extracted["text"], final_url)
            related_links = extracted.get("related_announcement_links", [])
            if related_links and not VOICE_RE.search(extracted["title"] or extracted["heading"]):
                classification["classification"] = "vocal_reference"
            incoming.append({
                "url": candidate["url"], "final_url": final_url,
                "source_domain": domain,
                "regions": candidate.get("regions", []), "source_names": candidate.get("source_names", []),
                "extracted_at": extracted_at, "last_seen_at": extracted_at,
                "last_modified": last_modified,
                "fetch_status": "ok", "content_type": content_type,
                "extractor_version": EXTRACTOR_VERSION,
                "extraction_status": extraction_status,
                "title": extracted["title"] or extracted["heading"],
                "meta_description": extracted["meta_description"],
                "content_excerpt": extracted["text"][:2500],
                "pdf_links": extracted.get("pdf_links", []),
                "related_announcement_links": extracted.get("related_announcement_links", []),
                "content_sha256": sha256(body).hexdigest(),
                **classification,
                "review_status": "pending_source_verification",
                "publication_status": "not_publishable",
            })
        if index < len(selected) - 1:
            time.sleep(DELAY)

    merged = merge_page_reviews(data.get("pages", []), incoming)
    discovered_pdf_items = []
    discovered_related_items = []
    known_urls = {row.get("url") for row in endpoint_doc.get("items", [])}
    for page in incoming:
        if page.get("fetch_status") != "ok":
            continue
        for pdf_url in page.get("pdf_links", []):
            if pdf_url in known_urls:
                continue
            known_urls.add(pdf_url)
            discovered_pdf_items.append({
                "url": pdf_url,
                "source_domain": page.get("source_domain", ""),
                "source_names": page.get("source_names", []),
                "regions": page.get("regions", []),
                "first_discovered_at": extracted_at,
                "last_seen_at": extracted_at,
                "evidence_type": "official_page_pdf_link",
                "verification_status": "pending_official_page_review",
                "publication_status": "not_publishable",
            })
        for related in page.get("related_announcement_links", []):
            related_url = related.get("url", "")
            if not related_url or related_url in known_urls:
                continue
            known_urls.add(related_url)
            discovered_related_items.append({
                "url": related_url,
                "source_domain": page.get("source_domain", ""),
                "source_names": page.get("source_names", []),
                "regions": page.get("regions", []),
                "first_discovered_at": extracted_at,
                "last_seen_at": extracted_at,
                "anchor_text": related.get("anchor_text", ""),
                "evidence_type": "official_related_announcement_link",
                "verification_status": "pending_official_page_review",
                "publication_status": "not_publishable",
            })
    new_endpoint_items = discovered_pdf_items + discovered_related_items
    if new_endpoint_items:
        endpoint_doc["items"] = endpoint_doc.get("items", []) + new_endpoint_items
        endpoint_doc["updated_at"] = now_iso()
        ENDPOINTS.write_text(json.dumps(endpoint_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    run = {
        "started_at": extracted_at,
        "candidate_pages_available": len(candidates),
        "pages_checked": len(selected),
        "potential_vocal_opportunities": sum(row.get("classification") == "potential_vocal_opportunity" for row in incoming),
        "vocal_references": sum(row.get("classification") == "vocal_reference" for row in incoming),
        "pdf_pages": sum(row.get("extraction_status") == "pdf_text" for row in incoming),
        "fetch_errors": len(errors),
        "pdf_links_discovered": len(discovered_pdf_items),
        "related_announcement_links_discovered": len(discovered_related_items),
        "errors": errors[:30],
    }
    data.update({
        "schema_version": 1,
        "extractor_version": EXTRACTOR_VERSION,
        "updated_at": now_iso(),
        "candidate_pages_available": len(candidates),
        "next_page_index": (start + rotating_batch_advance(selected)) % max(1, len(candidates)),
        "pages": merged,
    })
    data["runs"] = ([run] + data.get("runs", []))[:90]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE, help=f"maximum official pages to process per run (default: {BATCH_SIZE})")
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    original = OUTPUT.read_bytes() if args.dry_run and OUTPUT.exists() else None
    run = run_extraction(batch_size=args.batch_size)
    if args.dry_run:
        if original is None:
            OUTPUT.unlink(missing_ok=True)
        else:
            OUTPUT.write_bytes(original)
    print(json.dumps(run, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
