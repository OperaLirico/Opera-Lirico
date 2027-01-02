#!/usr/bin/env python3
"""Fetch and classify official sitemap candidates without auto-publishing them."""
from __future__ import annotations

from scripts.page_evidence import challenge_page, clean_text, login_form
from scripts.robots_evidence import InvalidPolicy, policy_text, require_complete

import argparse
from social_sources import priority_domains
from rea_weekly_check import (confirm_document, document_referrers, verify_recovery, reconcile_failures,
                              verify_readable_batch, repeated_excerpts, repair_candidates, active_routes, verify_routes)
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import json
import re
from disciplines import identify, specialist, COURSE_TERMS, CALL_TERMS
import time
import discovery_queue as queue
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path
from zoneinfo import ZoneInfo

from notice_dates import DATE_MENTION_RE, APPLICATION_RE, NON_APPLICATION_RE, REFERENCE_DUE_RE, OPENING_RE, REGISTRATION_WINDOW_RE
from discover_italian_vocal_web import extract_event_dates, event_date_status

ROOT = Path(__file__).resolve().parent
ENDPOINTS = ROOT / "data" / "italy_official_source_endpoints.json"
OPPORTUNITY_SEED_FILE = ROOT / "data" / "italy_official_opportunity_seeds.json"
OUTPUT = ROOT / "data" / "italy_official_page_reviews.json"
USER_AGENT = "OperaLab-OfficialPageReview/1.0"
BATCH_SIZE = 72
EXTRACTOR_VERSION = 6
TIMEOUT = 10
DELAY = 0.3
MAX_BYTES = 5_000_000
MAX_PDF_BYTES = 12_000_000
MAX_PDF_PAGES = 10
MAX_TEXT = 20_000
VOICE_RE = re.compile(
    r"canto lirico|canto|cantant|soprano|mezzosoprano|contralto|tenore|tenor|baritono|basso|"
    r"vocal|voice|opera singer|opera studio|cantante liric",
    re.I,
)
CHOIR_CALL_RE = re.compile(
    r"\b(?:audizion[ei]|selezion[ei]|ammission[ei])\s+(?:(?:al|del|per il|di|per)\s+)?"
    r"(?:corist[aei]|coro|voci bianche)\b|\bcorist[aei]\s*[-–:]?\s*(?:audizion[ei]|selezion[ei])\b", re.I,
)
OPPORTUNITY_RE = re.compile(
    COURSE_TERMS + "|" + CALL_TERMS + r"|bando|assunzione|audizion|audition|casting|selezion|concorso|competition|open call|"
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
DEADLINE_CONTEXT_RE = re.compile(
    r"scadenza|entro(?: e non oltre)?|termine ultimo|domande.{0,80}(?:entro|scadenz)|"
    r"iscrizioni.{0,80}(?:entro|scadenz)|presentare.{0,60}domand|invio.{0,60}domand|"
    r"deadline|applications? close|apply by",
    re.I,
)
EVENT_CONTEXT_RE = re.compile(
    COURSE_TERMS + r"|kursbeginn|kursende|kurszeitraum|course dates|période du stage|auditions?|audizion|si terr|si svolger|avr[aà] luogo|dal.{0,30}al|master.?class|"
    r"corso|stage|lezion|svolgimento|date dell",
    re.I,
)

REPERTOIRE_CHANGE_RE = re.compile(
    r"\b(?:(?:variazion[ei]|modifich[ea]|cambiament[oi]|sostituzion[ei])\s+"
    r"(?:al|del|nel|di|delle|alle|dei|ai|nei)\s+(?:programma|repertorio|bran[oi]|ari[ae])|"
    r"(?:changes?|amendments?|revisions?|substitutions?)\s+(?:to|of|in)\s+"
    r"(?:(?:the|your|submitted|musical)\s+)*(?:program(?:me)?|repertoire|pieces|arias)|"
    r"(?:repertoire|program(?:me)?)\s+(?:changes?|amendments?|revisions?))\b",
    re.I,
)
REPERTOIRE_CLAUSE_BREAK_RE = re.compile(
    r",\s+|\b(?:ma|mentre|but|whereas)\b|\b(?:e|and)\s+(?="
    r"(?:(?:le|la|the|all|your)\s+)?"
    r"(?:domand[ae]|candidatur[ae]|iscrizion[ei]|applications?|registrations?|scadenza|apply|submit)\b)",
    re.I,
)


def now_iso() -> str:
    return datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds")


# On these sites <article> may be a teaser for an unrelated announcement.
ARTICLE_BLOCKS = dict.fromkeys(("fondazioneguidodarezzo.com", "agisweb.it", "accademiabizantina.it"),
                               "elementor-widget-theme-post-content")
ARTICLE_BLOCKS["turchini.it"] = "text-wrapper"


class PageParser(HTMLParser):
    VOID_TAGS = set("area base br col embed hr img input link meta param source track wbr".split())
    SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside"}
    SKIP_CLASSES = {"sidebar", "widget-area", "related-posts", "related-content", "site-navigation", "main-navigation", "breadcrumb", "cookie-banner", "cookie-notice", "cookie-consent"}
    SKIP_IDS = {"secondary", "sidebar", "site-header", "site-footer", "navigation", "menu"}
    CONTENT_CLASSES = {
        "entry-content", "entry-content-wrapper", "post-content", "article-content", "main-content",
        "page-content", "site-main", "content-area", "primary-content", "primary",
    }

    def __init__(self, article_class=None) -> None:
        super().__init__(convert_charrefs=True)
        self.course_metadata = False
        self.article_class = article_class
        self.article_count = 0
        self.featured_images = []
        self.og_urls = []
        self.og_types = []
        self.title_parts: list[str] = []
        self.content_heading_parts: list[str] = []
        self.fallback_heading_parts: list[str] = []
        self.content_text_parts: list[str] = []
        self.fallback_text_parts: list[str] = []
        self.meta_description = ""
        self.base = None
        self.canonicals = []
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
        # RAM publishes its official course deadline in this one metadata panel.
        if (tag == "aside" and self.course_metadata and "page-sidebar" in identifiers
                and "o-sidebar-grid__sidebar" in classes):
            is_skip = False
        is_content = tag in {"main", "article"} or bool((classes | identifiers) & self.CONTENT_CLASSES)
        if self.article_class:
            is_content = self.article_class in classes and not self.skip_depth and not is_skip
            self.article_count += int(is_content)
        if tag in self.VOID_TAGS:
            if (tag == "img" and self.article_class == "post-formats-wrapper" and self.content_depth
                    and "wp-post-image" in classes and not is_skip and not self.skip_depth
                    and {"main", "article"} <= {name for name, _, _ in self.tag_stack}):
                self.featured_images.append(values)
            if tag == "meta" and values.get("property") == "og:url":
                self.og_urls.append(values.get("content"))
            if tag == "meta" and values.get("property") == "og:type":
                self.og_types.append(values.get("content"))
            if tag == "base" and self.base is None and "href" in values:
                self.base = values["href"]
            if tag == "link" and "canonical" in values.get("rel", "").lower().split():
                self.canonicals.append(values.get("href", ""))
            if tag == "meta" and (values.get("name") or values.get("property", "")).casefold() in {"description", "og:description"}:
                self.meta_description = values.get("content", "")[:1000]
            return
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

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        # A stray </p> in a CMS block must not unwind <main> or a skipped footer.
        if tag in self.VOID_TAGS or not any(name == tag for name, _, _ in reversed(self.tag_stack)):
            return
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
        if self.in_heading and not self.skip_depth:
            if self.content_depth:
                self.content_heading_parts.append(data)
            else:
                self.fallback_heading_parts.append(data)
        if not self.skip_depth:
            self.fallback_text_parts.append(data)
            if self.content_depth:
                self.content_text_parts.append(data)


def email_link(url):
    path = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
    return bool(re.fullmatch(r"[^/@\s]+@[^/@\s]+\.[^/@\s]+", path.rsplit("/", 1)[-1]))


def trento_notice(url):
    return urllib.parse.urlsplit(url).hostname in {"conservatorio.tn.it", "www.conservatorio.tn.it"}


def extract_html_page(html: str, base_url: str = "", *, text_limit: int = MAX_TEXT) -> dict:
    parser = PageParser()
    address = urllib.parse.urlsplit(base_url)
    parser.course_metadata = (address.hostname in {"www.ram.ac.uk", "ram.ac.uk"}
                              and address.path.startswith("/courses/"))
    if trento_notice(base_url):
        # The institute places student profiles and campus navigation inside <main>.
        # A prize mentioned there must not turn a lesson timetable into a call.
        parser.SKIP_CLASSES = parser.SKIP_CLASSES | {"block-students", "block-sedi"}
    parser.feed(html)
    block = ARTICLE_BLOCKS.get((urllib.parse.urlsplit(base_url).hostname or "").removeprefix("www."))
    scoped = bool(block and parser.og_urls == [base_url] and parser.og_types == ["article"])
    if scoped:
        parser = PageParser(block)
        parser.feed(html)
        if parser.article_count != 1:
            parser.content_text_parts = []
            parser.links = []
        # With a declared article, never fall back to the sidebar or neighbouring posts.
        parser.fallback_text_parts = []
        parser.links = [link for link in parser.links if link["in_content"]]
    link_base = queue.document_base(base_url, parser.base)
    content_text = parser.content_text_parts or parser.fallback_text_parts
    content_headings = parser.content_heading_parts or parser.fallback_heading_parts
    base_host = (urllib.parse.urlsplit(base_url).hostname or "").casefold().removeprefix("www.")
    pdf_links: list[str] = []
    article_pdfs = []
    related_announcement_links: list[dict] = []
    for anchor in parser.links:
        if email_link(anchor["href"]):
            continue
        href = urllib.parse.urljoin(link_base, anchor["href"])
        parts = urllib.parse.urlsplit(href)
        anchor_label = " ".join((anchor.get("text", ""), anchor.get("title", "")))
        is_pdf = bool(re.search(r"\.pdf(?:$|[?#])", parts.path + ("?" + parts.query if parts.query else ""), re.I))
        labelled_pdf = bool(re.search(r"\bpdf\b", anchor_label, re.I))
        same_site = bool(parts.hostname) and (
            parts.hostname.casefold().removeprefix("www.") == base_host
            or (base_host and parts.hostname.casefold().removeprefix("www.").endswith("." + base_host))
        )
        if href.startswith(("http://", "https://")) and same_site and (is_pdf or labelled_pdf):
            if (anchor.get("in_content") and is_pdf and parts.scheme == "https"
                    and parts.netloc == urllib.parse.urlsplit(base_url).netloc and not parts.query):
                article_pdfs.append(href)
            if href not in pdf_links:
                pdf_links.append(href)
        signal_text = anchor_label + " " + parts.path
        if (
            href.startswith(("http://", "https://"))
            and same_site
            and anchor.get("in_content")
            and not is_pdf
            and (VOICE_RE.search(signal_text) or specialist(signal_text))
            and OPPORTUNITY_RE.search(signal_text)
            and href.rstrip("/") != base_url.rstrip("/")
        ):
            if href not in {row["url"] for row in related_announcement_links}:
                related_announcement_links.append({"url": href, "anchor_text": clean_text(anchor_label)[:240]})
    return {
        "article_scoped": scoped and parser.article_count == 1,
        "canonicals": [urllib.parse.urljoin(link_base, href) if href else "" for href in parser.canonicals],
        "title": clean_text(" ".join(parser.title_parts))[:500],
        "heading": clean_text(" ".join(content_headings))[:500],
        "meta_description": clean_text(parser.meta_description)[:1000],
        "text": clean_text(" ".join(content_text))[:text_limit],
        "pdf_links": pdf_links[:20],
        "article_pdfs": list(dict.fromkeys(article_pdfs))[:3],
        "related_announcement_links": related_announcement_links[:20],
    }


def poster_preview(body, url):
    """Fermo sometimes has an empty article and a single poster. Record a lead only."""
    if not url.startswith("https://conservatorio.net/"):
        return None
    parser = PageParser("post-formats-wrapper")
    parser.feed(body.decode("utf-8", errors="replace"))
    if parser.canonicals != [url] or parser.article_count != 1 or len(parser.featured_images) != 1:
        return None
    image = parser.featured_images[0]
    source = image.get("src", "")
    if not re.fullmatch(r"https://conservatorio\.net/wp-content/uploads/\d{4}/\d{2}/[\w°-]+\.(?:jpg|jpeg|png)", source):
        return None
    if not all(re.fullmatch(r"[1-9]\d{0,4}", image.get(k, "")) for k in ("width", "height")):
        return None
    width, height = int(image["width"]), int(image["height"])
    stem, suffix = source.rsplit(".", 1)
    choices = set()
    for part in image.get("srcset", "").split(","):
        link, _, label = part.strip().partition(" ")
        variant = re.fullmatch(re.escape(stem) + r"-(\d{1,4})x(\d{1,4})\." + suffix, link)
        if not variant:
            continue
        w, h = map(int, variant.groups())
        if (320 <= w <= min(width, 1024) and 20 <= h <= min(height, 1600)
                and label == f"{w}w" and abs(w * height / (h * width) - 1) < .01):
            choices.add((w, h, link))
    if choices:
        w, h, link = max(choices)
        return dict(url=link, width=w, height=h, page_sha256=sha256(body).hexdigest())
    return None


def repertoire_change_clause(local: str) -> bool:
    # Look only at the clause introducing this date, not at a neighboring
    # instruction. A repertoire update enclosed with an application is not
    # a separate deadline.
    clause = REPERTOIRE_CLAUSE_BREAK_RE.split(local)[-1]
    change = REPERTOIRE_CHANGE_RE.search(clause)
    return bool(change and not re.search(
        r"\b(?:domand[ae]|candidatur[ae]|application)\b.{0,65}"
        r"\b(?:includ\w*|contain\w*|contener\w*|alleg\w*|with)\b",
        clause[:change.start()], re.I,
    ))


def classify_date_mentions(text: str) -> list[dict]:
    mentions: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for match in DATE_MENTION_RE.finditer(text or ""):
        dates = extract_event_dates(match.group(0))
        # Bound each cue to its own date. Results, fees and opening dates also use "entro".
        before = text[max(0, match.start() - 230):match.start()]
        closing_window = REGISTRATION_WINDOW_RE.search(before)
        before = DATE_MENTION_RE.split(before)[-1]
        local = re.split(r"[!?;\n]|(?<!\d)\.(?:\s|$)", before)[-1]
        after = re.split(r"[.!?;,\n]", text[match.end():match.end()+42])[0]
        if re.match(r"T\d{2}:\d{2}", text[match.end():]):
            role = "unknown"
        elif re.search(r"esit[oi]\b|comunicat[ioa]|comunicher|convocazion|ammessi alla|risultat[oi]|notifi|results?|graduatoria|saldo|payment|pagamento|nati? (?:dopo|prima)|entro.{0,30}anni", local[-180:], re.I) and not re.search(r"scadenza.{0,40}(?:domand|iscrizion)", local, re.I):
            role = "unknown"
        elif re.search(r"\b(?:(?:discount|early[ -]bird)(?: registration)? deadline|"
                       r"deadline for (?:the )?(?:discount|early[ -]bird)|"
                       r"scadenza (?:dello |della |per lo )?(?:sconto|tariffa ridotta))\b"
                       r"[\s:·–-]*(?:on|il)?\s*$", local, re.I):
            role = "unknown"
        elif (REFERENCE_DUE_RE.search(local[-100:])
              or REFERENCE_DUE_RE.match(after.lstrip(" :–—-"))):
            role = "unknown"
        elif NON_APPLICATION_RE.search(local[-110:]) or OPENING_RE.search(local[-90:]):
            role = "unknown"
        elif repertoire_change_clause(local):
            role = "unknown"
        elif re.search(r"\b(?:dal|from|apertura|opens?|a partire dal)\s*(?:il\s*)?$", local, re.I):
            role = "unknown"
        elif (re.search(r"\b(?:scadenza|chiusura (?:delle )?iscrizioni|termine (?:ultimo|di iscrizione)|deadline|applications? close|apply by|iscrizioni (?:aperte )?fino al|iscrizioni (?:si )?chiuderanno il)\b", local[-115:], re.I)
              or re.search(r"(?:domand|iscrizion|candidatur|inoltrat|trasmess|presentat|pervenire|modulo|application|register|submit).{0,110}\b(?:entro|by|non oltre|no later than)\b", local, re.I)
              or re.match(r"\s*[-–:]?\s*(?:scadenza (?:domande|iscrizioni)|application deadline)\b", after, re.I)):
            role = "application_deadline"
        elif re.match(r"\s*[–—:-]\s*deadline for submitting applications\b", after, re.I):
            role = "application_deadline"
        elif closing_window or APPLICATION_RE.search(local[-115:]) or (
                re.match(r"\s*[-–:]?\s*(?:Bewerbungsschluss|Anmeldeschluss|date limite d.inscription)\b", after, re.I)
                and not DATE_MENTION_RE.search(text[match.end():match.end()+65])):
            role = "application_deadline"
        elif EVENT_CONTEXT_RE.search(local[-65:]):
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


MIXED_VOICE_CALL = re.compile(
    r"\bgruppi\s*,\s*solisti\s+e\s+voci\b\s*[:–-]?\s*(?:bando|concorso)\b", re.I)
RESULT_NOTICE = re.compile(
    r"\bcandidat[ei]\s+ammess[ei]\s+alla\s+seconda\s+prova\s+in\s+presenza\b|"
    r"\bcomunicato stampa\s+con la scadenza del termine per le iscrizioni,\s+si è conclus[ao]\b", re.I)
REOPENED = re.compile(r"\b(?:riapert\w*|prorogat\w*|nuov[oe] band[oi]|iscrizioni aperte)\b", re.I)


def classify_page(title: str, description: str, text: str, url: str) -> dict:
    primary_text = text if len(clean_text(text)) >= 80 else clean_text(description + " " + text)
    combined = " ".join((title, primary_text[:MAX_TEXT]))
    choir_call = bool(CHOIR_CALL_RE.search(title))
    mixed_call = bool(MIXED_VOICE_CALL.search(combined[:700]))
    has_voice = choir_call or mixed_call or bool(VOICE_RE.search(combined) or "vocal" in identify(title))
    has_singer_specific = choir_call or mixed_call or bool(SINGER_SPECIFIC_RE.search(combined))
    has_opportunity = bool(OPPORTUNITY_RE.search(combined))
    is_faculty_admin = bool(FACULTY_ADMIN_RE.search(combined))
    orchestra_only = bool(ORCHESTRA_RE.search(combined)) and not has_singer_specific
    instrumental_only = (bool(INSTRUMENTAL_ONLY_RE.search(combined)) and not has_voice) or orchestra_only
    if has_voice and not is_faculty_admin and RESULT_NOTICE.search(combined[:700]) and not REOPENED.search(combined):
        classification = "vocal_reference"
    elif (has_voice and not is_faculty_admin
          and re.search(r"\bsi conclude con il concerto finale del concorso\b", primary_text[:200], re.I)
          and not re.search(r"bando|candidatur|possono iscriversi|scadenza|iscrizioni aperte|deadline|prorog|riapert", combined, re.I)):
        classification = "vocal_reference"
    elif choir_call and re.search(r"\b(?:sono convocat[ei]|hanno presentato domanda|elenco (?:degli )?idonei)\b", primary_text, re.I):
        classification = "vocal_reference"
    elif re.search(r"\b(?:graduatorie?|graduatoria|verbale|elenco (?:degli )?ammessi)\b", title, re.I):
        classification = "vocal_reference" if has_voice else "not_vocal"
    elif (re.match(r"^presentazione (?:del|di un) (?:libro|volume)\b", clean_text(title), re.I)
          and not re.search(r"\b(?:audizion\w*|bando|candidatur\w*|master ?class|selezion\w*)\b", title, re.I)):
        # A biography can mention a singer and unrelated registration links.
        classification = "vocal_reference" if has_voice else "not_vocal"
    elif (re.match(r"^(?:il )?premio\b", clean_text(title), re.I)
          and re.search(r"\bè stat[ao] insignit[ao] del(?: prestigioso)? premio\b", combined, re.I)
          and not re.search(r"\b(?:bando|candidatur\w*|iscrizion\w*|scadenza|domand\w*|audizion\w*)\b", combined, re.I)):
        classification = "vocal_reference" if has_voice else "not_vocal"
    elif is_faculty_admin:
        classification = "excluded_faculty_admin"
    elif specialist(title) and has_opportunity:
        classification = "potential_music_opportunity"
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
        "disciplines": identify(title),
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
            raw = response.read(500_001)
            if response.status != 200:
                return None, f"http_{response.status}"
            if len(raw) > 500_000:
                return None, "oversize_robots"
            require_complete(raw, getattr(response, "headers", {}))
            text = policy_text(raw.decode("utf-8", errors="replace"))
        parser = urllib.robotparser.RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(text.splitlines())
        return parser, "loaded"
    except InvalidPolicy as exc:
        return None, str(exc)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            parser = urllib.robotparser.RobotFileParser()
            parser.set_url(robots_url)
            parser.parse([])
            return parser, "missing_assume_allowed"
        return None, f"http_{exc.code}"
    except Exception as exc:
        return None, f"error_{type(exc).__name__}"


def request_url(url: str) -> str:
    """Encode path and query for urllib without double-encoding existing escapes."""
    u = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((
        u.scheme, u.netloc, urllib.parse.quote(u.path, safe="/%:@!$&'()*+,;=-._~"),
        urllib.parse.quote(u.query, safe="=&%/?+:;,!@$'()*"), "",
    ))


class RecoveryRedirect(urllib.request.HTTPRedirectHandler):
    """Only revisit an exact, previously recorded, same-origin destination."""
    def __init__(self, expected, robots):
        self.expected = expected
        self.robots = robots

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        source, target = map(urllib.parse.urlsplit, (req.full_url, newurl))
        if (newurl != self.expected or target.scheme != "https" or source.netloc != target.netloc
                or not self.robots.can_fetch(USER_AGENT, newurl)):
            return None
        self.expected = None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_page(url: str, *, recovery=None) -> tuple[bytes, int, str, str, str]:
    request = urllib.request.Request(request_url(url), headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,*/*"})
    try:
        read = urllib.request.build_opener(recovery).open if recovery else urllib.request.urlopen
        with read(request, timeout=18 if recovery else TIMEOUT) as response:
            # Bound all downloads and only extend the limit for actual PDF data.
            prefix = response.read(5)
            limit = MAX_PDF_BYTES if prefix == b"%PDF-" else MAX_BYTES
            length = response.headers.get("Content-Length", "")
            declared = int(length) if isinstance(length, str) and length.isdecimal() else None
            if declared is not None and declared > limit:
                return b"", response.status, response.headers.get("Content-Type", ""), response.geturl(), "too_large"
            body = prefix + response.read(limit + 1 - len(prefix))
            if declared is not None and len(body) != declared and len(body) <= limit:
                return b"", response.status, "", response.geturl(), "incomplete_body"
            if len(body) > limit:
                return b"", response.status, response.headers.get("Content-Type", ""), response.geturl(), "too_large"
            return body, response.status, response.headers.get("Content-Type", ""), response.geturl(), response.headers.get("Last-Modified", "")
    except urllib.error.HTTPError as exc:
        headers = exc.headers or {}
        return b"", exc.code, headers.get("Content-Type", ""), url, headers.get("Retry-After", "")
    except Exception as exc:
        return b"", 0, "", url, f"{type(exc).__name__}: {exc}"[:300]


OCR_END = float("inf")


def scan_pdf(data: bytes) -> tuple[str, str]:
    """Bound CPU and raster size. OCR is discovery evidence only."""
    import shutil
    import subprocess
    import tempfile
    if time.monotonic() > OCR_END:
        return "", "pdf_no_text_requires_ocr"
    if not all(shutil.which(x) for x in ("pdftoppm", "tesseract")):
        return "", "pdf_no_text_requires_ocr"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["pdftoppm", "-l", "5", "-gray", "-scale-to", "1950", "-", "page"],
                           input=data, cwd=tmp, timeout=12, check=True, capture_output=True)
            lines = []
            for page in sorted(Path(tmp).glob("page-*.pgm")):
                if time.monotonic() > OCR_END:
                    if not lines:
                        return "", "pdf_no_text_requires_ocr"
                    break
                result = subprocess.run(["tesseract", str(page), "stdout", "-l", "ita+eng"],
                                        timeout=10, check=True, capture_output=True)
                line = clean_text(result.stdout.decode("utf-8", "replace"))
                if len(line) < 60:
                    retry = subprocess.run(["tesseract", str(page), "stdout", "-l", "ita+eng", "--psm", "6"],
                                           timeout=10, check=True, capture_output=True)
                    line = max(line, clean_text(retry.stdout.decode("utf-8", "replace")), key=len)
                lines.append(line)
            text = clean_text(" ".join(lines))
            return text[:MAX_TEXT], "pdf_ocr_pending" if text else "pdf_ocr_empty"
    except (OSError, subprocess.SubprocessError) as error:
        return "", "pdf_ocr_error:" + type(error).__name__


def extract_pdf(data: bytes, *, allow_ocr=True) -> tuple[str, str]:
    try:
        from pypdf import PdfReader
    except ImportError:
        return "", "pdf_parser_unavailable"
    try:
        reader = PdfReader(BytesIO(data), strict=False)
        text = "\n".join((page.extract_text() or "") for page in reader.pages[:MAX_PDF_PAGES])
        cleaned = clean_text(text)
        if len(re.sub(r"[^a-zA-Z]", "", cleaned)) < 60:
            # Scans frequently have only a running footer in the embedded text layer.
            return scan_pdf(data) if allow_ocr else ("", "pdf_scan_pending")
        return cleaned[:MAX_TEXT], "pdf_text"
    except Exception as exc:
        if allow_ocr and data.startswith(b"%PDF-"):
            return scan_pdf(data)
        return "", f"pdf_parse_error:{type(exc).__name__}"


def page_text(body: bytes, content_type: str, url: str, *, html_limit: int = MAX_TEXT, allow_ocr=True) -> tuple[dict, str]:
    is_pdf = "pdf" in content_type.casefold() or url.casefold().endswith(".pdf") or body.startswith(b"%PDF-")
    if is_pdf:
        text, status = extract_pdf(body, allow_ocr=allow_ocr)
        return {
            "title": "",
            "heading": "",
            "meta_description": "",
            "text": text,
        }, status
    charset_match = re.search(r"charset=([\w-]+)", content_type, re.I)
    encoding = charset_match.group(1) if charset_match else "utf-8"
    html = body.decode(encoding, errors="replace")
    return extract_html_page(html, url, text_limit=html_limit), "html"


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

    year = datetime.now(ZoneInfo("Europe/Rome")).year

    def current_call(row):
        signal = row["url"] + " " + row.get("anchor_text", "")
        years = [int(y) for y in re.findall(r"(?<!\d)20\d{2}(?!\d)", signal)]
        return (not years or max(years) >= year, bool(VOICE_RE.search(signal) or specialist(signal)),
                bool(re.search(r"audizion|bando|canto|soprani|tenori|ammission|master.?class", signal, re.I)))

    # Protect a small part of each batch from high-volume sitemap and PDF sites.
    # Rotate first reads across publishers before revisiting previously seen URLs.
    reserved = min(12, batch_size // 6)
    if reserved:
        fresh = [x for x in items if x.get("_first_read") and x.get("source_domain")]
        fresh.sort(key=lambda x: (current_call(x), recency(x)), reverse=True)
        fresh.sort(key=lambda x: (not x.get("_uncovered"), not x.get("_new_domain"),
                                   x.get("evidence_type") != "manual_official_opportunity_seed",
                                   not HIGH_VALUE_PAGE_RE.search(x["url"])))
        seen_domains = set()
        for row in fresh:
            if row["source_domain"] in seen_domains or row["url"] in selected_urls:
                continue
            seen_domains.add(row["source_domain"])
            selected_urls.add(row["url"])
            selected.append({**row, "_selected_as_priority": True})
            if len(selected) == reserved:
                break

    pdfs = [
        row for row in items
        if row.get("url") not in reviewed_urls
        and row.get("url") not in selected_urls
        and (row.get("evidence_type") == "official_page_pdf_link" or PDF_CANDIDATE_RE.search(row.get("url", "")))
    ]
    def relevance(row):
        signal = row["url"] + " " + row.get("anchor_text", "")
        return (not bool(re.search(r"graduatori|verbale|esit[oi]-|ammessi-|vincitori|risultati", signal, re.I)),
                current_call(row), row.get("_first_read", False), recency(row))

    def distribute(rows):
        # Limit monopolies without starving a sole publisher.
        counts = {}
        ranked = []
        for i, row in enumerate(rows):
            domain = row.get("source_domain")
            counts[domain] = counts.get(domain, 0) + 1
            ranked.append(((counts[domain]-1)//3, i, row))
        return [row for _, _, row in sorted(ranked)]

    pdfs.sort(key=relevance, reverse=True)
    pdfs = distribute(pdfs)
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
    high_value.sort(key=lambda row: (row.get("_related_lead",False),relevance(row)), reverse=True)
    high_value = distribute(high_value)
    for row in high_value[:min(batch_size - len(selected), max(1, batch_size // 4))]:
        selected.append({**row, "_selected_as_priority": True})
        selected_urls.add(row.get("url", ""))

    start = start_index % len(items)
    for offset in range(len(items)):
        if len(selected) >= batch_size:
            break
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
        if "retry_after" not in row:
            item.pop("retry_after", None)
        if row.get("fetch_status") in {"fetch_error", "ok", "text_pending"}:
            item.pop("robots_status", None)
            if "pending_poster" not in row:
                item.pop("pending_poster", None)
            if "pending_attachments" not in row:
                item.pop("pending_attachments", None)
        if row.get("fetch_status") == "ok":
            if not row.get("pdf_text_check") and row.get("content_sha256") != prior.get("content_sha256"):
                item.pop("pdf_text_check", None)
            if not row.get("article_scoped"):
                item.pop("article_scoped", None)
            item.pop("challenge_pending", None)
            item.pop("challenge_kind", None)
            item.pop("consecutive_failures", None)
            item.pop("fetch_error", None)
        elif prior.get("content_sha256") and row.get("fetch_status") != "text_pending":
            # Preserve the last successful extraction timestamp on failed checks.
            item["extracted_at"] = prior.get("extracted_at", row["extracted_at"])
            item["extractor_version"] = prior.get("extractor_version", 0)
        if row.get("fetch_status") in {"fetch_error", "robots_unavailable"}:
            item["consecutive_failures"] = prior.get("consecutive_failures",0)+1
        item["first_seen_at"] = prior.get("first_seen_at", row["extracted_at"])
        if row.get("content_sha256") and prior.get("content_sha256") and prior.get("content_sha256") != row.get("content_sha256"):
            if prior.get("review_status") in {"verified", "approved", "published", "needs_re_review", "rejected"}:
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


def age_hours(row, now):
    try:
        return (now - datetime.fromisoformat(row["last_seen_at"])).total_seconds() / 3600
    except (ValueError, KeyError, TypeError):
        return float("inf")


def next_retry(value, now):
    try:
        until = now + timedelta(seconds=int(value)) if value.isdecimal() else parsedate_to_datetime(value)
        if until > now:
            return until.isoformat(timespec="seconds")
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def cooling(row, now):
    if row.get("retry_after") and now < datetime.fromisoformat(row["retry_after"]):
        return True
    status = row.get("fetch_status")
    if status == "access_challenge" and (row.get("challenge_kind") == "login" or
                                         login_form(row.get("title",""), row.get("content_excerpt",""),
                                                    row.get("final_url") or row.get("url",""))):
        return age_hours(row, now) < 60 * 24
    if status == "text_pending":
        return age_hours(row, now) < 48
    if status in {"blocked_by_robots", "access_challenge"}:
        return age_hours(row, now) < 168
    if status in {"robots_unavailable", "fetch_error"}:
        permanent = row.get("fetch_error") in {"HTTP 401", "HTTP 403", "HTTP 404", "HTTP 410", "HTTP 429", "too_large"}
        consecutive = max(row.get("consecutive_failures",1)-1,0)
        hours = min(24*14, (72 if permanent else 8) * (2 ** min(4,consecutive)))
        return age_hours(row, now) < hours
    return False


def coverage_batch(candidates, sources, previous, limit, now):
    """One request per publisher. Use official navigation when feeds are missing."""
    grouped = {d: [] for d in sources}
    for x in candidates:
        grouped.setdefault(x.get("source_domain"), []).append(x)
    successes = {x.get("source_domain") for x in previous.values() if x.get("fetch_status") == "ok"}
    picks = []
    for domain, source in sources.items():
        rows = grouped[domain]
        home = source.get("official_website", "")
        rows = [{**x, "monitor_only": True} if x["url"] == home else x for x in rows]
        if home and not any(x["url"] == home for x in rows):
            rows.append(dict(url=home, source_domain=domain, regions=source.get("regions", []),
                             source_names=source.get("source_names", []), monitor_only=True,
                             evidence_type="official_home"))
        def priority(x):
            old = previous.get(x["url"], {})
            age = age_hours(old, now)
            if cooling(old, now) or (old.get("fetch_status") == "ok" and age < (24 if x.get("monitor_only") else 48)):
                return None
            signal = x["url"] + " " + x.get("anchor_text", "")
            stale = bool(re.search(r"graduatori|verbale|esit[oi]-|ammessi-|vincitori|risultati", signal, re.I))
            # A homepage should not displace its own newly discovered notices every day.
            overdue = bool(x.get("monitor_only") and (not old or age >= 72))
            direct = x.get("evidence_type") == "manual_official_opportunity_seed" and not old
            return (domain in successes, stale, not direct, not overdue, bool(old),
                    not bool(HIGH_VALUE_PAGE_RE.search(signal)), not bool(VOICE_RE.search(signal) or specialist(signal)),
                    -age, x["url"])
        options = [(priority(x), x) for x in rows]
        options = [(score, x) for score, x in options if score is not None]
        if options:
            picks.append(min(options, key=lambda pair: pair[0]))
    return [x for _, x in sorted(picks, key=lambda pair: pair[0])[:limit]]


def directory_notice_pdf(url):
    # Some conservatories use the same "Avis de recrutement" label for every
    # position. Match the discipline in the document name, not just its folder.
    filename = urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1])
    if re.search(r"planification[-_ ](?:des[-_ ])?concours[-_ ]examens", filename, re.I):
        return False
    if OPPORTUNITY_RE.search(url) or VOICE_RE.search(url) or specialist(url):
        return True
    return bool(re.search(r"(?:^|[-_])(?:[ée]tudes?[-_]r[oô]les?|technique[-_]vocale|"
                          r"pianiste|piano(?:\d+h)?|korrepetition|klavier)(?:[-_.]|$)", filename, re.I))


def navigation_links(html, base):
    parser = PageParser()
    parser.feed(html)
    link_base = queue.document_base(base, parser.base)
    links = {}
    for a in parser.links:
        url = urllib.parse.urldefrag(urllib.parse.urljoin(link_base, a["href"]))[0]
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in {"https", "http"} or parts.netloc != urllib.parse.urlsplit(base).netloc:
            continue
        label = clean_text(a["text"] + " " + a["title"])
        if url.rstrip("/") == base.rstrip("/") or PDF_CANDIDATE_RE.search(url):
            continue
        # Campus portals often give individual jobs opaque numeric paths.
        faculty = (re.search(r"/(?:bewerbungsportal/(?:professur|mittelbau)|job)/\d+/?$", parts.path, re.I)
                   and bool(identify(label)))
        if faculty or re.search(r"audizion|audition|casting|ammission|bandi|bando|concor[sz]|master.?class|opera.?studio|iscrizion|open.call|selezion|lavora.con.noi|candidatur|young.artist|canto.lirico|avvisi.studenti", label+" "+parts.path, re.I):
            links[url] = {"url": url, "anchor_text": label[:240]}
    return sorted(links.values(), key=lambda x: (
        not (queue.VOCAL.search(x["url"]+" "+x["anchor_text"]) or specialist(x["anchor_text"])),
        bool(queue.ARCHIVE.search(x["url"]+" "+x["anchor_text"]))))[:15]


def recovery_batch(previous, candidates, sources, now, limit):
    """Retry overdue transient HTML failures even after sitemap rotation.

    Only reuse registered HTTPS origins. An alias also needs an existing
    endpoint and a prior successful read of that exact page. No URL guessing.
    """
    if not limit:
        return []
    by_domain = {}
    for url, old in previous.items():
        domain = old.get("source_domain")
        if (domain not in sources or not old.get("last_seen_at")
                or old.get("fetch_status") not in {"fetch_error", "robots_unavailable"}
                or old.get("publication_status") != "not_publishable"
                or old.get("review_status") != "pending_source_verification"
                or old.get("consecutive_failures", 1) >= 4 or cooling(old, now)):
            continue
        if age_hours(old, now) == float("inf"):
            continue
        error = old.get("fetch_error") or ""
        if error not in {"unconfirmed_content", "incomplete_body", "HTTP 202", "HTTP 408", "HTTP 500", "HTTP 502", "HTTP 503",
                         "HTTP 504", "empty_body"} and not error.startswith("TimeoutError:"):
            continue
        u = urllib.parse.urlsplit(url)
        candidate = candidates.get(url, {})
        host = (u.hostname or "").removeprefix("www.")
        home = not u.path.strip("/")
        if home and not (error.startswith("TimeoutError:") and old.get("monitor_only")
                         and old.get("title") and old.get("content_sha256")
                         and url == old.get("final_url") == sources[domain].get("official_website")):
            continue
        if (u.scheme != "https" or u.netloc != u.hostname
                or u.query or u.fragment or email_link(url)
                or "." in urllib.parse.unquote(u.path).rstrip("/").split("/")[-1]
                or candidate.get("evidence_type") == "official_page_pdf_link"):
            continue
        if host != domain and not (old.get("content_sha256") and candidate.get("source_domain") == domain):
            continue
        item = {key: old[key] for key in ("url", "source_domain", "source_names", "regions") if key in old}
        item.update(_recheck=True, _expected=old.get("final_url"),
                    monitor_only=old.get("monitor_only", False) or candidate.get("monitor_only", False))
        if home:
            item.update(_home_retry=True, _policy_retry=True)
        by_domain.setdefault(domain, []).append((old["last_seen_at"], item))
    # Round robin so one institution cannot exhaust the recovery allocation.
    lanes = [sorted(rows, key=lambda x: (x[0], x[1]["url"]))[:8] for rows in by_domain.values()]
    lanes.sort(key=lambda rows: rows[0][0])
    return [lane[i][1] for i in range(8) for lane in lanes if i < len(lane)][:limit]


def document_rechecks(previous, sources, now, reserved, budget):
    """Retry explicit notice links that used to return a nominal 200 without readable bytes."""
    import importlib.util
    import shutil
    remaining = min(2, budget - len(reserved))
    if remaining <= 0 or not shutil.which("pdftotext") or not importlib.util.find_spec("pypdf"):
        return []
    used = {item["source_domain"] for item in reserved}
    eligible = []
    for row in previous.values():
        url = row.get("url", "")
        host = row.get("source_domain")
        if (row.get("fetch_status") != "fetch_error" or host not in sources or host in used
                or row.get("fetch_error") not in {"HTTP 200", "empty_body", "incomplete_body", "unconfirmed_document"}
                or row.get("review_status") != "pending_source_verification"
                or row.get("publication_status") != "not_publishable" or row.get("monitor_only")
                or row.get("challenge_pending") or row.get("robots_status") or row.get("stale") or row.get("cached")
                or row.get("consecutive_failures", 1) >= 4 or cooling(row, now)
                or not 0 <= age_hours(row, now) < float("inf") or not url.lower().endswith(".pdf")):
            continue
        name = urllib.parse.unquote(url.rsplit("/", 1)[-1])
        if (re.match(r"^(?:verbale|regolamento|bando|avviso)[\W_]", name, re.I)
                and len(set(re.findall(r"[a-z0-9]{4,}", name.lower()))) >= 3):
            eligible.append((row["last_seen_at"], url))
    if not eligible:
        return []
    refs = document_referrers(previous.values())
    result = []
    for _, url in sorted(eligible):
        row = previous[url]
        host = row["source_domain"]
        if (host in used or not any(previous[parent]["source_domain"] == host for parent in refs.get(url, ()))):
            continue
        item = {key: row[key] for key in ("url", "source_domain", "source_names", "regions") if key in row}
        result.append(dict(item, _recheck=True, _policy_retry=True, _document_retry=True))
        used.add(host)
        if len(result) == remaining:
            break
    return result


def policy_rechecks(previous, active, now, reserved, budget):
    """Offer spare recovery slots to previously readable notices after a policy outage."""
    remaining = min(6, budget - len(reserved))
    if remaining <= 0:
        return []
    used = {}
    for item in reserved:
        host = item["source_domain"]
        used[host] = used.get(host, 0) + 1
    choices = {}
    for item in active:
        url, host = item["url"], item.get("source_domain")
        old = previous.get(url, {})
        if (old.get("fetch_status") != "robots_unavailable" or old.get("fetch_error")
                or old.get("robots_status") not in {"html_instead_of_robots", "invalid_robots_response",
                                                    "error_TimeoutError", "error_RemoteDisconnected"}
                or old.get("source_domain") != host or old.get("final_url") != url
                or old.get("review_status") != "pending_source_verification"
                or old.get("publication_status") != "not_publishable"
                or old.get("extraction_status") != "html" or old.get("challenge_pending")
                or old.get("monitor_only") or item.get("monitor_only") or not old.get("title")
                or not old.get("content_sha256") or not has_article_text(old["title"], old.get("content_excerpt", ""))
                or challenge_page(old["title"], old.get("content_excerpt", ""), url)
                or old.get("consecutive_failures", 1) >= 4 or cooling(old, now)
                or age_hours(old, now) == float("inf")):
            continue
        parts = urllib.parse.urlsplit(url)
        if (not host or parts.scheme != "https" or parts.netloc != parts.hostname
                or parts.hostname.removeprefix("www.") != host or parts.query or parts.fragment
                or not parts.path.strip("/") or email_link(url)
                or "." in urllib.parse.unquote(parts.path).rstrip("/").split("/")[-1]):
            continue
        label = old["title"] + " " + parts.path
        if not (HIGH_VALUE_PAGE_RE.search(label) or VOICE_RE.search(label) or specialist(label)):
            continue
        key = (not bool(VOICE_RE.search(label) or specialist(label)), old["last_seen_at"], url)
        choices.setdefault(host, []).append((key, item))
    lanes = [sorted(rows, key=lambda x:x[0])[:max(0, min(2, 8-used.get(host,0)))]
             for host, rows in choices.items()]
    ranked = sorted((i, key, item) for lane in lanes for i, (key, item) in enumerate(lane))
    return [dict(item, _recheck=True, _policy_retry=True, _expected=item["url"])
            for _, _, item in ranked[:remaining]]


def template_rechecks(previous, candidates, sources, now, reserved, budget):
    """Use spare capacity after failures and access-policy rechecks, never a new sweep."""
    if len(reserved) >= budget:
        return []
    used = {}
    for row in reserved:
        host = row["source_domain"]
        used[host] = used.get(host, 0) + 1
    choices = []
    for url in repeated_excerpts(previous.values()):
        row = previous[url]
        host = row["source_domain"]
        item = candidates.get(url)
        if (host not in ARTICLE_BLOCKS or host not in sources or not item or item.get("source_domain") != host
                or item.get("monitor_only") or row.get("robots_status") or cooling(row, now)
                or not 8 <= age_hours(row, now) < float("inf")):
            continue
        parts = urllib.parse.urlsplit(url)
        if (parts.scheme != "https" or parts.netloc not in {host, "www." + host} or parts.query
                or parts.fragment or not parts.path.strip("/") or email_link(url)
                or "." in urllib.parse.unquote(parts.path).rstrip("/").split("/")[-1]):
            continue
        label = row["title"] + " " + parts.path
        opportunity = bool(re.search(r"selezion|audizion|bando|master.?class", label, re.I))
        vocal = bool(specialist(label) or VOICE_RE.search(label)
                     or re.search(r"corist|cor[oi]\b|polifonic", label, re.I))
        choices.append((not vocal, not opportunity, row["last_seen_at"], url))
    result = []
    for _, _, _, url in sorted(choices):
        host = previous[url]["source_domain"]
        if used.get(host, 0) >= 8:
            continue
        used[host] = used.get(host, 0) + 1
        result.append(dict(candidates[url], _recheck=True, _policy_retry=True,
                           _template_retry=True, _expected=url))
        if len(result) >= budget - len(reserved):
            break
    return result


class IncompleteRecovery(ValueError):
    """Publisher identity or readable notice text is missing."""


def adjacent_posts_only(title, text):
    return (re.search(r"\b(?:articolo precedente|articolo successivo|potrebbe interessarti anche|"
                      r"previous post|next post|related posts)\b", text, re.I) is not None
            and not has_article_text(title, text))


def hold_empty_text(rows):
    """Keep the original response and links available for re-extraction, including OCR."""
    for row in rows:
        if (row.get("fetch_status") == "ok" and row.get("extraction_status")
                and row.get("publication_status") == "not_publishable"
                and row.get("review_status") == "pending_source_verification"
                and not (row.get("content_excerpt") or "").strip()):
            row.update(fetch_status="text_pending", classification="not_reviewed")


def quarantine_challenges(rows):
    """Re-evaluate saved evidence only, without modifying manual decisions."""
    count = 0
    for row in rows:
        if not (row.get("fetch_status") == "ok" and row.get("extraction_status") == "html"
                and row.get("publication_status") == "not_publishable"
                and row.get("review_status") == "pending_source_verification"):
            continue
        title, text = row.get("title",""), row.get("content_excerpt","")
        if challenge_page(title, text, row.get("final_url") or row["url"]):
            row.update(fetch_status="access_challenge", classification="not_reviewed", challenge_pending=True)
        elif adjacent_posts_only(title, text):
            row.update(fetch_status="fetch_error", fetch_error="missing_article", classification="not_reviewed")
        else:
            continue
        count += 1
    return count


def has_article_text(title, text):
    # The related-post carousel can contain long, plausible but unrelated deadlines.
    article = re.split(r"\b(?:articolo precedente|articolo successivo|potrebbe interessarti anche|"
                       r"link utili|previous post|next post|related posts)\b", text, 1, re.I)[0].strip()
    if article.startswith(title):
        article = article[len(title):].strip()
    return len(article) >= 70


def readable_recovery(prior, page, final_url, kind):
    """An HTTP 200 on an empty shell, challenge or different page is not a repair."""
    url = prior["url"]
    if kind != "html" or final_url != url:
        return False
    if page["canonicals"] and page["canonicals"] != [final_url]:
        # A duplicate alone still fails. Turchini emits two identical tags.
        # Require a matching stored identity, one scoped article and its own OG URL as well.
        if not (page["canonicals"] == [url, url] and url == final_url == prior.get("final_url")
                and prior.get("content_sha256") and page.get("article_scoped")
                and page.get("title") == prior.get("title")):
            return False
    title = page["title"] or page["heading"]
    if not title or not has_article_text(title, page["text"]):
        return False
    if re.search(r"one moment|just a moment|access denied|verify you are human|captcha|"
                 r"page not found|pagina non trovata|errore 404|404 not found",
                 title + " " + page["text"][:180], re.I):
        return False
    # Without a publisher-declared canonical require an exact past title.
    return bool(page["canonicals"] or (prior.get("title") == title and prior.get("content_sha256")))


def fetch_domain(rows):
    results = {}
    robots = {}
    for i, x in enumerate(rows):
        url = x["url"]
        if i:
            time.sleep(DELAY)
        try:
            u = urllib.parse.urlsplit(url)
            root = (u.scheme, u.netloc)
            if root not in robots:
                robots[root] = get_robots(url)
            robot, status = robots[root]
            if (x.get("_template_retry") or x.get("_document_retry") or x.get("_route_probe") or x.get("_home_retry")) and robot and status == "loaded":
                rate = robot.request_rate(USER_AGENT)
                delay = max(1.5, robot.crawl_delay(USER_AGENT) or 0,
                            rate.seconds / max(1, rate.requests) if rate else 0)
                if delay > 15:
                    results[url] = (None, "deferred_by_policy", None)
                    continue
                time.sleep(delay)
            if x.get("_policy_retry") and robot is not None and status != "loaded":
                results[url] = (None, "no_confirmed_policy", None)
                continue
            if robot is None or not robot.can_fetch(USER_AGENT, url):
                results[url] = (robot, status, None)
            else:
                guard = RecoveryRedirect(x.get("_expected"), robot) if x.get("_recheck") or x.get("_route_probe") else None
                response = fetch_page(url, recovery=guard) if guard else fetch_page(url)
                results[url] = (robot, status, response)
        except Exception as exc:
            results[url] = (None, type(exc).__name__, None)
    return results


def run_extraction(batch_size: int = BATCH_SIZE, coverage_limit: int = 0, dry_run: bool = False,
                   recovery_only: bool = False) -> dict:
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    endpoint_doc = json.loads(ENDPOINTS.read_text(encoding="utf-8"))
    opportunity_seeds = json.loads(OPPORTUNITY_SEED_FILE.read_text(encoding="utf-8")) if OPPORTUNITY_SEED_FILE.exists() else {}
    data = {"schema_version": 1, "pages": [], "runs": []}
    if OUTPUT.exists():
        data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    candidates_by_url = {row.get("url"): row for row in endpoint_doc.get("items", []) if row.get("url") and not email_link(row["url"])}
    for seed in opportunity_seeds.get("pages", []):
        if seed.get("url"):
            candidates_by_url[seed["url"]] = {**candidates_by_url.get(seed["url"], {}), **seed}
    if not recovery_only:
        quarantine_challenges(data.get("pages", []))
        hold_empty_text(data.get("pages", []))
    previous = {row["url"]: row for row in data.get("pages", [])}
    covered = {reg for item in previous.values() if item.get("fetch_status") == "ok"
               for reg in item.get("regions", [])}
    seen_domains = {item.get("source_domain") for item in previous.values()}
    candidates = [{**x, "_first_read": url not in previous,
                   "_new_domain": x.get("source_domain") not in seen_domains,
                   "_uncovered": bool(set(x.get("regions", [])) - covered)}
                  for url, x in candidates_by_url.items()]
    # News feeds point to aggregators. Use publisher matches to prioritize
    # already trusted endpoints without treating a feed URL as evidence.
    leads_path = ROOT / "data/italy_discovery_leads.json"
    if leads_path.exists():
        leads = json.loads(leads_path.read_text(encoding="utf-8"))["items"]
        domains = {lead.get("publisher_domain") for lead in leads
                   if lead.get("category") != "institutional_vocal_reference"
                   and lead.get("freshness_status") == "recent"}
        organizers = endpoint_doc.get("sources", []) + opportunity_seeds.get("sources", [])
        domains.update(priority_domains(leads, organizers))
        candidates = [{**row, "_related_lead": row.get("source_domain") in domains}
                      for row in candidates]
    sources = {row["domain"]: row for row in endpoint_doc.get("sources", [])}
    for source in opportunity_seeds.get("sources", []):
        sources.setdefault(source["domain"], source)
    extracted_at = now_iso()
    now = datetime.fromisoformat(extracted_at)
    active, deferred, counts = queue.partition(candidates, previous.values(), now.year)
    budget = min(24, batch_size // 7)
    repairs = recovery_batch(previous, candidates_by_url, sources, now, budget)
    registered = (x for x in active if x.get("source_domain") in sources)
    repairs.extend(policy_rechecks(previous, registered, now, repairs, budget))
    repairs.extend(template_rechecks(previous, candidates_by_url, sources, now, repairs, budget))
    repairs.extend(document_rechecks(previous, sources, now, repairs, budget))
    repair_urls = {x["url"] for x in repairs}
    hints = repair_candidates(previous.values(), now)
    prior_routes = data.get("verified_routes", {})
    routes = active_routes(previous, hints, prior_routes, now)
    attempts = data.get("route_attempts", {})
    probes, planned = queue.plan_route_checks(previous, hints, sources, now, repairs, budget, routes, attempts)
    # Quarantine only while the replacement evidence is live. Keep the
    # original in the ring. After max backoff it can return to ordinary rotation.
    diverted = {u for u in routes if age_hours(previous[u], now) < 14 * 24}
    probe_urls = {p["url"] for p in probes}
    reserved_urls = repair_urls | probe_urls
    unavailable = reserved_urls | diverted | set(planned)
    if recovery_only and not reserved_urls:
        return {"pages_checked": 0, "skipped_reason": "no_due_rechecks"}
    if recovery_only:
        selected, extra = repairs + probes, []
    else:
        extra = coverage_batch([x for x in active if x["url"] not in unavailable], sources, previous,
                               coverage_limit, now) if coverage_limit else []
        extra = [x for x in extra if x["url"] not in unavailable]
        extra_domains = {x["source_domain"] for x in extra}
        start = extraction_start_index(data)
        # Keep the cursor anchored to the full list even as cooldowns expire.
        start %= max(1, len(active))
        ring = active[start:] + active[:start]
        eligible = [x for x in ring if x["url"] not in unavailable and not cooling(previous.get(x["url"], {}), now)
                    and not (previous.get(x["url"], {}).get("fetch_status") == "ok"
                             and age_hours(previous[x["url"]], now) < 8)]
        # Prefer different hosts across the two queues. Keep the spare capacity
        # available to other URLs if this is a small or nearly exhausted list.
        independent = [x for x in eligible if x["source_domain"] not in extra_domains]
        if len(independent) < batch_size:
            extra_urls = {x["url"] for x in extra}
            independent = [x for x in eligible if x["url"] not in extra_urls]
        # Sample lower-priority results to catch mixed or mislabelled notices.
        audit = [x for x in deferred if x["url"] not in previous and x["source_domain"] not in extra_domains][:batch_size//40]
        # Reserve limited slots for previously unreadable scans, even when the PDF backlog is large.
        scans = [x for x in independent if previous.get(x["url"],{}).get("extraction_status","").startswith(
            ("pdf_no_text", "pdf_parse_error", "pdf_ocr_empty", "pdf_ocr_error"))
            and age_hours(previous[x["url"]], now) >= 48]
        scans.sort(key=lambda x: (not bool(queue.VOCAL.search(x["url"])), previous[x["url"]].get("last_seen_at","")))
        scans = scans[:min(5, batch_size//20)]
        pending = [x for x in independent if x["_first_read"]]
        pending.sort(key=lambda x: (not x.get("_related_lead"), not (queue.VOCAL.search(x["url"]+" "+x.get("anchor_text","")) or specialist(x.get("anchor_text",""))),
                                    not bool(queue.PRIORITY.search(x["url"]+" "+x.get("anchor_text",""))),
                                    -int((x.get("sitemap_lastmod") or "0")[:4]) if (x.get("sitemap_lastmod") or "0")[:4].isdigit() else 0))
        reserved, per_site = repairs + probes + scans, {}
        for x in pending:
            if len(reserved) >= batch_size//2:
                break
            domain=x["source_domain"]
            if per_site.get(domain,0) < 3:
                reserved.append(x)
                per_site[domain]=per_site.get(domain,0)+1
        preferred={x["url"] for x in reserved}
        selected = select_page_batch([x for x in independent if x["url"] not in preferred], 0,
            batch_size=batch_size-len(audit)-len(reserved),
            reviewed_urls={x["url"] for x in previous.values() if is_currently_reviewed(x)})
        selected = queue.spread_publishers(selected, independent, reserved + audit + extra)
        rotating_urls = {x["url"] for x in selected if not x.get("_selected_as_priority")}
        advance = max((i+1 for i, x in enumerate(ring) if x["url"] in rotating_urls), default=0)
        selected = [{**x, "monitor_only": True} if x["url"] == sources.get(x["source_domain"], {}).get("official_website") else x for x in selected]
        selected.extend(reserved)
        selected.extend(audit)
        selected.extend(extra)
    groups = {}
    for x in selected:
        groups.setdefault(x["source_domain"], []).append(x)
    with ThreadPoolExecutor(max_workers=8) as pool:
        fetched = {url: result for group in pool.map(fetch_domain, groups.values()) for url, result in group.items()}
    route_bodies = {}
    for url in probe_urls:
        robot, policy, response = fetched[url]
        if (policy == "loaded" and robot and robot.can_fetch(USER_AGENT, url) and response
                and response[1] == 200 and response[0] and response[3] == previous[url]["final_url"]
                and robot.can_fetch(USER_AGENT, response[3])
                and response[2].partition(";")[0].strip().lower() == "text/html"):
            route_bodies[url] = response[0]
    receipts = {}
    home_urls = {p["url"] for p in repairs if p.get("_home_retry")}
    document_checks = {}
    confirmed_policies = set()
    for url in repair_urls:
        robot, status, _ = fetched[url]
        if (status == "loaded" and robot and (not previous[url].get("fetch_error") or url.lower().endswith(".pdf") or url in home_urls)
                and robot.can_fetch(USER_AGENT, url)):
            confirmed_policies.add(url)
        response = fetched[url][2]
        if response and response[1] == 200 and response[0]:
            receipts[url] = (response[3], sha256(response[0]).hexdigest())
    incoming: list[dict] = []
    errors: list[dict] = []
    global OCR_END
    OCR_END = time.monotonic() + 180
    for candidate in selected:
        domain = candidate.get("source_domain", "")
        robot, robot_status, response = fetched.pop(candidate["url"])
        if response is None:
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
        body, status, content_type, final_url, last_modified = response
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
            if status >= 400 and last_modified:
                until = next_retry(last_modified, now)
                if until:
                    incoming[-1]["retry_after"] = until
        elif (domain not in ARTICLE_BLOCKS and not candidate.get("monitor_only") and not trento_notice(final_url)
              and (prior := previous.get(candidate["url"])) and prior.get("fetch_status") == "ok"
              and not CHOIR_CALL_RE.search(prior.get("title") or "") and (prior.get("content_excerpt") or "").strip()
              and not MIXED_VOICE_CALL.search(prior["content_excerpt"][:700])
              and not RESULT_NOTICE.search(prior["content_excerpt"][:700])
              and prior.get("content_sha256") == sha256(body).hexdigest()
              and prior.get("extractor_version") == EXTRACTOR_VERSION and prior.get("final_url") == final_url
              and prior.get("extraction_status") in ("html", "pdf_text")):
            incoming.append({**prior, "last_seen_at": extracted_at, "fetch_status": "ok"})
        else:
            try:
                extracted = {}
                if (not candidate.get("_document_retry")
                        and previous.get(candidate["url"], {}).get("fetch_error") == "unconfirmed_document"):
                    # An ordinary rotation cannot overturn a previously failed identity check.
                    raise IncompleteRecovery("unconfirmed_document")
                if candidate.get("_home_retry") and candidate["url"] not in confirmed_policies:
                    raise IncompleteRecovery("unconfirmed_content")
                if candidate.get("_document_retry") and (
                        final_url != candidate["url"] or final_url not in confirmed_policies
                        or content_type.partition(";")[0].strip().lower() != "application/pdf"
                        or not body.startswith(b"%PDF-") or not body.rstrip().endswith(b"%%EOF")):
                    raise IncompleteRecovery("unconfirmed_document")
                extracted, extraction_status = page_text(body, content_type, final_url,
                                                        allow_ocr=not candidate.get("_document_retry"))
                prior = previous.get(candidate["url"], {})
                if extraction_status == "html" and challenge_page(extracted["title"], extracted["text"], final_url):
                    login = login_form(extracted["title"], extracted["text"], final_url)
                    incoming.append(dict(url=candidate["url"], source_domain=domain,
                                         regions=candidate.get("regions", []), source_names=candidate.get("source_names", []),
                                         extracted_at=extracted_at, last_seen_at=extracted_at,
                                         fetch_status="access_challenge", challenge_pending=True,
                                         challenge_kind="login" if login else "wait",
                                         classification="not_reviewed", review_status="pending_source_verification",
                                         publication_status="not_publishable"))
                    continue
                if extraction_status == "html" and adjacent_posts_only(extracted["title"], extracted["text"]):
                    raise IncompleteRecovery("missing_article")
                if not extracted["text"].strip() and prior.get("fetch_error"):
                    raise IncompleteRecovery("empty_body")
                if candidate.get("_document_retry"):
                    excerpt = extracted["text"][:450].strip()
                    check = (confirm_document(body, final_url, excerpt, MAX_PDF_PAGES)
                             if extraction_status == "pdf_text" else None)
                    if not check:
                        raise IncompleteRecovery("unconfirmed_document")
                    document_checks[final_url] = (sha256(body).hexdigest(), excerpt, check)
                elif candidate.get("_recheck") or prior.get("fetch_error") in {"unconfirmed_content","missing_article"}:
                    if not readable_recovery(prior, extracted, final_url, extraction_status):
                        raise IncompleteRecovery
                if candidate.get("_home_retry") and extracted["title"] != prior.get("title"):
                    raise IncompleteRecovery("unconfirmed_content")
                if candidate.get("_template_retry") and (
                        not extracted.get("article_scoped") or extracted["title"] != prior.get("title")
                        or (domain in {"agisweb.it", "accademiabizantina.it"} and extracted["canonicals"] != [final_url])
                        or extracted["text"][:700].strip() == prior.get("content_excerpt", "").strip()):
                    raise IncompleteRecovery("missing_article")
                classification = classify_page(extracted["title"] or extracted["heading"], extracted["meta_description"], extracted["text"], final_url)
                if candidate.get("_document_retry") and classification["classification"] == "excluded_faculty_admin":
                    # Retain dates, not the names of committee members adjacent to them.
                    for mention in classification["date_mentions"]:
                        mention["evidence"] = mention["date"]
                directory = candidate.get("monitor_only") or re.fullmatch(
                    r"(?:bandi|ammissioni|avvisi|audizioni|concorsi|master-?classes?|selezioni|lavora-con-noi|news)",
                    urllib.parse.urlsplit(final_url).path.rstrip("/").split("/")[-1], re.I)
                if directory and extraction_status == "html":
                    more = navigation_links(body.decode("utf8", "replace"), final_url)
                    links = {x["url"]:x for x in extracted["related_announcement_links"] + more}
                    extracted["related_announcement_links"] = list(links.values())[:20]
                    extracted["pdf_links"] = [url for url in extracted["pdf_links"] if directory_notice_pdf(url)]
                    candidate = {**candidate, "monitor_only": True}
            except Exception as exc:
                error = (str(exc) or "unconfirmed_content") if isinstance(exc, IncompleteRecovery) else "parse: " + type(exc).__name__
                errors.append({"url": candidate["url"], "error": error})
                incoming.append(dict(url=candidate["url"], source_domain=domain, regions=candidate.get("regions", []),
                                     source_names=candidate.get("source_names", []), extracted_at=extracted_at, last_seen_at=extracted_at, fetch_status="fetch_error",
                                     fetch_error=error, classification="not_reviewed", publication_status="not_publishable"))
                if (error == "missing_article" and final_url == candidate["url"] and robot_status == "loaded"
                        and domain == "conservatorio.net" and (preview := poster_preview(body, final_url))):
                    incoming[-1]["pending_poster"] = dict(preview, checked_at=extracted_at)
                if (isinstance(exc, IncompleteRecovery) and extracted.get("canonicals") == [candidate["url"]]
                        and final_url == candidate["url"] and extracted.get("article_pdfs")):
                    incoming[-1]["pending_attachments"] = extracted["article_pdfs"]
                continue
            if candidate.get("monitor_only"):
                classification.update(classification="directory_only", application_deadline_candidates=[],
                                      classified_event_date_candidates=[], date_mentions=[])
            related_links = extracted.get("related_announcement_links", [])
            if not candidate.get("monitor_only") and related_links and not specialist(extracted["title"] or extracted["heading"]) and not VOICE_RE.search(extracted["title"] or extracted["heading"]):
                classification["classification"] = "vocal_reference"
            incoming.append({
                "url": candidate["url"], "final_url": final_url,
                "source_domain": domain,
                "regions": candidate.get("regions", []), "source_names": candidate.get("source_names", []),
                "extracted_at": extracted_at, "last_seen_at": extracted_at,
                "last_modified": last_modified,
                "fetch_status": "ok", "content_type": content_type,
                "extractor_version": EXTRACTOR_VERSION,
                "extraction_status": extraction_status, "monitor_only": bool(candidate.get("monitor_only")),
                "title": extracted["title"] or extracted["heading"],
                "meta_description": extracted["meta_description"],
                "content_excerpt": (document_checks[final_url][1] if candidate.get("_document_retry")
                                    else extracted["text"][:2500]),
                **({"pdf_text_check": document_checks[final_url][2]} if candidate.get("_document_retry") else {}),
                **({"article_scoped": True} if extracted.get("article_scoped") else {}),
                "pdf_links": extracted.get("pdf_links", []),
                "related_announcement_links": extracted.get("related_announcement_links", []),
                "content_sha256": sha256(body).hexdigest(),
                **classification,
                "review_status": "pending_source_verification",
                "publication_status": "not_publishable",
            })


    hold_empty_text(incoming)
    verify_readable_batch(incoming)
    # Do not let a network-wide failure replace the last usable review set.
    if (not candidates and not recovery_only) or (incoming and not any(x["fetch_status"] == "ok" for x in incoming)):
        raise RuntimeError("No readable official pages in batch. Keeping previous discovery data.")
    if recovery_only:
        # Keep the normal rotation, ordering, freshness timestamp and unrelated records unchanged.
        changes = merge_page_reviews([previous[u] for u in reserved_urls], incoming)
        updated = {r["url"]:r for r in changes}
        merged = [updated.get(r["url"], r) for r in data["pages"]]
    else:
        merged = merge_page_reviews(data.get("pages", []), incoming)
    flow = reconcile_failures(data["pages"], merged)
    recovery = verify_recovery(previous, merged, incoming, repair_urls, receipts,
                               confirmed_policies, document_checks)
    verified, routing = verify_routes(previous, merged, planned, route_bodies, now, prior_routes)
    routing["diverted"] = len(diverted)
    if planned or prior_routes or attempts:
        data["verified_routes"] = verified
        data["route_attempts"] = {u: extracted_at if u in planned else attempts[u]
                                  for u in sorted(hints) if u in planned or u in attempts}
    discovered_pdf_items = []
    discovered_related_items = []
    known_urls = {row.get("url") for row in endpoint_doc.get("items", [])}
    for page in incoming:
        # A textless directory can still contain real links. Keep discovering those.
        if page.get("fetch_status") not in {"ok", "text_pending"}:
            if not page.get("pending_attachments"):
                continue
            # Surface only actual in-article attachment leads, never stale body fields.
            page = {**page, "pdf_links": page["pending_attachments"], "related_announcement_links": []}
        final_host = (urllib.parse.urlsplit(page.get("final_url") or page["url"]).hostname or "").removeprefix("www.")
        domain = page.get("source_domain", "")
        if final_host != domain and not final_host.endswith("." + domain):
            continue
        for pdf_url in page.get("pdf_links", []):
            pdf_url = urllib.parse.urldefrag(pdf_url)[0]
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
    if new_endpoint_items and not dry_run:
        endpoint_doc["items"] = endpoint_doc.get("items", []) + new_endpoint_items
        endpoint_doc["updated_at"] = now_iso()
        ENDPOINTS.write_text(json.dumps(endpoint_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    run = {
        "started_at": extracted_at,
        "candidate_pages_available": len(candidates),
        "backlog_before": counts,
        "new_reads": sum(x["fetch_status"]=="ok" and previous.get(x["url"],{}).get("fetch_status")!="ok"
                         and x["url"] in candidates_by_url for x in incoming),
        "pages_checked": len(selected),
        "pages_read": sum(x["fetch_status"] == "ok" for x in incoming),
        "text_pending": sum(x["fetch_status"] == "text_pending" for x in incoming),
        "access_limited": sum(x["fetch_status"] in {"blocked_by_robots", "robots_unavailable", "access_challenge"} for x in incoming),
        "additional_sources": len(extra),
        "successful_domains": len({x["source_domain"] for x in incoming if x["fetch_status"] == "ok"}),
        "directory_reads": sum(bool(x.get("monitor_only")) and x["fetch_status"] == "ok" for x in incoming),
        "potential_vocal_opportunities": sum(row.get("classification") == "potential_vocal_opportunity" for row in incoming),
        "vocal_references": sum(row.get("classification") == "vocal_reference" for row in incoming),
        "pdf_pages": sum(row.get("extraction_status") == "pdf_text" for row in incoming),
        "fetch_errors": len(errors),
        "recovery": recovery,
        "route_repair": routing,
        "failure_balance": flow,
        "pdf_links_discovered": len(discovered_pdf_items),
        "related_announcement_links_discovered": len(discovered_related_items),
        "errors": errors[:30],
    }
    if recovery_only:
        data.update(pages=merged, last_targeted_recheck=run)
    else:
        data.update({
            "schema_version": 1,
            "extractor_version": EXTRACTOR_VERSION,
            "updated_at": now_iso(),
            "candidate_pages_available": len(candidates),
            "next_page_index": (start + advance) % max(1, len(active)),
            "pages": merged,
        })
        data["runs"] = ([run] + data.get("runs", []))[:90]
    if not dry_run:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--recovery-only", action="store_true",
                        help="Check only due failures without advancing or refreshing the regular sweep")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE, help=f"maximum official pages to process per run (default: {BATCH_SIZE})")
    parser.add_argument("--coverage-limit", type=int, default=0)
    args = parser.parse_args()
    if args.coverage_limit < 0:
        parser.error("--coverage-limit cannot be negative")
    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    run = run_extraction(batch_size=args.batch_size, coverage_limit=args.coverage_limit,
                         dry_run=args.dry_run, recovery_only=args.recovery_only)
    print(json.dumps(run, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
