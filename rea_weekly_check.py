"""Offline cross-check for the OperaLab adapter. No network or provider credentials."""
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import os
import time

ROME = ZoneInfo("Europe/Rome")


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.entries = []
        self.href = None

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href, self.title = dict(attrs).get('href'), ''

    def handle_data(self, data):
        if self.href:
            self.title += data

    def handle_endtag(self, tag):
        if tag == 'a' and self.href:
            self.entries.append((self.title, self.href))
            self.href = None


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def repeated_excerpts(pages):
    """Report identical nonempty excerpts on distinct unreviewed articles.

    A shared introduction alone does not establish a fault. Only schedule
    automatic repairs where we know the publisher's article structure.
    """
    groups = {}
    for page in pages:
        if (page.get("fetch_status") != "ok" or page.get("extraction_status") != "html"
                or page.get("review_status") != "pending_source_verification"
                or page.get("publication_status") != "not_publishable"
                or page.get("monitor_only") or page.get("fetch_error") or page.get("challenge_pending")
                or not page.get("url") or page.get("url") != page.get("final_url")
                or not page.get("content_sha256") or not page.get("source_domain")):
            continue
        text = (page.get("content_excerpt") or "").strip()
        title = (page.get("title") or "").strip()
        if len(text) >= 70 and title and title.casefold() not in text.casefold():
            groups.setdefault((page["source_domain"], text), {})[page["url"]] = title.casefold()
    return {url for group in groups.values() if len(set(group.values())) >= 3 for url in group}


def document_referrers(pages):
    """Only trust stored, directly read same-origin HTML articles and explicit links."""
    from urllib.parse import urlsplit, unquote
    import re
    links = {}
    for row in pages:
        url = row.get("url", "")
        if (row.get("fetch_status") != "ok" or row.get("final_url") != url
                or row.get("extraction_status") != "html" or row.get("fetch_error")
                or row.get("cached") or row.get("stale") or row.get("challenge_pending") or row.get("robots_status")
                or not re.fullmatch("[0-9a-f]{64}", row.get("content_sha256") or "")
                or len((row.get("content_excerpt") or "").strip()) < 70):
            continue
        try:
            src = urlsplit(url)
        except ValueError:
            continue
        if (src.scheme != "https" or not src.hostname or src.netloc != src.hostname or src.query or src.fragment
                or src.hostname.removeprefix("www.") != row.get("source_domain")):
            continue
        for link in row.get("pdf_links") or []:
            if not isinstance(link, str):
                continue
            try:
                dst = urlsplit(link)
            except ValueError:
                continue
            path = unquote(dst.path)
            if (dst.scheme == "https" and dst.netloc == src.netloc and not dst.query and not dst.fragment
                    and not re.search(r"[@\\\x00-\x1f]", path) and ".." not in path.split("/")
                    and path.lower().endswith(".pdf")):
                links.setdefault(link, set()).add(url)
    return links


def confirm_document(body, url, excerpt, limit=10):
    """Independently compare Poppler's first page with the extractor and the linked filename."""
    from urllib.parse import urlsplit, unquote
    import re
    import subprocess
    if not body.startswith(b"%PDF-") or not body.rstrip().endswith(b"%%EOF"):
        return None
    try:
        proc = subprocess.run(["pdftotext", "-f", "1", "-l", str(limit + 1), "-layout", "-enc", "UTF-8", "-", "-"],
                              input=body, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=12, check=True)
        # Poppler emits a form feed for each page, including a final image-only page.
        pages = proc.stdout.decode("utf-8").split("\f")
        if len(pages) < 2 or pages.pop().strip():
            return None
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None

    def words(value):
        return set(re.findall(r"[a-z0-9]{4,}", value.casefold()))

    filename = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
    identifiers = words(filename)
    front = words(pages[0])
    observed = words(excerpt)
    # A generic filename or a matching institutional header is insufficient.
    if (len(identifiers) < 3 or not identifiers <= front or len(identifiers & observed) < 2
            or len(observed) < 20 or len(front & observed) < 0.8 * len(observed)):
        return None
    return {"checked": min(len(pages), limit), "more": len(pages) > limit,
            "without_text": [i for i, text in enumerate(pages[:limit], 1) if not text.strip()]}


def verify_recovery(previous, merged, incoming, scheduled, receipts, confirmed_policies=frozenset(),
                    document_checks=None):
    """Independently reconcile the before/after ledger, before any file is written."""
    from urllib.parse import urlsplit
    import re
    current = {row["url"]: row for row in merged}
    observed = {row["url"]: row for row in incoming}
    require(len(current) == len(merged) and len(observed) == len(incoming), "duplicate page observation")
    require(scheduled <= observed.keys(), "missing scheduled recheck")
    recovered = []
    failed = []
    repeated = repeated_excerpts(previous.values()) if any(
        previous[url].get("fetch_status") == "ok" for url in scheduled) else set()
    document_checks = document_checks or {}
    parents = document_referrers(previous.values()) if document_checks else {}
    for url in sorted(scheduled):
        old = previous[url]
        new = current[url]
        seen = observed[url]
        policy_only = old["fetch_status"] == "robots_unavailable" and not old.get("fetch_error")
        if url in repeated:
            require(old.get("final_url") == url and not old.get("robots_status"), "invalid previous template")
        elif policy_only:
            require(old.get("final_url") == url and old.get("content_sha256") and old.get("title")
                    and old.get("robots_status") in {"html_instead_of_robots", "invalid_robots_response",
                                                    "error_TimeoutError", "error_RemoteDisconnected"}
                    and not old.get("challenge_pending"), "not a previously readable notice")
        else:
            require(old["fetch_status"] in {"fetch_error", "robots_unavailable"} and old.get("fetch_error"),
                    "not a recorded failure")
        require(new.get("publication_status") == old.get("publication_status") == "not_publishable"
                and new.get("review_status") == old.get("review_status") == "pending_source_verification",
                "recovery cannot approve a candidate")
        require(new["source_domain"] == old["source_domain"] and new["last_seen_at"] == seen["last_seen_at"]
                and datetime.fromisoformat(new["last_seen_at"]) > datetime.fromisoformat(old["last_seen_at"]),
                "missing fresh observation")
        require(seen["fetch_status"] == new["fetch_status"], "recheck status mismatch")
        if new["fetch_status"] != "ok":
            require(new.get("content_sha256") == old.get("content_sha256"), "lost last known evidence")
            failed.append({"url": url, "result": seen.get("fetch_error") or seen["fetch_status"]})
            continue
        require(new.get("final_url") == url
                and urlsplit(new["final_url"]).netloc == urlsplit(url).netloc
                and urlsplit(new["final_url"]).scheme == "https", "unverified recovery target")
        digest = seen.get("content_sha256", "")
        if url.lower().endswith(".pdf"):
            require(url in confirmed_policies and old.get("fetch_error") in {"HTTP 200", "empty_body", "incomplete_body", "unconfirmed_document"}
                    and old.get("fetch_status") == "fetch_error" and not old.get("challenge_pending")
                    and not old.get("robots_status") and not old.get("monitor_only")
                    and any(previous[parent]["source_domain"] == old["source_domain"] for parent in parents.get(url, ()))
                    and seen.get("extraction_status") == "pdf_text" and seen.get("final_url") == url
                    and new.get("pdf_text_check") and new["pdf_text_check"] == seen.get("pdf_text_check")
                    and document_checks.get(url) == (digest, seen.get("content_excerpt"), new["pdf_text_check"])
                    and new.get("extraction_status") == "pdf_text" and not new.get("robots_status")
                    and new.get("content_type", "").partition(";")[0].strip().lower() == "application/pdf",
                    "missing independent document evidence")
        else:
            require(seen.get("extraction_status") == "html" and seen.get("title"), "missing HTML title")
        require(receipts.get(url) == (new["final_url"], digest)
                and re.fullmatch(r"[a-f0-9]{64}", digest) and new.get("content_sha256") == digest
                and new.get("content_excerpt") == seen.get("content_excerpt", "")[:700]
                and len(new.get("content_excerpt", "").strip()) >= 70
                and new.get("extracted_at") == new["last_seen_at"]
                and "fetch_error" not in new and "consecutive_failures" not in new,
                "incomplete recovery evidence")
        if not urlsplit(url).path.strip("/"):
            require(url in confirmed_policies and old.get("monitor_only") and new.get("monitor_only")
                    and old.get("final_url") == url and old.get("title") == new.get("title")
                    and new.get("classification") == "directory_only" and not new.get("robots_status"),
                    "unverified directory recovery")
        if url in repeated:
            require(url in confirmed_policies and new["final_url"] == url and not new.get("robots_status")
                    and new["content_excerpt"].strip() != old["content_excerpt"].strip()
                    and new["title"] == old["title"] and seen.get("article_scoped") is True,
                    "template recheck lacks distinct article evidence")
        if policy_only:
            require(url in confirmed_policies and new["final_url"] == url and not new.get("robots_status"),
                    "policy recovery requires current permission")
        cause = "repeated_excerpt" if url in repeated else "robots_unavailable" if policy_only else old["fetch_error"]
        recovered.append({"url": url, "before": cause,
                          "sha256": digest})
    return {"scheduled": len(scheduled), "restored": recovered, "pending": failed}


def verify_readable_batch(rows):
    """Verify evidence before saving a batch. Titles, HTTP 200 and hashes alone are insufficient."""
    for row in rows:
        if row.get("fetch_status") == "ok":
            require(row.get("content_sha256") and (row.get("content_excerpt") or "").strip()
                    and not row.get("fetch_error"), "missing body evidence")
        if row.get("fetch_status") == "text_pending":
            require(not (row.get("content_excerpt") or "").strip()
                    and row.get("publication_status") == "not_publishable"
                    and row.get("classification") == "not_reviewed", "unverified empty notice")


def open_failures(pages):
    """Failed reads carry their cause across temporary policy outages."""
    return {p["url"] for p in pages if p.get("fetch_status") == "fetch_error" or
            (p.get("fetch_error") and p.get("fetch_status") in {"robots_unavailable", "blocked_by_robots", "access_challenge"})}


def reconcile_failures(before, after):
    """Account for every open URL. A status change or eviction is not a read."""
    old, new = open_failures(before), open_failures(after)
    by_url = {p["url"]:p for p in after}
    require(len(by_url) == len(after), "duplicate review URL")
    require(len({p["url"] for p in before}) == len(before), "duplicate baseline URL")
    missing = old - by_url.keys()
    resolved = old - new - missing
    for url in resolved:
        page = by_url[url]
        verify_readable_batch([page])
        require(page.get("fetch_status") == "ok" and page.get("content_sha256")
                and not page.get("fetch_error"), "lost failure without evidence")
    require(len(old) + len(new - old) == len(new) + len(resolved) + len(missing),
            "unbalanced failure ledger")
    return {"before":len(old), "added":len(new - old), "read":len(resolved),
            "missing":len(missing), "after":len(new),
            "waiting_for_policy":sum(by_url[u]["fetch_status"] != "fetch_error" for u in new)}


def repair_candidates(pages, now):
    """Trace old 404s to recent same-site evidence. Suggestions never close an incident."""
    from urllib.parse import urlsplit, unquote
    import re

    def safe(url, domain):
        try:
            u = urlsplit(url)
        except ValueError:
            return False
        return (u.scheme == "https" and domain and u.netloc == u.hostname
                and u.netloc.removeprefix("www.") == domain and not u.query and not u.fragment
                and "@" not in unquote(u.path) and "\\" not in unquote(u.path)
                and "/cdn-cgi/" not in u.path and ".." not in unquote(u.path).split("/"))

    broken = {p["url"]: p for p in pages if p.get("fetch_status") == "fetch_error"
              and p.get("fetch_error") == "HTTP 404" and safe(p["url"], p.get("source_domain"))}
    reads, parents, articles = {}, {}, set()
    for page in pages:
        domain = page.get("source_domain")
        url = page["url"]
        if (page.get("fetch_status") != "ok" or page.get("extraction_status") != "html"
                or page.get("fetch_error") or page.get("challenge_pending") or page.get("final_url") != url
                or not safe(url, domain) or not re.fullmatch("[a-f0-9]{64}", page.get("content_sha256", ""))
                or len((page.get("content_excerpt") or "").strip()) < 70):
            continue
        try:
            if not timedelta(0) <= now - datetime.fromisoformat(page["last_seen_at"]) <= timedelta(days=7):
                continue
        except (KeyError, ValueError, TypeError):
            continue
        if page.get("monitor_only") and page.get("classification") == "directory_only":
            reads[url] = page
        elif (not page.get("monitor_only") and not page.get("robots_status") and page.get("title")
              and not page.get("cached") and not page.get("stale") and page.get("review_status") != "rejected"):
            articles.add(url)
        links = list(page.get("pdf_links", []))
        links.extend(r.get("url") for r in page.get("related_announcement_links", []) if isinstance(r, dict))
        for target in links:
            if target in broken and broken[target]["source_domain"] == domain:
                parents.setdefault(target, set()).add(url)

    result = {}
    for old in broken:
        # Only strip a repeated directory prefix. Never change host, slug, year, PDF or ID.
        u = urlsplit(old)
        parts = u.path.strip("/").split("/")
        matches = []
        if not parts[-1].lower().endswith(".pdf"):
            for i in range(1, len(parts)-1):
                if parts[i] == parts[0] and all(x.isdigit() for x in parts[1:i]):
                    candidate = u._replace(path="/" + "/".join(parts[i:]) +
                                           ("/" if u.path.endswith("/") else "")).geturl()
                    if candidate in reads:
                        matches.append(candidate)
        # Archives sometimes drop a YYYY/MM/DD prefix. Only suggest an already-read
        # exact slug. Check the original publication day separately, never an event date.
        suggestion = {}
        dated = re.fullmatch(r"/([0-9]{4}/[0-9]{2}/[0-9]{2})/([a-z0-9]+(?:-[a-z0-9]+)+/?)", u.path)
        if dated and broken[old].get("review_status") == "pending_source_verification":
            target = u._replace(path="/" + dated[2]).geturl()
            try:
                day = datetime.strptime(dated[1], "%Y/%m/%d").date()
            except ValueError:
                day = None
            if target in articles and day and day <= now.date():
                suggestion = {"dated_article_candidate": target, "expected_publication_day": day.isoformat()}
        if old in parents or len(matches) == 1 or suggestion:
            result[old] = {"referrers": sorted(parents.get(old, ())),
                           "directory": matches[0] if len(matches) == 1 else None, **suggestion}
    return result



class RouteEvidence(HTMLParser):
    """A second parser, independent of the body extractor. Keep only identity fields."""
    def __init__(self, raw):
        super().__init__()
        self.bases, self.links, self.canonicals, self.og_urls, self.days = [], [], [], [], []
        self.feed(raw.decode("utf-8", "replace"))
        self.close()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        link = values.get("href") or ""
        if tag == "base":
            self.bases.append(link)
        if tag == "a" and link:
            self.links.append(link)
        if tag == "link" and "canonical" in (values.get("rel") or "").lower().split():
            self.canonicals.append(link)
        if tag == "meta" and values.get("property") == "og:url":
            self.og_urls.append(values.get("content"))
        if tag == "meta" and values.get("property") == "article:published_time":
            self.days.append((values.get("content") or "")[:10])
        if tag == "time" and "published" in (values.get("class") or "").split():
            self.days.append((values.get("datetime") or "")[:10])


def active_routes(rows, suggestions, routes, now):
    """Expire bindings independently of the raw 404 ledger and of the planner."""
    from urllib.parse import urljoin, urlsplit
    import re
    def matches(page, digest, stamp):
        return (page.get("content_sha256") == digest and re.fullmatch("[0-9a-f]{64}", digest or "")
                and page.get("fetch_status") == "ok" and page.get("extraction_status") == "html"
                and page.get("review_status") == "pending_source_verification"
                and page.get("publication_status") == "not_publishable"
                and not any(page.get(k) for k in ("robots_status","fetch_error","challenge_pending","cached","stale"))
                and stamp <= datetime.fromisoformat(page["last_seen_at"]) <= now)

    live = {}
    for old, entry in routes.items():
        try:
            hint = suggestions.get(old, {})
            origin = rows[old]
            stamp = datetime.fromisoformat(entry["checked_at"])
            target = entry["target"]
            page = rows[target]
            if (not timedelta(0) <= now-stamp < timedelta(days=7)
                    or origin.get("fetch_error") != "HTTP 404" or origin.get("fetch_status") != "fetch_error"
                    or origin.get("review_status") != "pending_source_verification"
                    or origin.get("publication_status") != "not_publishable"
                    or origin.get("last_seen_at") != entry["failed_at"]
                    or not datetime.fromisoformat(entry["failed_at"]) < stamp
                    or target != page.get("final_url") or page.get("title") != entry["title"]
                    or not matches(page, entry["digest"], stamp)):
                continue
            if (hint.get("dated_article_candidate") == target
                    and hint["expected_publication_day"] == entry.get("publication_day")):
                live[old] = entry
            elif hint.get("directory") == target:
                ref = rows[entry["parent"]]
                address = ref.get("final_url")
                base, link = entry["base"], entry["href"]
                if (matches(ref, entry["parent_digest"], stamp) and ref.get("monitor_only")
                        and ref["source_domain"] == origin["source_domain"] and address == entry["parent_url"]
                        and urlsplit(address).scheme == "https" and urlsplit(base).scheme == "https"
                        and urlsplit(address).netloc == urlsplit(base).netloc == urlsplit(old).netloc
                        and urljoin(address, link) == old and urljoin(base, link) == target):
                    live[old] = entry
        except (ValueError, KeyError, TypeError):
            continue
    return live


def verify_routes(previous, merged, planned, responses, now, routes):
    """Commit only fresh, independently checked bindings. Never edit a failure or a publication."""
    from hashlib import sha256
    from urllib.parse import urljoin
    rows = {r["url"]: r for r in merged}
    proposals = repair_candidates(merged, now)
    retained = active_routes(rows, proposals, routes, now)
    stamp = now.isoformat(timespec="seconds")
    docs = {}
    for url, raw in responses.items():
        page = rows[url]
        if (page.get("last_seen_at") != stamp or page.get("extracted_at") != stamp
                or page.get("fetch_status") != "ok" or page.get("title") != previous[url].get("title")
                or page.get("final_url") != previous[url].get("final_url")
                or page.get("content_sha256") != sha256(raw).hexdigest()):
            continue
        try:
            doc = RouteEvidence(raw)
        except (ValueError, AssertionError):
            continue
        if ((doc.canonicals and doc.canonicals != [page["final_url"]])
                or any(u != page["final_url"] for u in doc.og_urls)):
            continue
        docs[url] = doc
    pending = []
    for old, (target, parent) in planned.items():
        retained.pop(old, None)
        candidate = None
        if target in docs and old in proposals and rows[old] == previous[old]:
            dest = rows[target]
            proof = dict(target=target, checked_at=stamp, failed_at=rows[old]["last_seen_at"],
                         title=dest["title"], digest=dest["content_sha256"])
            if parent is None:
                day = proposals[old].get("expected_publication_day")
                doc = docs[target]
                if day and doc.canonicals == [target] and set(doc.days) == {day}:
                    candidate = dict(proof, publication_day=day)
            elif parent in docs and len(docs[parent].bases) == 1:
                address = rows[parent]["final_url"]
                base = docs[parent].bases[0]
                for link in docs[parent].links:
                    if (base.startswith("https://") and link and not link.startswith(("/", "http", "#"))
                            and len(link) < 512 and "\\" not in link and ":" not in link
                            and urljoin(address, link) == old and urljoin(base, link) == target):
                        candidate = dict(proof, parent=parent, parent_url=address, base=base, href=link,
                                         parent_digest=rows[parent]["content_sha256"])
                        break
        if candidate and active_routes(rows, proposals, {old: candidate}, now):
            retained[old] = candidate
        else:
            pending.append(old)
    return retained, dict(checked=len(planned), confirmed=len(planned)-len(pending), pending=pending,
                          withdrawn=sorted(routes.keys()-retained.keys()), active=len(retained))


def fixed_reference():
    """Frozen membership only. A shallow checkout can run the exact same audit."""
    from hashlib import sha256
    path = Path(__file__).resolve().parent / "tests" / "official-failures-20261229.sha256"
    raw = path.read_text(encoding="ascii")
    keys = set(raw.splitlines())
    require(len(keys) == 125 and sha256(raw.encode()).hexdigest() ==
            "8123ce8c12f1a21f62632b091f81c82fca52b47918c4185fc71aee97bc057588", "changed failure reference")
    return keys


def same_resource(url, final):
    """Report a different article separately, including redirects on the same host."""
    from urllib.parse import urlsplit
    try:
        start, end = urlsplit(url), urlsplit(final)
        if (start.scheme not in ("http", "https") or end.scheme not in (start.scheme, "https")
                or not start.hostname or not end.hostname or start.netloc != start.hostname
                or end.netloc != end.hostname):
            return False
        return (start.hostname.removeprefix("www.") == end.hostname.removeprefix("www.")
                and (start.path or "/", start.query) == (end.path or "/", end.query))
    except (ValueError, TypeError):
        return False


def follow_failures(pages, keys, since, now):
    """Report original URL outcomes independently of the rotating queue and new failures."""
    from collections import Counter
    from hashlib import sha256
    from scripts.page_evidence import blocked_snapshot
    import re
    seen = set()
    states = Counter()
    for page in pages:
        url = page["url"]
        token = sha256(url.encode()).hexdigest()
        if token not in keys:
            continue
        require(token not in seen, "duplicate reference observation")
        seen.add(token)
        status = page.get("fetch_status")
        if status != "ok":
            states[status if status in {"fetch_error", "robots_unavailable", "blocked_by_robots",
                                        "access_challenge", "text_pending"} else "unknown"] += 1
            continue
        try:
            newer = since < datetime.fromisoformat(page["last_seen_at"]) <= now
        except (ValueError, KeyError, TypeError):
            newer = False
        if (not newer or page.get("stale") or page.get("cached")
                or page.get("fetch_error") or page.get("challenge_pending")
                or not re.fullmatch("[a-f0-9]{64}", page.get("content_sha256") or "")
                or not (page.get("content_excerpt") or "").strip()
                or blocked_snapshot(dict(page, page_text=page["content_excerpt"]))):
            states["insufficient"] += 1
        elif not same_resource(url, page.get("final_url") or ""):
            states["destination_review"] += 1
        else:
            states["same_resource"] += 1
    states["missing"] = len(keys - seen)
    require(sum(states.values()) == len(keys), "unbalanced fixed sample")
    return dict(total=len(keys), remaining=len(keys)-states["same_resource"], outcomes=dict(states))


def fetch_summary(reviews):
    """Keep incident stock, latest batch and access limits on separate denominators."""
    from collections import Counter
    pages = reviews["pages"]
    outstanding = open_failures(pages)
    policy_outages = {p["url"] for p in pages if p.get("fetch_status") == "robots_unavailable"
                      and not p.get("fetch_error")}
    text_pending = {p["url"] for p in pages if p.get("fetch_status") == "text_pending"}
    challenges = {p["url"] for p in pages if p.get("challenge_pending")}
    errors = [p for p in pages if p.get("fetch_status") == "fetch_error"]
    run = next(iter(reviews.get("runs", [])), {})
    by_cause = Counter((p.get("fetch_error") or "unknown").split(":")[0] for p in errors)
    checks = [p["pdf_text_check"] for p in pages if p.get("pdf_text_check") and p["fetch_status"] == "ok"]
    return dict(fetch_errors=len(errors), unresolved_reads=len(outstanding),
                document_rechecks_with_page_counts=len(checks),
                document_rechecks_needing_page_review=sum(bool(c["without_text"] or c["more"]) for c in checks),
                unresolved_in_policy_queue=len(outstanding)-len(errors),
                policy_outages_without_fetch_error=len(policy_outages),
                unresolved_including_policy_outages=len(outstanding | challenges | text_pending | policy_outages),
                text_pending=len(text_pending), unresolved_total=len(outstanding | challenges | text_pending),
                pending_challenges=len(challenges), unresolved_including_challenges=len(outstanding | challenges),
                failed_domains=len({p.get("source_domain") for p in errors}),
                failures_by_cause=dict(by_cause),
                access_limited=sum(p.get("fetch_status") in {"blocked_by_robots", "robots_unavailable", "access_challenge"} for p in pages),
                last_batch={k:run.get(k) for k in ("started_at","pages_checked","pages_read","text_pending","fetch_errors","access_limited")},
                confirmed_recoveries=len(run["recovery"]["restored"]) if "recovery" in run else None)


def verify(rows, watch, selected, body, now, sending=False):
    """Use a separate calendar calculation and inspect the actual rendered list."""
    local = now.astimezone(ROME)
    records = {r['id']: r for r in watch['records']}
    require(len(records) == len(watch['records']), "duplicate watch id")
    expected = {}
    if sending:
        stamp = datetime.fromisoformat(watch['generated_at'])
        require(timedelta(0) <= now-stamp <= timedelta(hours=48), 'stale catalog watch')
    for r in rows:
        key = r['id']
        check = records.get(key, {})
        if ('vocal' not in r.get('disciplines', ['vocal']) or r['publication_status'] != 'published' or r.get('deadline_conflict')
                or r.get('hold') or check.get('hold')
                or r.get('registration_status') in ('preview','closed','withdrawn','cancelled')):
            continue
        if r.get('application_open_at') and datetime.fromisoformat(r['application_open_at']) > now:
            continue
        exact = r.get('application_deadline_at')
        day = r.get('application_deadline_date')
        require(bool(exact) != bool(day), 'ambiguous deadline')
        if exact:
            end = datetime.fromisoformat(exact)
            require(end.tzinfo is not None, 'missing deadline zone')
            if end <= now:
                continue
        elif day < local.date().isoformat():
            continue
        require(r.get('publisher_status') == 'official' and r.get('review_status') == 'verified',
                'unverified publication')
        require(key not in expected, 'duplicate publication')
        if sending:
            require(check and not check.get('issues') and check.get('hold') is False,
                    'missing watch or unresolved issue')
            checked = datetime.fromisoformat(check['last_success'])
            require(timedelta(0) <= now-checked <= timedelta(days=7), 'stale verification')
            require(r['announcement_url'] in check['urls'] or r['source_url'] in check['urls'],
                    'watch target changed')
        expected[key] = r
    ids = [r['id'] for r in selected]
    require(len(ids)==len(set(ids)) and set(ids)==set(expected), 'coverage mismatch')
    require('全部开放机会</h2>' in body, 'missing complete section')
    listing = body.split('全部开放机会</h2>',1)[1].split('</ol>',1)[0].split('<hr',1)[0]
    links = Links()
    links.feed(listing)
    require(links.entries == [(expected[k]['title'],expected[k]['announcement_url']) for k in ids],
            'rendered list differs from approved records')
    if sending:
        require(bool(ids), 'no verified opportunities')
        require(all(not any(t in json.dumps(r,ensure_ascii=False) for t in ('{%','{{','{#'))
                    for r in selected), 'unexpected template syntax')
        require(len(body.encode()) <= 100000, 'oversize digest')
    return len(expected)


def evaluate(root, now, sending=False):
    import weekly_digest as digest
    from audit_opportunity_quality import apply_catalog_holds
    folder = root / 'data'
    rows = json.loads((folder/'opportunities.json').read_text())['items']
    watch = json.loads((folder/'italy_catalog_watch.json').read_text())
    safe = apply_catalog_holds(rows, folder)
    selected = digest.eligible_items(safe, now)
    slug, body, _ = digest.build_personalized_digest(safe, now)
    count = verify(rows, watch, selected, body, now, sending)
    baseline = sum(bool(r.get('application_deadline_at')) for r in selected)
    return slug, body, dict(eligible=count, exact_only=baseline, date_only_gain=count-baseline,
                            held=sum(bool(r.get('hold')) for r in watch['records']))


if __name__ == '__main__':
    start = time.monotonic()
    now = datetime.now(ROME)
    root = Path(__file__).resolve().parent
    result = {'revision':os.getenv('GITHUB_SHA','local'), 'checked':now.isoformat(),
              'api_calls':0, 'decision':'FAIL'}
    try:
        _, _, metrics = evaluate(root,now)
        result.update(metrics)
        reviews = json.loads((root/'data/italy_official_page_reviews.json').read_text())
        result.update(fetch_summary(reviews))
        sample = follow_failures(reviews["pages"], fixed_reference(),
                                 datetime.fromisoformat("2026-12-29T04:43:22+01:00"), now)
        result["original_failures"] = sample
        repeated = repeated_excerpts(reviews["pages"])
        result["repeated_excerpt_candidates"] = len(repeated)
        candidates = repair_candidates(reviews["pages"], now)
        live = active_routes({r["url"]:r for r in reviews["pages"]}, candidates,
                             reviews.get("verified_routes", {}), now)
        result["verified_alternatives"] = len(live)
        from hashlib import sha256
        result["original_with_alternative"] = len({sha256(u.encode()).hexdigest() for u in live} & fixed_reference())
        result["broken_links_with_referrers"] = sum(bool(x["referrers"]) for x in candidates.values())
        result["alternate_directories"] = sum(bool(x["directory"]) for x in candidates.values())
        result["dated_article_candidates"] = sum("dated_article_candidate" in x for x in candidates.values())
        result['priority'] = 'check official conflicts' if metrics['held'] else 'check fetch errors'
        result['decision'] = 'PARTIAL' if (metrics['held'] or sample['remaining'] or repeated
                                            or result['unresolved_including_policy_outages']) else 'PASS'
    finally:
        result['seconds'] = round(time.monotonic()-start,3)
        output = json.dumps(result,sort_keys=True)
        print(output)
        if os.getenv('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
                print('## REA · catalog regression\n\n    '+output,file=f)
