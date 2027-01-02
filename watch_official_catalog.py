"""Re-read first-party evidence for live listings without rewriting curated facts."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import calendar
import hashlib
import json
from pathlib import Path
import re
from disciplines import last_deadline, notice_dates
from notice_dates import CANCELLED_RE as CANCEL
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from discover_italian_vocal_web import ITALIAN_MONTHS
from extract_official_opportunity_pages import MAX_TEXT, adjacent_posts_only, age_hours, challenge_page, fetch_domain, page_text, classify_date_mentions, clean_text

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUTPUT = DATA / "italy_catalog_watch.json"
ROME = ZoneInfo("Europe/Rome")
EXTEND = re.compile(
    r"(?:anmeldeschluss|anmeldefrist|bewerbungsfrist) (?:wurde |ist )?(?:verlängert|verschoben)|"
    r"(?:date limite d['’]inscription|inscriptions?|délai de candidature) (?:est |sont )?(?:prolongé|reporté)|"
    r"prorog[ah]|scadenza (?:posticipata|modificata)|deadline (?:has been |is )?extended|new application deadline|riapertura (?:delle )?(?:iscrizioni|ammissioni)", re.I)
FEE = re.compile(r"(?:quota (?:di |d[’'])?(?:iscrizione|partecipazione)|tassa (?:di |d[’'])?iscrizione|anmeld(?:e|ungs?)gebühr|teilnahmegebühr|droits? d[’']inscription|frais d[’']inscription|registration fee|application fee|entry fee|iscrizione)\b.{0,55}?(?:€|eur(?:o)?\.?)\s*(\d{1,4}(?:[.,]\d{2})?)(?!\d)", re.I)
ERROR = "未读到有效原文"
SCAN = "扫描件需核对"
MISMATCH = "截止日期与原文不一致"
CHANGED = "报名费用有变化"
CANCELLED = "原文出现取消或撤销通知"
EXTENDED = "原文出现延期或重开通知"
CONFLICT = "官方材料日期冲突"
REPLACED = "已核对的简章有变动，需重新确认"
HARD = {REPLACED, MISMATCH, CHANGED, CANCELLED, EXTENDED, CONFLICT, "报名费用与原文有出入"}


def host(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def target_urls(record):
    # Only use the organization's official published evidence. Do not follow application forms.
    urls = [record.get(k) for k in ("source_url", "announcement_url", "official_pdf_url")]
    if record.get("deadline_conflict") or record.get("tracks"):
        urls.extend(x["url"] for x in record["evidence"] if host(x["url"])==host(record["source_url"]))
    return list(dict.fromkeys(u for u in urls if u and u.startswith("https://") and host(u)))


SIGNAL_VERSION = 6
# Programmes with separately dated tracks can put registration after long faculty bios.
# No extra download, no larger stored excerpts or expansion of discovery candidates.
TRACK_TEXT_LIMIT = 120_000


def normalize_dates(text):
    # This normalization is for review signals only. It never writes application dates.
    # Printed PDFs can split the final year digit and punctuate an hour as a sentence.
    text = re.sub(r"\b(ore \d{1,2})\s*\.\s*(\d{2})\b", r"\1:\2", text, flags=re.I)
    text = re.sub(rf"\b(\d{{1,2}} (?:{'|'.join(ITALIAN_MONTHS)}) 20\d) (\d)\b", r"\1\2", text, flags=re.I)
    months = dict(zip(calendar.month_name[1:], ITALIAN_MONTHS))
    names = "|".join(months)
    text = re.sub(rf"\b({names})\s+(\d{{1,2}})(?:\s*(?:st|nd|rd|th))?,?\s+(20\d{{2}})\b",
                  lambda m: f"{m[2]} {months[m[1].title()]} {m[3]}", text, flags=re.I)
    text = re.sub(rf"\b(\d{{1,2}})(?:\s*(?:st|nd|rd|th))?\s+({names}),?\s+(20\d{{2}})\b",
                  lambda m: f"{m[1]} {months[m[2].title()]} {m[3]}", text, flags=re.I)
    text = re.sub(r"\btermine (?:per le )?iscrizioni\b","scadenza",text,flags=re.I)
    return re.sub(r"\b(?:video (?:audition|submission)|applications? (?:must be )?(?:received|submitted)) by\b",
                  "apply by", text, flags=re.I)


def signals(text):
    text = normalize_dates(clean_text(text))
    dates = sorted({m["date"] for m in classify_date_mentions(text) if m["role"] == "application_deadline"})
    fee_tokens = FEE.findall(text)
    fee_tokens += re.findall(r"(?:ricevuta di bonifico bancario di|receipt of a) (?:Euro?|€)\s*(\d{1,4}(?:[.,]\d{2})?)",text,re.I)
    fee_tokens += re.findall(r"quota di iscrizione(?: su [a-z]+)?(?: \([^)]{1,35}\))?\s*:?\s*(\d{1,4}(?:[.,]\d{2})?)\s*(?:€|euro\b)", text, re.I)
    fees = sorted({float(f.replace(",", ".")) for f in fee_tokens})
    # "Salvo proroghe" after the employment period is not a change to the call.
    notices = re.sub(r"\bsalvo\s+(?:eventuali\s+)?proroghe\b", "", text, flags=re.I)
    # A conditional refund clause is not a cancellation announcement.
    notices = re.sub(r"\bif (?:such an?|the|an?) (?:event|competition|audition|masterclass) is cancell?ed\b",
                     "", notices, flags=re.I)
    return {"deadlines": dates[-10:], "fees": fees[:10], "cancelled": bool(CANCEL.search(notices)),
            "extension": bool(EXTEND.search(notices))}


def inspect_response(url, fetched, previous, now, *, dated_tracks=False, windows=(), reviewed_scan=False):
    robot, status, response = fetched
    stamp = now.isoformat(timespec="seconds")
    result = {**previous, "last_seen_at": stamp, "url": url}
    if not response:
        return dict(result, error="robots:" + status if robot is None else "robots:blocked")
    body, code, content_type, final_url, error = response
    if code != 200 or not body:
        return dict(result, error="HTTP " + str(code) if code not in (0, 200) else "unavailable")
    if host(final_url) != host(url) or (urlsplit(url).path.strip("/") and not urlsplit(final_url).path.strip("/")):
        return dict(result, error="redirect")
    digest = hashlib.sha256(body).hexdigest()
    # Reviewed scans already have page-specific evidence. Compare the actual
    # bytes in evaluate instead of depending on fallible OCR on every refresh.
    if reviewed_scan and body.startswith(b"%PDF-"):
        return dict(url=url, last_seen_at=stamp, last_success=stamp, digest=digest,
                    scan=True, signals={}, signal_version=SIGNAL_VERSION)
    if (digest == previous.get("digest") and previous.get("signals") and not previous.get("scan")
            and previous.get("signal_version") == SIGNAL_VERSION
            and previous.get("dated_tracks", False) == dated_tracks
            and set(previous.get("windows", {})) == set(windows)):
        result.pop("error", None)
        return dict(result, last_success=stamp)
    try:
        limit = TRACK_TEXT_LIMIT if dated_tracks else MAX_TEXT
        page, kind = page_text(body, content_type, final_url, html_limit=limit)
        text = clean_text(page.get("title","") + " " + page["text"])
        if (len(text) < 70 or challenge_page(page.get("title",""), page["text"], final_url)
                or (kind == "html" and adjacent_posts_only(page.get("title",""), page["text"]))
                or re.search("just a moment|access denied|verify you are human", text[:180], re.I)):
            return dict(result, error="empty or unreadable")
        facts = signals(text)
        if windows:
            normalized = lambda s: re.sub(r"[\s–—-]+", "", s.casefold())
            visible = normalized(text)
            result["windows"] = {quote: normalized(quote) in visible for quote in sorted(windows)}
    except Exception as exc:
        return dict(result, error=type(exc).__name__)
    scan = kind.startswith("pdf_ocr")
    before = previous.get("signals", {})
    if before and facts != before:
        result["previous_signals"] = before
        result["changed_at"] = stamp
    result.pop("error", None)
    return dict(result, last_success=stamp, signals=facts, scan=scan, digest=digest,
                signal_version=SIGNAL_VERSION, dated_tracks=dated_tracks)


def verified_deadline(record, check):
    # A shared PDF may have different closing dates for each voice. A review is
    # specific to the file, advertised role and published date or exact deadline.
    if check.get("error") or not check.get("digest"):
        return None
    for item in reversed(record.get("evidence", [])):
        if (item.get("url") == check.get("url") == record.get("official_pdf_url")
                and item.get("content_sha256") and item.get("page")
                and (item.get("verified_deadline_at") or item.get("verified_deadline_date"))):
            if (item["content_sha256"] != check["digest"]
                    or item.get("verified_deadline_at") != record.get("application_deadline_at")
                    or (item.get("verified_deadline_date") and (
                        item["verified_deadline_date"] != record.get("application_deadline_date")
                        or not item.get("disciplines") or item["disciplines"] != record.get("disciplines")))
                    or item.get("voice_types") != record.get("voice_types")):
                return False
            return {"date":(item.get("verified_deadline_at") or item["verified_deadline_date"])[:10], "page":item["page"], "digest":check["digest"]}
    return None


def fee_period_evidence(record, checks):
    """Match the current base fee to a reviewed table, never to the optional total."""
    proof = next((e for e in reversed(record.get("evidence", [])) if "fee_periods_eur" in e), None)
    if proof is None:
        return None, None
    pdf = record.get("official_pdf_url")
    site = record.get("announcement_url") or record.get("source_url")
    documents = [c for c in checks if c.get("url") == pdf]
    notices = [c for c in checks if c.get("url") == site]
    if (not pdf or proof.get("url") != pdf or len(documents) != 1 or len(notices) != 1 or site == pdf
            or not proof.get("page") or not re.fullmatch(r"[a-f0-9]{64}", proof.get("content_sha256") or "")
            or documents[0].get("digest") != proof["content_sha256"]
            or any(c.get("error") or c.get("scan") or not c.get("last_success")
                   for c in documents + notices)):
        return None, REPLACED
    notice = notices[0]
    try:
        zone = ZoneInfo(record.get("timezone") or "Europe/Rome")

        def local_day(stamp):
            moment = datetime.fromisoformat(stamp)
            if moment.utcoffset() is None:
                raise ValueError("ambiguous time")
            return moment.astimezone(zone).date()

        periods = [(date.fromisoformat(p["from"]), date.fromisoformat(p["through"]), p["amount"])
                   for p in proof["fee_periods_eur"]]
        if (len(periods) < 2 or any(a > b or type(f) not in (int, float) or not 0 <= f < float("inf")
                                   for a, b, f in periods)
                or any(right[0] - left[1] != timedelta(days=1) for left, right in zip(periods, periods[1:]))
                or periods[-1][1].isoformat() != record.get("application_deadline_date")):
            return None, REPLACED
        day = local_day(notice["last_success"])
        for i, (start, end, amount) in enumerate(periods):
            if start <= day <= end:
                if notice.get("signals", {}).get("fees") != [amount]:
                    return None, CHANGED
                if (i and notice.get("previous_signals", {}).get("fees") == [periods[i-1][2]]
                        and start <= local_day(notice["changed_at"]) <= day):
                    return notice, None
                return None, None
    except (ValueError, KeyError, TypeError):
        return None, REPLACED
    return None, CHANGED


def evaluate(record, checks):
    issues = set()
    if record.get("window_evidence"):
        # The catalogue quotes the reviewed exam registration period, not the exam date.
        if not checks or any(c.get("error") for c in checks):
            return [ERROR]
        return [] if any(c.get("windows", {}).get(record["window_evidence"]) for c in checks) else [REPLACED]
    when = (record.get("application_deadline_at") or record.get("application_deadline_date") or "")[:10]
    if record.get("deadline_conflict"):
        issues.add(CONFLICT)
    scheduled, fee_issue = fee_period_evidence(record, checks)
    if fee_issue:
        issues.add(fee_issue)
    expected = notice_dates(record)
    observed = [set(x["signals"]["deadlines"]) for x in checks if x.get("signals",{}).get("deadlines") and not x.get("scan")]
    if len(observed)>1 and all(len(x)==1 for x in observed) and not set.intersection(*observed) and not all(s <= expected for s in observed):
        issues.add(CONFLICT)
    for check in checks:
        if check.get("error"):
            issues.add(ERROR)
        facts = check.get("signals", {})
        reviewed = verified_deadline(record, check)
        if reviewed is False:
            issues.add(REPLACED)
        if check.get("scan"):
            if reviewed:
                continue
            issues.add(SCAN)
            if facts.get("deadlines") and when and when not in facts["deadlines"]:
                issues.add("扫描件日期与收录日期不一致")
            elif when and when in facts.get("deadlines",[]):
                issues.add("扫描件日期与收录日期相符")
            if facts.get("cancelled") or facts.get("extension"):
                issues.add("扫描件疑似改期或取消")

            continue
        if facts.get("cancelled"):
            issues.add(CANCELLED)
        dates = facts.get("deadlines", [])
        if facts.get("extension") and (not when or when not in dates):
            issues.add(EXTENDED)
        if when and len(dates) == 1 and not expected.intersection(dates) and not record.get("deadline_conflict"):
            issues.add(MISMATCH)
        fees = facts.get("fees", [])
        old = check.get("previous_signals", {})
        if (check is not scheduled and fees and old.get("fees") and fees != old["fees"]
                and check.get("changed_at","") > (record.get("last_verified_at") or "")):
            issues.add(CHANGED)
        if len(fees)==1 and record.get("fee_eur") is not None and fees[0] != record["fee_eur"]:
            issues.add("报名费用与原文有出入")
    return sorted(issues)


def days_until_application(record, now):
    """Prioritize the next remaining direction, including scholarship rounds."""
    zone = ZoneInfo(record.get("timezone") or "Europe/Rome")
    today = now.astimezone(zone).date()
    common = record.get("application_deadline_at") or record.get("application_deadline_date")
    days = []
    for track in record.get("tracks") or [{}]:
        value = track.get("application_deadline_at") or track.get("application_deadline_date") or common
        if not value:
            continue
        dt = datetime.fromisoformat(value)
        if dt.tzinfo:
            if dt < now:
                continue
            dt = dt.astimezone(zone)
        if dt.date() >= today:
            days.append((dt.date() - today).days)
    return min(days) if days else (-1 if last_deadline(record) else 999)


def needs_confirmation(record, now, days, readable, verified_scans):
    if days > 7 or readable or verified_scans:
        return False
    verified = record.get("last_verified_at") or record.get("checked_at")
    return not verified or (now - datetime.fromisoformat(verified)).total_seconds() > 48 * 3600


def monitored_records(data):
    for name in ("opportunities","masterclasses"):
        for item in json.loads((data / (name+".json")).read_text(encoding="utf-8"))["items"]:
            if (item.get("publication_status"), item.get("review_status"), item.get("publisher_status")) == ("published","verified","official"):
                yield item
    manual = data / "conservatori_manual.json"
    if manual.exists():
        for program in json.loads(manual.read_text(encoding="utf-8")).get("programs", []):
            if all(program.get(k) for k in ("id","institution_id","window_evidence","application_deadline_date","source_url")):
                yield program


def run(data=DATA, now=None, limit=48):
    now = now or datetime.now(ROME)
    path = data / OUTPUT.name
    prev = json.loads(path.read_text(encoding="utf-8")).get("checks",{}) if path.exists() else {}
    import extract_official_opportunity_pages as extractor
    import time
    extractor.OCR_END = time.monotonic() + 100
    records = []
    track_urls = set()
    scan_reviews = {}
    windows = {}
    due = {}
    for record in monitored_records(data):
        days = days_until_application(record, now)
        if days < 0:
            continue
        urls = target_urls(record)
        records.append((record, days, urls))
        if any(t.get("application_deadline_at") or t.get("application_deadline_date")
               for t in record.get("tracks", [])):
            track_urls.update(urls)
        for url in urls:
            # Shared PDFs must not bypass parsing for another unreviewed listing.
            pinned = any(e.get("url") == url == record.get("official_pdf_url") and e.get("page")
                         and e.get("content_sha256") and e.get("verified_deadline_date")
                         for e in record.get("evidence", []))
            scan_reviews[url] = scan_reviews.get(url, True) and pinned
            prior = prev.get(url,{})
            if record.get("window_evidence"):
                windows.setdefault(url, set()).add(record["window_evidence"])
            interval = 6 if days <= 7 else 24 if days <= 30 else 72 if days <= 60 else 168
            if prior.get("error") in {"robots:blocked","robots:http_403","HTTP 403","HTTP 404"}:
                interval = 72
            age = age_hours(prior, now)
            # Revisit failed reads and unparsed evidence after an extractor change.
            outdated = (prior.get("signal_version") != SIGNAL_VERSION and age >= 6
                        and (prior.get("signal_version") != 4 or url in track_urls)
                        and (prior.get("error") in {"empty or unreadable", "unavailable"}
                             or (not prior.get("error") and not prior.get("scan")
                                 and (url in track_urls or not prior.get("signals", {}).get("deadlines")))))
            # Once per parser revision, repair a successful but incomplete
            # multi-date read. Keep failed hosts on their normal backoff.
            old_dates = prior.get("signals", {}).get("deadlines", [])
            repair = (url in track_urls and prior.get("signal_version") != SIGNAL_VERSION
                      and not prior.get("error") and not prior.get("scan")
                      and len(old_dates) > 1 and not set(old_dates) <= notice_dates(record))
            if age >= interval or outdated or repair:
                due[url] = min(due.get(url, (1000,0)), (days, -age))
    groups = {}
    for url in sorted(due, key=due.get)[:limit]:
        groups.setdefault(host(url), []).append({"url":url})
    checks = {url:prev[url] for _,_,urls in records for url in urls if url in prev}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for fetched in pool.map(fetch_domain, groups.values()):
            for url, response in fetched.items():
                checks[url] = inspect_response(url, response, checks.get(url,{}), now,
                                               dated_tracks=url in track_urls, windows=windows.get(url, ()),
                                               reviewed_scan=scan_reviews[url])
    summary = []
    for record, days, urls in records:
        evidence = [checks[u] for u in urls if u in checks]
        issues = evaluate(record, evidence)
        if len(evidence)<len(urls) or not evidence:
            issues.append("等待复查")
        ok = [e for e in evidence if not e.get("error") and not e.get("scan")]
        if ok and ERROR in issues:
            issues[issues.index(ERROR)] = "部分来源暂时无法访问"
        confirmed = {e["url"]:v for e in evidence if (v := verified_deadline(record, e))}
        summary.append({"verified_scans":confirmed, "id":record["id"], "name":record.get("title_zh") or record["title"], "urgent":days<=7,
                        **({"needs_confirmation":True} if needs_confirmation(record, now, days, ok, confirmed) else {}),
                        "urls":urls, "issues":issues, "hold":bool(HARD.intersection(issues)),
                        "readable":len(ok), "last_success":max((e["last_success"] for e in ok), default=None)})
    report = {"generated_at": now.isoformat(timespec="seconds"),"requests":sum(map(len,groups.values())),
              "records":sorted(summary,key=lambda x:(not x["hold"],not x["urgent"],not x["issues"],x["id"])),
              "checks":checks}
    if report["requests"] and not any(e.get("last_success") for e in checks.values()):
        raise RuntimeError("Could not establish an initial evidence baseline")
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report


if __name__=="__main__":
    report=run()
    print("Rechecked",report["requests"],"sources for",len(report["records"]),"published listings.")
