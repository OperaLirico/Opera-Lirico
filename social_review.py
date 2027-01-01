"""Reconcile public or privately submitted leads against the monitored catalog, read only."""
from collections import Counter
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
import json
from html import unescape
import re
import unicodedata

from discover_italian_vocal_web import ITALIAN_MONTHS, extract_event_dates
from social_sources import network, norm, untrusted_publisher
from watch_official_catalog import ROME, normalize_dates, signals, target_urls
from urllib.parse import urlsplit

VOICES = {
    "女中音": r"\bmezzo[ -]?sopran[oi]s?\b|女中音",
    "女高音": r"\bsopran[oi]s?\b|女高音",
    "女低音": r"\bcontralt[oi]s?\b|女低音",
    "假声男高音": r"\b(?:controtenor[ei]|countertenors?)\b|假声男高音",
    "男高音": r"\btenor[ei]?s?\b|男高音",
    "男中音": r"\bbariton[oei]s?\b|男中音",
    "男低音": r"\b(?:bass[oi]?|basses)\b|男低音",
}
RECAP = re.compile(r"\b(?:si (?:e|sono) conclus[oaie]|concerto (?:finale|dei vincitori)|"
                   r"riviviamo|estratto (?:dal|dalla)|iscrizioni chiuse|applications closed|highlights from|"
                   r"bando scaduto|final concert|si chiude la fase delle candidature|"
                   r"ho tenuto una masterclass|si sono svolte le (?:due )?sessioni di audizioni|"
                   r"complimenti (?:al|alla|ai)|(?:prima|seconda|terza) classificata)\b")
COMMON = set("iscrizioni italia italiana italiano italy internazionale concorso international canto lirico "
             "opera audizioni audition aperte masterclass edizione vocal corso teatro stagione lirica "
             "musica musicale musicali conservatorio statale scuola istituto canto vocale master class "
             "accademico programma programme formazione accademia academy artisti arte novita "
             "competition selezione bando giovani soprano tenore cantanti della delle degli accademia".split())
MONTH = "|".join(ITALIAN_MONTHS)
BIO = re.compile(r"\b(?:ha partecipato a(?:lle)? master ?class|attualmente frequenta|ha iniziato lo studio|"
                 r"ha studiato con|diplomat[oa] in canto|si e diplomato|semifinalist[aei]|presenza in giuria)\b")
INVITATION = re.compile(r"\b(?:bando|candidatur\w*|iscrizioni|scadenza|audizioni aperte|apply|applications|"
                        r"open call|selezione (?:di|per)|opera studio 20\d\d|ricerca cantanti|casting|"
                        r"deadline|auditions? (?:open|for)|proroga|sostituzione urgente)\b")
HEARING = re.compile(r"\b(?:audizioni (?:al congresso|parlamentari|in commissione)|intergruppo parlamentare)\b")
URL_TEXT = re.compile(r"(?:https?://|www\.|\b(?:bit\.ly|tinyurl\.com|linktr\.ee)/)\S+", re.I)


def words(text):
    return {w for w in norm(text).split() if len(w) >= 4 and w.isalpha()} - COMMON


def all_dates(text):
    dates = set(extract_event_dates(normalize_dates(text)))
    # A residency can cross a month boundary. Never guess a year across New Year.
    for day, start, end, year in re.findall(
            rf"\b(\d{{1,2}}) ({MONTH})\s*(?:al|[-–—])\s*\d{{1,2}} ({MONTH}) (20\d{{2}})\b",
            text.casefold()):
        if ITALIAN_MONTHS[start] < ITALIAN_MONTHS[end]:
            dates.update(extract_event_dates(f"{day} {start} {year}"))
    return dates


def official_session_dates(item, proof):
    # Only use a dated event from this listing's verified evidence, never its cutoff.
    dates = {item[field][:10] for field in ("performance_start_at", "performance_end_at",
             "audition_start_at", "audition_end_at", "start_at", "end_at") if item.get(field)}
    for entry in item.get("evidence", []):
        text = entry.get("excerpt", "")
        if (entry.get("url") == proof and re.search(r"\b(?:residenza|recite|audizioni|masterclass|corso)\b", text, re.I)
                and not signals(text)["deadlines"]):
            dates.update(all_dates(text))
    return dates


def catalog(directory, watch, now, pages=None, sources=None):
    """Match only to live items; require a recent, unambiguous deadline in the actual official page."""
    scans = {row["id"]: row for row in watch.get("records", [])}
    rows = []
    for name in ("opportunities", "masterclasses"):
        path = directory / (name + ".json")
        if not path.exists():
            continue
        for item in json.loads(path.read_text(encoding="utf-8"))["items"]:
            if (item.get("publication_status"), item.get("review_status"), item.get("publisher_status")) != (
                    "published", "verified", "official") or untrusted_publisher(item):
                continue
            cutoff = item.get("application_deadline_at") or item.get("application_deadline_date") or ""
            if not cutoff or cutoff[:10] < now.date().isoformat() or item.get("registration_status") in (
                    "withdrawn", "closed", "preview", "cancelled"):
                continue
            if "T" in cutoff and datetime.fromisoformat(cutoff) <= now:
                continue
            row = scans.get(item["id"], {})
            org = words(item.get("source_name"))
            proof = ""
            for url in target_urls(item):
                check = watch.get("checks", {}).get(url, {})
                facts = check.get("signals", {})
                checked = check.get("last_success")
                if (checked and not check.get("scan") and not check.get("error")
                        and not facts.get("cancelled") and facts.get("deadlines") == [cutoff[:10]]
                        and timedelta() <= now - datetime.fromisoformat(checked) <= timedelta(hours=72)):
                    proof = url
            session = official_session_dates(item, proof) - {cutoff[:10]}
            rows.append(dict(org=org, title=words(item.get("title")) - org, date=cutoff[:10],
                             session=session, name=item.get("title_zh") or item.get("title"),
                             fee=item.get("fee_eur"), url=proof or item["source_url"],
                             hold=bool(row.get("hold") or row.get("needs_confirmation") or item.get("deadline_conflict")),
                             confirmed=bool(row and proof and not row.get("issues"))))
    # Direct new leads to a relevant official notice before it enters the catalog.
    # An unlisted page is never "matched" and the publisher still evaluates it independently.
    if pages is None:
        page_file = directory / "italy_official_page_reviews.json"
        domain_file = directory / "italy_official_source_endpoints.json"
        if not page_file.exists() or not domain_file.exists():
            return rows
        pages = json.loads(page_file.read_text(encoding="utf-8"))["pages"]
        sources = json.loads(domain_file.read_text(encoding="utf-8"))["sources"]
    approved = {s["domain"] for s in sources or [] if s.get("domain")}
    seen = {url for record in scans.values() for url in record.get("urls", [])}
    for page in pages:
        if (page.get("fetch_status") != "ok" or page.get("classification") != "potential_vocal_opportunity"
                or page.get("monitor_only") or page.get("extraction_status") not in ("html", "pdf_text")
                or (page.get("extractor_version") or 0) < 6 or untrusted_publisher(page)):
            continue
        url = page.get("final_url") or page.get("url") or ""
        host = (urlsplit(url).hostname or "").removeprefix("www.")
        if not url.startswith("https://") or host not in approved or host != page.get("source_domain") or url in seen:
            continue
        dates = {d["date"] for d in page.get("date_mentions", [])
                 if d.get("role") == "application_deadline" and d.get("evidence") and d.get("date")}
        if len(dates) != 1 or min(dates) < now.date().isoformat():
            continue
        org = words(" ".join(page.get("source_names", [])))
        rows.append(dict(org=org, title=words(page.get("title")) - org, date=min(dates),
                         fee=None, url=url, hold=False, confirmed=False, candidate=True))
        seen.add(url)
    return rows


def inspect(text, records, today):
    text = unicodedata.normalize("NFKC", text)[:8000]
    text = URL_TEXT.sub(" ", text)
    facts = signals(text)
    dates = all_dates(text)
    deadlines = facts["deadlines"]
    voice_text = text.casefold()
    voices = []
    for label, pattern in VOICES.items():
        voice_text, found = re.subn(pattern, " ", voice_text)
        if found:
            voices.append(label)
    details = dict(deadlines=deadlines, dates=sorted(dates - set(deadlines))[:10],
                   fees=facts["fees"], voices=voices, publication_status="not_publishable")
    clean = norm(text)
    if HEARING.search(clean) or (BIO.search(clean) and not INVITATION.search(clean)):
        return {**details, "status":"reference"}
    keys = words(text)
    matches = [r for r in records if r["org"] & keys and r["title"] & keys
               and len((r["org"] | r["title"]) & keys) >= 3]
    if len(matches) == 1:
        item = matches[0]
        details["official_url"] = item["url"]
        if item["confirmed"] and not item["hold"]:
            details.update(official_deadline=item["date"], official_title=item["name"])
    if facts["cancelled"] or facts["extension"]:
        status = "change"
    elif RECAP.search(clean) or (dates and max(deadlines or dates) < today.isoformat()):
        status = "past"
    elif len(matches) > 1 or len(deadlines) > 1:
        status = "ambiguous"
    elif not matches:
        status = "unmatched" if text.strip() else "link_only"
    else:
        match = matches[0]
        if (match["hold"] or deadlines and deadlines != [match["date"]]
                or match["fee"] is not None and facts["fees"] and facts["fees"] != [match["fee"]]):
            status = "conflict"
        elif match.get("candidate"):
            status = "candidate"
        elif (match["confirmed"] and not deadlines and len(dates) >= 2
              and dates <= match["session"]):
            # Two matching event dates tie the post to a session. Only the official
            # evidence supplies the deadline. The social field remains empty.
            status = "session"
        elif not deadlines or not match["confirmed"]:
            status = "incomplete"
        else:
            status = "matched"
    return {**details, "status": status}


def report(doc, directory, watch, pages=None, sources=None):
    now = datetime.now(ROME)
    records = catalog(directory, watch, now, pages, sources)
    runs = doc.get("runs", []) if isinstance(doc, dict) else []
    run = runs[0] if runs else {}
    groups, raw = {}, Counter()
    for lead in (doc.get("items", doc.get("leads", [])) if isinstance(doc, dict) else doc):
        site = network(lead.get("publisher_domain"))
        if not site or lead.get("review_status") == "rejected":
            continue
        published = None
        try:
            published = parsedate_to_datetime(lead.get("published_at_source") or "").date()
            if (now.date() - published).days > 365:
                continue
        except (ValueError, TypeError, OverflowError):
            if lead.get("freshness_status") == "stale":
                continue
        title = unicodedata.normalize("NFKC", lead["title"])
        title = re.sub(r"\s*[-|–]\s*(?:instagram|facebook)\s*$", "", title, flags=re.I)
        # Keep distinct editions and different terms even when the titles are identical.
        detail = unescape(lead.get("description", ""))
        result = inspect(title + ". " + detail, records, now.date())
        raw[site] += 1
        key = (norm(title) or lead["article_url"], json.dumps(result, sort_keys=True))
        if key in groups:
            groups[key]["links"].setdefault(site, lead["article_url"])
            continue
        groups[key] = dict(result, title=title[:240], links={site: lead["article_url"]},
                           posted=published.isoformat() if published else "",
                           seen=lead.get("last_seen_at") or lead.get("discovered_at") or "")
    counts = Counter(r["status"] for r in groups.values())
    rows = sorted(groups.values(), key=lambda r:r["posted"] or r["seen"], reverse=True)
    order = ["change", "conflict", "candidate", "ambiguous", "session", "matched", "incomplete", "unmatched"]
    rows.sort(key=lambda row: not (row["deadlines"] or INVITATION.search(norm(row["title"]))))
    rows.sort(key=lambda r: order.index(r["status"]) if r["status"] in order else len(order))
    return {"profiles":run.get("profile_counts", {}), "queries":run.get("social_results", []),
            "failed":[x["query"] for x in run.get("query_errors", []) if x["query"].startswith("social:")],
            "raw":dict(raw), "duplicates":sum(raw.values())-len(groups), "counts":dict(counts),
            "items":[row for row in rows if row["status"] not in ("past","reference")][:60]}
