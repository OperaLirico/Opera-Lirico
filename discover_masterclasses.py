#!/usr/bin/env python3
"""Discover masterclass candidates from curated official and discovery sources.

The discovery job refreshes evidence; auto_publish_official_events.py applies
the publication gates for official organiser announcements. Third-party leads
remain private discovery signals until an organiser-owned page is found.
"""
from __future__ import annotations

import hashlib
import json
import re
from disciplines import identify, COURSE_TERMS
from notice_dates import SIGNAL_RE as DATE_RE, full_date_parts, parsed_dates
from notice_dates import extract_event_dates, CANCELLED_RE
from extract_official_opportunity_pages import classify_date_mentions
import time
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from scrapling.fetchers import Fetcher

import robots_policy

ROOT = Path(__file__).resolve().parent
SOURCES_PATH = ROOT / "data" / "masterclass_sources.json"
CANDIDATES_PATH = ROOT / "data" / "masterclass_candidates.json"
PUBLISHED_PATH = ROOT / "data" / "masterclasses.json"
TIMEOUT = 15
DELAY = 1.0
MASTERCLASS_RE = re.compile(
    COURSE_TERMS + r"|master.?class|masterclass|corso(?:\s+di)?\s+perfezionamento|"
    r"corsi?\s+di\s+canto|vocal\s+(?:course|intensive|coaching)|"
    r"collaborative piano studio|piano intensive|pianists? program(?:me)?|"
    r"corso (?:per|di) (?:maestr[io] collaborator[ei]|accompagnamento pianistico|pianoforte)|"
    r"opera\s+(?:academy|studio)|summer\s+(?:program|programme|course)",
    re.I,
)
VOICE_RE = re.compile(
    r"opera\s+singer|opera\s+sing|classical\s+sing|voice|vocal|cantant|"
    r"canto\s+lirico|canto|soprano|mezzosoprano|contralto|tenore|baritono|basso|"
    r"repetiteur|répétiteur|accompanist",
    re.I,
)
NOISE_RE = re.compile(r"privacy|cookie|facebook|instagram|linkedin|youtube|newsletter", re.I)
GENERIC_NAV_RE = re.compile(r"^(?:skip to (?:main )?content|salta al contenuto|vai al contenuto|home|menu|conservatorio|istituzione)$", re.I)
GENERIC_LISTING_RE = re.compile(r"^(?:master.?class(?:es)?(?:\s*[-|–—:]\s*.+)?|corsi e master.?class(?:es)?\b.*|courses?\s*[|–-]\s*voice)$", re.I)
MAX_TEXT = 30000
MAX_LINKS = 8


def now_iso() -> str:
    return datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds")


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def has_future_date(value: str, today: date | None = None) -> bool:
    # Optional reference date keeps tests deterministic; production uses Rome local date.
    today = today or datetime.now(ZoneInfo("Europe/Rome")).date()
    # A year in a navigation link or footer cannot refresh an expired course.
    # Preserve season-only leads when the page gives no concrete date at all.
    full_dates = full_date_parts(value)
    if not full_dates:
        return any(int(year) >= today.year for year in re.findall(r"\b(20\d{2})\b", value))
    return any(day >= today for day in parsed_dates(full_dates))


def source_status(origin: str, target: str, status: str) -> str:
    """An organizer linking to another site does not establish ownership of it."""
    if status != "official":
        return status
    try:
        hosts = [(urlsplit(u).hostname or "").lower().removeprefix("www.") for u in (origin, target)]
    except ValueError:
        return "third_party"
    return "official" if hosts[0] and hosts[0] == hosts[1] else "third_party"


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, ""))


def is_generic_candidate_title(title: str, source_name: str = "") -> bool:
    value = clean(title)
    if not value:
        return True
    if GENERIC_NAV_RE.fullmatch(value) or GENERIC_LISTING_RE.fullmatch(value):
        return True
    source = clean(source_name)
    if source and value.casefold().startswith(source.casefold()):
        suffix = value[len(source):].strip(" -–—|:")
        if not suffix or len(suffix) <= 24:
            return True
    return False


def slug(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return value[:70] or "masterclass"


def fetch_allowed(url: str):
    """Respect robots.txt and validate every redirect hop before fetching."""
    return robots_policy.fetch_page_with_robots(
        url, Fetcher.get, timeout=TIMEOUT, retries=0, delay=1.2
    )


def extract_page(response, url: str) -> tuple[str, str, list[tuple[str, str]]]:
    title = clean(response.css("title::text").get() or "")
    text = clean(response.get_all_text(separator=" ") or "")[:MAX_TEXT]
    links: list[tuple[str, str]] = []
    # A menu link back to the current course carries only a navigation label.
    # Do not let it replace the curated programme title or cost a second fetch.
    seen: set[str] = {canonical_url(url)}
    for node in response.css("a")[:MAX_LINKS * 4]:
        try:
            label = clean(node.css("::text").get() or "")
            href = (node.css("::attr(href)").get() or "").strip()
        except Exception:
            continue
        target = canonical_url(urljoin(url, href))
        if not target.startswith(("https://", "http://")) or NOISE_RE.search(target):
            continue
        if not (MASTERCLASS_RE.search(label) or MASTERCLASS_RE.search(target)):
            continue
        if target in seen:
            continue
        seen.add(target)
        links.append((label[:180], target))
        if len(links) >= MAX_LINKS:
            break
    return title, text, links


def make_candidate(source: dict, url: str, title: str, text: str, checked_at: str,
                   discovery_label: str = "", *, registration_text: str = "") -> dict | None:
    configured_title = clean(source.get("title_hint", ""))
    blob = " ".join((title, discovery_label, configured_title, text))
    if is_generic_candidate_title(title, source.get("name", "")) and not discovery_label and not configured_title:
        return None
    # A curated source may provide an editorial title for an official programme
    # page whose browser title is generic (for example, "Master Class").
    if not MASTERCLASS_RE.search(" ".join((title, discovery_label, configured_title))):
        return None
    if not VOICE_RE.search(text) and not (set(identify(discovery_label or configured_title or title)) & set(identify(text))):
        return None
    international = source.get("country", "IT") != "IT"
    if international:
        # Never let a configured season or navigation label provide evidence.
        blob = " ".join((title, text))
        session_dates = extract_event_dates(blob)
        if not session_dates:
            return None
        blob += "\n" + registration_text
    date_signals = DATE_RE.findall(blob)
    if not date_signals or not has_future_date(blob):
        return None
    # Capture a short, human-readable excerpt around the first useful signal.
    match = MASTERCLASS_RE.search(text)
    start = max(0, match.start() - 180) if match else 0
    excerpt = text[start:start + 700].strip()
    label = discovery_label or configured_title or title or source["name"]
    if is_generic_candidate_title(label, source.get("name", "")):
        label = title or source["name"]
    if is_generic_candidate_title(label, source.get("name", "")):
        return None
    candidate_title = label if len(label) > 8 else title or source["name"]
    normalized_url = canonical_url(url)
    identity = hashlib.sha256((source["id"] + "|" + normalized_url).encode()).hexdigest()[:12]
    return {
        "candidate_id": identity,
        **{k: source[k] for k in ("country", "timezone", "source_language") if source.get(k)},
        **({
            "explicit_dates": session_dates,
            "application_deadline_candidates": sorted({m["date"] for m in classify_date_mentions(blob)
                                                      if m["role"] == "application_deadline"}),
            "cancellation_signal": bool(CANCELLED_RE.search(blob)),
        } if international else {}),
        "disciplines": identify(candidate_title),
        "title_hint": candidate_title[:240],
        "source_name": source["name"],
        "source_type": source.get("source_type", "organizer"),
        "publisher_status": source_status(source["url"], normalized_url, source.get("publisher_status", "unknown")),
        "source_url": normalized_url,
        "discovered_from": source["url"],
        "checked_at": checked_at,
        "discovery_status": "candidate_found",
        "review_status": ("pending_manual_review" if source.get("country", "IT") != "IT"
                          else "pending_automatic_publication"),
        "publication_status": "not_published",
        "date_signals": date_signals[:12],
        "date_context": [
            clean(blob[max(0, match.start() - 100):match.end() + 100])
            for match in list(DATE_RE.finditer(blob))[:8]
        ],
        "evidence_excerpt": excerpt,
        "verification_note": (
            "International source. Compare dates and eligibility with the original notice before publication."
            if international else "Discovery signal. Automatic publication requires an organiser-owned source, discipline relevance, future dates and retained page evidence."
        ),
    }


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def is_already_published(candidate: dict, published_items: list[dict]) -> bool:
    candidate_url = canonical_url(candidate.get("source_url", ""))
    candidate_title = clean(candidate.get("title_hint", "")).casefold()
    candidate_evidence = " ".join([
        candidate_title,
        clean(candidate.get("evidence_excerpt", "")),
        " ".join(clean(part) for part in candidate.get("date_context", [])),
    ]).casefold()
    if not candidate_url:
        return False
    for item in published_items:
        if (item.get("publisher_status") != "official"
                or item.get("review_status") != "verified"
                or item.get("publication_status") != "published"):
            continue
        if canonical_url(item.get("source_url", "")) != candidate_url:
            continue
        if item.get("country", "IT") != "IT" or candidate.get("country", "IT") != "IT":
            if candidate.get("country") != item.get("country") or candidate.get("cancellation_signal"):
                continue
            dates = set(candidate.get("explicit_dates", []))
            expected = {(item.get(key) or "")[:10] for key in ("start_at", "end_at")}
            deadline = (item.get("application_deadline_date") or item.get("application_deadline_at") or "")[:10]
            if (expected <= dates and max(dates)[:4] <= max(expected)[:4]
                    and set(candidate.get("application_deadline_candidates", [])) == ({deadline} if deadline else set())):
                return True
            continue
        teacher_names = [clean(part).casefold() for part in (item.get("teacher") or "").split(";")]
        if any(name and name in candidate_evidence for name in teacher_names):
            return True
        published_title = clean(item.get("title", "")).casefold()
        # A recurring course can keep a single URL. A newer season on
        # the same page must re-enter the queue for review.
        season = re.fullmatch(r"(.{12,}) (20[0-9]{2})", published_title)
        if season and season[1] in candidate_title:
            years = [y for date in candidate.get("date_signals", [])
                     for y in re.findall(r"\b20[0-9]{2}\b", date)]
            if years and max(years) == season[2]:
                return True
        if published_title and (published_title in candidate_evidence or candidate_evidence in published_title):
            return True
    return False


def deduplicate_candidates(items: list[dict]) -> list[dict]:
    """Collapse legacy fragment duplicates while retaining review decisions."""
    merged: dict[tuple[str, str], dict] = {}
    for item in items:
        source = clean(item.get("source_name", "")).casefold()
        url = canonical_url(item.get("source_url", ""))
        key = (source, url)
        previous = merged.get(key)
        if previous is None:
            merged[key] = item
            continue
        # Prefer the freshest record, but never discard a completed human review.
        winner = item if item.get("checked_at", "") >= previous.get("checked_at", "") else previous
        other = previous if winner is item else item
        if other.get("review_status") not in (None, "", "pending_manual_review"):
            winner = {
                **winner,
                "review_status": other.get("review_status"),
                "review_notes": other.get("review_notes", ""),
                "reviewed_at": other.get("reviewed_at") or winner.get("reviewed_at", ""),
            }
        elif winner.get("review_notes") in (None, "") and other.get("review_notes"):
            winner = {**winner, "review_notes": other.get("review_notes")}
        if not winner.get("reviewed_at") and other.get("reviewed_at"):
            winner = {**winner, "reviewed_at": other.get("reviewed_at")}
        winner["source_url"] = url
        aliases = set(previous.get("legacy_candidate_ids", [])) | set(item.get("legacy_candidate_ids", []))
        aliases.update((previous.get("candidate_id"), item.get("candidate_id")))
        aliases.discard(None)
        aliases.discard(winner.get("candidate_id"))
        if aliases:
            winner["legacy_candidate_ids"] = sorted(aliases)
        merged[key] = winner
    return sorted(merged.values(), key=lambda x: (
        x.get("source_name", ""), x.get("title_hint", "")
    ))


def preserve_review_state(fresh: dict, previous: dict, checked_at: str) -> dict:
    """Keep first-seen metadata and compatible legacy decisions across refreshes."""
    review = previous.get("review_status", fresh.get("review_status", "pending_automatic_publication"))
    if review in {"pending_manual_review", "pending_automatic_publication"}:
        review = "pending_manual_review" if fresh.get("country", "IT") != "IT" else "pending_automatic_publication"
    return {
        **fresh,
        "first_seen_at": previous.get("first_seen_at", checked_at),
        "review_status": review,
        "review_notes": previous.get("review_notes", ""),
        "reviewed_at": previous.get("reviewed_at", ""),
    }


def discover() -> dict:
    config = load_json(SOURCES_PATH, {"sources": []})
    old = load_json(CANDIDATES_PATH, {"items": []})
    published = load_json(PUBLISHED_PATH, {"items": []})
    published_items = published.get("items", []) if isinstance(published, dict) else []
    configured_titles = {canonical_url(s["url"]): s["title_hint"]
                         for s in config.get("sources", []) if s.get("title_hint")}

    def already_listed(item):
        if is_already_published(item, published_items):
            return True
        # A second listing can lead to this exact course under a short menu
        # label. Require the same programme URL, both dates and verified season.
        url = canonical_url(item.get("source_url", ""))
        title = configured_titles.get(url)
        if not title or item.get("review_status") not in {"pending_automatic_publication", "pending_manual_review"}:
            return False
        signals = " ".join(item.get("date_signals", []))
        dates = {d.isoformat() for d in parsed_dates(full_date_parts(signals))}
        return is_already_published(dict(item, title_hint=title), [
            row for row in published_items if canonical_url(row.get("source_url", "")) == url
            and all((row.get(k) or "")[:10] in dates for k in ("start_at", "end_at"))
        ])

    old_by_id = {
        item.get("candidate_id"): item
        for item in old.get("items", [])
        if item.get("candidate_id")
        and "/archivio" not in (item.get("source_url") or "").lower()
        and has_future_date(" ".join(item.get("date_signals", [])))
        and not is_generic_candidate_title(item.get("title_hint", ""), item.get("source_name", ""))
        and not already_listed(item)
    }
    for item in old_by_id.values():
        item["publisher_status"] = source_status(
            item.get("discovered_from", ""), item.get("source_url", ""), item.get("publisher_status", "unknown")
        )
    checked_at = now_iso()
    found: dict[str, dict] = {}
    errors: list[dict] = []

    checks = []
    for source in config.get("sources", []):
        international = source.get("country", "IT") != "IT"
        if international:
            check = {"id": source["id"], "country": source["country"], "status": "unavailable"}
            checks.append(check)
        try:
            response, access = fetch_allowed(source["url"])
            status = getattr(response, "status", 0) or 0
            if response is None or not access.get("allowed") or status >= 400:
                errors.append({"source": source["name"], "url": source["url"], "status": access.get("status"),
                               "http_status": status or access.get("http_status")})
                continue
            page_url = access.get("final_url") or source["url"]
            title, text, links = extract_page(response, page_url)
            registration_text = ""
            if international:
                # Single programme pages only. A second page can contain the
                # registration terms, but it may not cross organiser domains.
                links = []
                terms_url = source.get("deadline_url")
                if terms_url:
                    if source_status(page_url, terms_url, "official") != "official":
                        raise ValueError("Invalid terms host")
                    terms, policy = fetch_allowed(terms_url)
                    if (terms is None or not policy.get("allowed") or getattr(terms, "status", 0) != 200
                            or source_status(page_url, policy.get("final_url") or terms_url, "official") != "official"):
                        errors.append({"source": source["name"], "url": terms_url, "status": "terms_unavailable"})
                        continue
                    registration_text = extract_page(terms, terms_url)[1]
            candidate = make_candidate(source, page_url, title, text, checked_at, registration_text=registration_text)
            listed = bool(candidate and already_listed(candidate))
            if international:
                check["status"] = "dates_matched" if listed else "review_required"
                if candidate:
                    check["deadlines"] = candidate["application_deadline_candidates"]
            if candidate and not listed:
                found[candidate["candidate_id"]] = candidate

            # Follow only clearly labelled masterclass/course links from the
            # source page; never spider arbitrary site navigation.
            for label, target in links:
                try:
                    child, child_access = fetch_allowed(target)
                    child_status = getattr(child, "status", 0) or 0
                    if child is None or not child_access.get("allowed") or child_status >= 400:
                        errors.append({"source": source["name"], "url": target,
                                       "status": child_access.get("status"),
                                       "http_status": child_status or child_access.get("http_status")})
                        continue
                    child_url = child_access.get("final_url") or target
                    child_title, child_text, _ = extract_page(child, child_url)
                    candidate = make_candidate(
                        source, child_url, child_title, child_text, checked_at, label
                    )
                    if candidate and not already_listed(candidate):
                        found[candidate["candidate_id"]] = candidate
                except Exception as exc:
                    errors.append({"source": source["name"], "url": target,
                                   "error": type(exc).__name__})
        except Exception as exc:
            errors.append({"source": source.get("name", "unknown"), "url": source.get("url"),
                           "error": type(exc).__name__})
        print(f"Checked: {source['name']}", flush=True)
        time.sleep(DELAY)

    # Preserve human decisions and first-seen metadata; discovery never promotes.
    merged = dict(old_by_id)
    for key, fresh in found.items():
        previous = merged.get(key, {})
        merged[key] = preserve_review_state(fresh, previous, checked_at)
    deduplicated = deduplicate_candidates(list(merged.values()))
    payload = {
        "updated_at": checked_at,
        "source_count": len(config.get("sources", [])),
        "candidate_count": len(deduplicated),
        "new_or_refreshed_this_run": len(found),
        "fetch_errors": errors,
        "international_checks": checks,
        "items": deduplicated,
    }
    CANDIDATES_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Found/refreshed {len(found)} masterclass lead(s); {len(merged)} queued. No lead was published.")
    return payload


if __name__ == "__main__":
    discover()
