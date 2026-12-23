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
        if (r['publication_status'] != 'published' or r.get('deadline_conflict')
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
        pages = reviews['pages']
        result['fetch_errors'] = sum(p.get('fetch_status')=='fetch_error' for p in pages)
        result['priority'] = 'check official conflicts' if metrics['held'] else 'check fetch errors'
        result['decision'] = 'PARTIAL' if metrics['held'] or result['fetch_errors'] else 'PASS'
    finally:
        result['seconds'] = round(time.monotonic()-start,3)
        output = json.dumps(result,sort_keys=True)
        print(output)
        if os.getenv('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
                print('## REA · catalog regression\n\n    '+output,file=f)
