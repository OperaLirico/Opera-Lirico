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


def verify_recovery(previous, merged, incoming, scheduled, receipts):
    """Independently reconcile the before/after ledger, before any file is written."""
    from urllib.parse import urlsplit
    import re
    current = {row["url"]: row for row in merged}
    observed = {row["url"]: row for row in incoming}
    require(len(current) == len(merged) and len(observed) == len(incoming), "duplicate page observation")
    require(scheduled <= observed.keys(), "missing scheduled recheck")
    recovered = []
    failed = []
    for url in sorted(scheduled):
        old = previous[url]
        new = current[url]
        seen = observed[url]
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
        require(new.get("final_url") in {url, old.get("final_url")}
                and urlsplit(new["final_url"]).netloc == urlsplit(url).netloc
                and urlsplit(new["final_url"]).scheme == "https", "unverified recovery target")
        digest = seen.get("content_sha256", "")
        require(receipts.get(url) == (new["final_url"], digest)
                and re.fullmatch(r"[a-f0-9]{64}", digest) and new.get("content_sha256") == digest
                and seen.get("extraction_status") == "html" and seen.get("title")
                and new.get("content_excerpt") == seen.get("content_excerpt", "")[:700]
                and len(new.get("content_excerpt", "").strip()) >= 70
                and new.get("extracted_at") == new["last_seen_at"]
                and "fetch_error" not in new and "consecutive_failures" not in new,
                "incomplete recovery evidence")
        recovered.append({"url": url, "before": old["fetch_error"], "sha256": digest})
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


def fetch_summary(reviews):
    """Keep incident stock, latest batch and access limits on separate denominators."""
    from collections import Counter
    pages = reviews["pages"]
    outstanding = open_failures(pages)
    text_pending = {p["url"] for p in pages if p.get("fetch_status") == "text_pending"}
    challenges = {p["url"] for p in pages if p.get("challenge_pending")}
    errors = [p for p in pages if p.get("fetch_status") == "fetch_error"]
    run = next(iter(reviews.get("runs", [])), {})
    by_cause = Counter((p.get("fetch_error") or "unknown").split(":")[0] for p in errors)
    return dict(fetch_errors=len(errors), unresolved_reads=len(outstanding),
                unresolved_in_policy_queue=len(outstanding)-len(errors),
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
        result['priority'] = 'check official conflicts' if metrics['held'] else 'check fetch errors'
        result['decision'] = 'PARTIAL' if metrics['held'] or result['unresolved_including_challenges'] else 'PASS'
    finally:
        result['seconds'] = round(time.monotonic()-start,3)
        output = json.dumps(result,sort_keys=True)
        print(output)
        if os.getenv('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
                print('## REA · catalog regression\n\n    '+output,file=f)
