#!/usr/bin/env python3
"""Read-only daily quality report for structured opportunities."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "opportunities.json"
OUT = ROOT / ".github" / "audits"
ROME = ZoneInfo("Europe/Rome")
DATE_FIELDS = (
    "application_open_at", "application_deadline_at",
    "audition_start_at", "audition_end_at",
    "performance_start_at", "performance_end_at",
    "checked_at", "last_verified_at",
)
DATE_ONLY_FIELDS = ("application_deadline_date", "audition_start_date", "audition_end_date")


def parse_dt(value):
    if not isinstance(value, str) or not value.strip():
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:[0-5]\d)", value):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def parse_date(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = date.fromisoformat(value.strip())
    except (TypeError, ValueError):
        return None
    return parsed if parsed.isoformat() == value.strip() else None


def deadline_is_open(item, now):
    """Italy catalogue. A calendar date never supplies an official closing time."""
    if item.get("application_deadline_at") is not None:
        exact = parse_dt(item["application_deadline_at"])
        return exact is not None and not item.get("application_deadline_date") and exact > now
    day = parse_date(item.get("application_deadline_date"))
    return day is not None and day >= now.astimezone(ROME).date()


def deadline_is_within(item, now, days):
    if not deadline_is_open(item, now):
        return False
    cutoff = now.astimezone(ROME) + timedelta(days=days)
    exact = parse_dt(item.get("application_deadline_at"))
    if exact:
        return exact <= cutoff
    return parse_date(item["application_deadline_date"]) <= cutoff.date()


def deadline_is_expired(item, now):
    if item.get("application_deadline_at") is not None:
        exact = parse_dt(item["application_deadline_at"])
        return exact is not None and not item.get("application_deadline_date") and exact <= now
    day = parse_date(item.get("application_deadline_date"))
    return day is not None and day < now.astimezone(ROME).date()


def has_official_evidence(item, now):
    """Structural check only. This does not re-verify the organizer online."""
    checked = parse_dt(item.get("last_verified_at") or item.get("checked_at"))
    links = [item.get(field) for field in ("source_url", "announcement_url", "official_pdf_url")]
    if (not checked or checked > now or not links[0] or not links[1]
            or invalid_urls([item]) or not isinstance(item.get("evidence"), list)):
        return False
    return any(
        isinstance(e, dict) and e.get("url") and e["url"] in links
        and isinstance(e.get("excerpt"), str) and e["excerpt"].strip()
        and (stamp := parse_dt(e.get("checked_at"))) and stamp <= now
        for e in item["evidence"]
    )


URL_FIELDS = ("source_url", "announcement_url", "application_url", "official_pdf_url")


def missing_verification_timestamp(records):
    return [
        item for item in records
        if not parse_dt(item.get("last_verified_at") or item.get("checked_at"))
    ]


def invalid_urls(records):
    findings = []
    for item in records:
        for field in URL_FIELDS:
            value = item.get(field)
            if not value:
                continue
            try:
                parsed = urlparse(value) if isinstance(value, str) else None
                if parsed:
                    # Accessing port validates the numeric range, which urlparse alone does not.
                    _ = parsed.port
            except ValueError:
                parsed = None
            if (
                not parsed
                or parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or re.search(r"[\s\\]", value)
            ):
                findings.append({
                    "id": item.get("id"),
                    "title": item.get("title"),
                    "field": field,
                    "value": str(value)[:300],
                })
    return findings


def is_open_call(item, now):
    """Shared eligibility for the Rome feed's open count and draft digest."""
    if now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    now = now.astimezone(ROME)
    if (item.get("publication_status") != "published" or item.get("review_status") != "verified"
            or item.get("publisher_status") != "official" or not item.get("title") or not item.get("id")
            or item.get("hold") or item.get("deadline_conflict")
            or item.get("registration_status") not in (None, "open")):
        return False
    if item.get("application_open_at") is not None:
        opens = parse_dt(item["application_open_at"])
        if not opens or opens > now:
            return False
    return deadline_is_open(item, now) and has_official_evidence(item, now)


def apply_catalog_holds(items, directory):
    """Honor the existing watcher without rewriting source records."""
    path = directory / "italy_catalog_watch.json"
    if not path.exists():
        return items
    records = json.loads(path.read_text(encoding="utf-8"))["records"]
    held = {r["id"] for r in records if r.get("hold") or r.get("needs_confirmation")}
    return [dict(row, hold=True) if row.get("id") in held else row for row in items]


def check_source_snapshots(directory: Path) -> None:
    """Check the final files independently of the fetcher's status and classifier."""
    rejected = []
    for name in ("sources", "conservatori"):
        payload = json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
        rows = payload if isinstance(payload, list) else payload["items"]
        for row in rows:
            if row.get("status") != "ok":
                continue
            title = (row.get("title") or "").strip()
            intro = " ".join((row.get("page_text") or "")[:320].split())
            placeholder = (re.fullmatch(r"(?:one moment,? please|just a moment|verify you are human|"
                                        r"access denied|attention required! \| cloudflare)[. …!]*(?:loader)?",
                                        title, re.I) or re.match(r"(?:one moment,? please.+request is being verified"
                                                                r"|checking your browser before accessing)", intro, re.I))
            bad_cache = False
            if row.get("last_attempt_status") == "access_challenge":
                checked, attempted = parse_dt(row.get("checked_at")), parse_dt(row.get("last_attempt_at"))
                bad_cache = (not (row.get("cached") or row.get("stale")) or not checked
                             or not attempted or checked >= attempted)
            if placeholder or bad_cache:
                rejected.append(f"{name}#{row['number']}")
    if rejected:
        raise ValueError(f"Unverified successful source snapshots: {', '.join(rejected)}")


def main() -> None:
    check_source_snapshots(DATA.parent)
    now = datetime.now(ROME)
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    items = apply_catalog_holds(payload.get("items", []), DATA.parent)
    published = [item for item in items if item.get("publication_status") == "published"]
    eligible = [item for item in published if is_open_call(item, now)]
    conflicts = [item for item in published if item.get("deadline_conflict")]
    evidence_gaps = [item for item in published if not has_official_evidence(item, now)]
    within_7 = [item for item in eligible if deadline_is_within(item, now, 7)]
    within_30 = [item for item in eligible if deadline_is_within(item, now, 30)]
    expired = [item for item in published if deadline_is_expired(item, now)]
    missing_deadline = [
        item for item in published
        if not item.get("application_deadline_at") and not item.get("application_deadline_date")
    ]
    missing_source = [item for item in published if not item.get("source_url")]
    missing_verification = missing_verification_timestamp(published)
    bad_urls = invalid_urls(published)
    missing_application = [item for item in published if not item.get("application_url")]
    missing_pdf = [item for item in published if not item.get("official_pdf_url")]
    missing_both = [item for item in published if not item.get("application_url") and not item.get("official_pdf_url")]
    pending = [
        item for item in items
        if item.get("review_status") != "verified" or item.get("publisher_status") != "official"
    ]
    invalid_dates = []
    for item in items:
        for field in DATE_FIELDS:
            value = item.get(field)
            if not value:
                continue
            parsed = parse_dt(value)
            if parsed is None or parsed.astimezone(ROME).utcoffset() != parsed.utcoffset():
                invalid_dates.append({"id": item.get("id"), "field": field, "value": value})
        for field in DATE_ONLY_FIELDS:
            value = item.get(field)
            if value and parse_date(value) is None:
                invalid_dates.append({"id": item.get("id"), "field": field, "value": value})
    ids = [item.get("id") for item in items]
    duplicate_ids = sorted({value for value in ids if ids.count(value) > 1})
    stale = []
    for item in published:
        checked = parse_dt(item.get("last_verified_at") or item.get("checked_at"))
        if checked and now - checked > timedelta(days=7):
            stale.append(item)

    def compact(records):
        return [{
            "id": item.get("id"),
            "title": item.get("title"),
            "deadline": item.get("application_deadline_at") or item.get("application_deadline_date"),
            "source_url_missing": not bool(item.get("source_url")),
            "application_url_missing": not bool(item.get("application_url")),
            "official_pdf_missing": not bool(item.get("official_pdf_url")),
            "verification_timestamp": item.get("last_verified_at") or item.get("checked_at"),
        } for item in records]

    result = {
        "generated_at": now.isoformat(timespec="seconds"),
        "source_file": "data/opportunities.json",
        "total_records": len(items),
        "published_records_in_file": len(published),
        "currently_open_public_records": len(eligible),
        "deadline_conflicts": compact(conflicts),
        "published_evidence_or_link_gaps": compact(evidence_gaps),
        "deadlines_within_7_days": compact(within_7),
        "deadlines_within_30_days": compact(within_30),
        "expired_but_still_published_in_file": compact(expired),
        "published_missing_application_url": compact(missing_application),
        "published_missing_official_pdf_url": compact(missing_pdf),
        "published_missing_both_application_and_pdf": compact(missing_both),
        "published_missing_deadline": compact(missing_deadline),
        "published_missing_source_url": compact(missing_source),
        "published_missing_verification_timestamp": compact(missing_verification),
        "published_invalid_urls": bad_urls,
        "pending_or_non_official_records": compact(pending),
        "stale_verification_over_7_days": compact(stale),
        "invalid_or_non_rome_timezone_dates": invalid_dates,
        "duplicate_ids": duplicate_ids,
        "frontend_publication_gate_violations": compact([
            item for item in published
            if item.get("review_status") != "verified" or item.get("publisher_status") != "official"
        ]),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "opportunity-quality-latest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# Daily opportunity data quality",
        "",
        f"- Generated: {result['generated_at']} (Europe/Rome)",
        f"- Records in file: {len(items)}",
        f"- Published records in file: {len(published)}",
        f"- Conflicting deadlines (excluded from open count): {len(conflicts)}",
        f"- Currently open and publication-eligible: {len(eligible)}",
        f"- Deadline within 7 days: {len(within_7)}",
        f"- Deadline within 30 days: {len(within_30)}",
        f"- Expired but still present as published: {len(expired)}",
        f"- Missing application URL: {len(missing_application)}",
        f"- Missing official PDF: {len(missing_pdf)}",
        f"- Missing both application URL and PDF: {len(missing_both)}",
        f"- Missing deadline: {len(missing_deadline)}",
        f"- Missing source URL: {len(missing_source)}",
        f"- Missing/invalid verification timestamp: {len(missing_verification)}",
        f"- Invalid HTTPS URLs: {len(bad_urls)}",
        f"- Pending/non-official: {len(pending)}",
        f"- Verification older than 7 days: {len(stale)}",
        f"- Invalid/non-Europe-Rome offsets: {len(invalid_dates)}",
        f"- Duplicate IDs: {len(duplicate_ids)}",
        "",
        "This is a read-only quality report. It does not change, archive, or publish opportunity records. The website publication gate remains authoritative.",
        "",
    ]
    for title, key in (
        ("Conflicting deadlines", "deadline_conflicts"),
        ("Evidence or link gaps (held)", "published_evidence_or_link_gaps"),
        ("Deadlines within 7 days", "deadlines_within_7_days"),
        ("Deadlines within 30 days", "deadlines_within_30_days"),
        ("Expired records still in file", "expired_but_still_published_in_file"),
        ("Records missing both application URL and PDF", "published_missing_both_application_and_pdf"),
        ("Invalid dates", "invalid_or_non_rome_timezone_dates"),
        ("Missing/invalid verification timestamp", "published_missing_verification_timestamp"),
        ("Invalid HTTPS URLs", "published_invalid_urls"),
        ("Stale verification", "stale_verification_over_7_days"),
    ):
        lines.extend([f"## {title}", ""])
        rows = result[key]
        if not rows:
            lines.append("No issues.")
        else:
            for row in rows:
                lines.append(f"- {row.get('title') or row.get('id')} — {row.get('deadline') or row.get('value') or 'date unknown'}")
        lines.append("")
    (OUT / "opportunity-quality-latest.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "records": len(items),
        "published": len(published),
        "currently_open": len(eligible),
        "within_7_days": len(within_7),
        "within_30_days": len(within_30),
        "expired_in_file": len(expired),
        "missing_application": len(missing_application),
        "missing_pdf": len(missing_pdf),
        "missing_both": len(missing_both),
        "missing_source": len(missing_source),
        "missing_verification_timestamp": len(missing_verification),
        "invalid_urls": len(bad_urls),
        "pending": len(pending),
        "invalid_dates": len(invalid_dates),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
