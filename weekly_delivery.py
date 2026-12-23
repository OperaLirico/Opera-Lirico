"""One scheduled attempt per Monday. No sends on local, manual, or retried runs."""
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import uuid

import weekly_digest as digest
from rea_weekly_check import ROME, evaluate, require


def collection(api, path):
    url = digest.API_ROOT + '/' + path
    seen = set()
    rows = []
    while url:
        require(url not in seen and len(seen)<50, 'incomplete pagination')
        require(url.split('?')[0] == digest.API_ROOT + '/' + path, 'wrong collection')
        seen.add(url)
        result = api('GET', url)
        require(isinstance(result['results'], list), 'bad provider response')
        rows.extend(result['results'])
        url = result['next']
        if url:
            url = urllib.parse.urljoin(digest.API_ROOT+'/',url)
    require(result['count']==len(rows), 'incomplete provider results')
    return rows


def audience(api, limit):
    # This project has a single newsletter. Never send to a mixed audience.
    ids = set()
    for row in collection(api,'subscribers'):
        if row['type'] in ('unactivated','unsubscribed','removed','spammy','undeliverable'):
            continue
        meta = row.get('metadata') or {}
        require(row['type']=='regular' and meta.get('consent') is True
                and meta.get('source')=='site:newsletter-form', 'unknown or unconfirmed audience')
        require(row['id'] and row['id'] not in ids, 'ambiguous audience')
        ids.add(row['id'])
    require(0 < len(ids) <= limit <= 100, 'empty audience or quota exceeded')
    return ids


def available(api, slug, now):
    for message in collection(api,'emails'):
        status = message['status']
        if message.get('slug') in (slug, slug.removesuffix('-voiced')):
            if status=='sent':
                return False
            raise ValueError('existing edition requires review')
        require(status in ('sent','draft'), 'unresolved or scheduled delivery')
        if status=='sent':
            sent = dt.datetime.fromisoformat(message['publish_date'])
            require(now-sent >= dt.timedelta(hours=24), 'another broadcast within 24 hours')
    return True


def deliver(api, root, now, limit):
    require(now.astimezone(ROME).weekday()==0, 'not Monday')
    require(not any(r.get('deadline_conflict') and r.get('publication_status')=='published'
                    for r in digest.load_items(root/'data/opportunities.json')),
            'published deadline conflict; draft only')
    slug, body, _ = evaluate(root,now,sending=True)
    if not available(api,slug,now):
        return 'Already sent; no further action.'
    ids = audience(api,limit)
    payload = dict(subject=digest.subject_line(now), slug=slug, status='draft',
                   archival_mode='disabled', body=body)
    created = api('POST',digest.API_ROOT+'/emails',payload)
    key = created['id']
    require(re.fullmatch(r'em_[a-zA-Z0-9]+',key) and created['status']=='draft','unexpected draft state')
    url = digest.API_ROOT+'/emails/'+key
    draft = api('GET',url)
    require(draft.get('id')==key and all(draft.get(k)==v for k,v in payload.items()),
            'draft content changed')
    require(draft.get("should_trigger_pay_per_email_billing") is False, "billing unknown or payable")
    require(not draft.get('attachments') and not draft.get('filters',{}).get('filters')
            and not draft.get('filters',{}).get('groups'), 'unapproved draft settings')
    require(audience(api,limit)==ids, 'audience changed')
    result = api('POST',url+'/publish',{})
    require(result.get('id')==key and result.get('status') in ('about_to_send','in_flight','sent'),
            'unknown send status; do not retry')
    return 'Buttondown status: '+result['status']


def main():
    env = os.environ
    require(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_EVENT_NAME')=='schedule'
            and env.get('GITHUB_REPOSITORY')=='OperaLirico/Opera-Lirico'
            and env.get('GITHUB_REF')=='refs/heads/main' and env.get('GITHUB_RUN_ATTEMPT')=='1'
            and env.get('NEWSLETTER_SEND_ENABLED')=='true', 'delivery disabled')
    key = env['BUTTONDOWN_API_KEY']
    require(key.strip(),'missing provider key')
    now = dt.datetime.now(ROME)
    def api(method,url,payload=None):
        token = str(uuid.uuid5(uuid.NAMESPACE_URL, url+"#opera-lirico-"+now.date().isoformat())) if method=='POST' else None
        return digest._api_request(method,url,key,payload,token)
    print(deliver(api,digest.ROOT,now,min(int(env['NEWSLETTER_MAX_RECIPIENTS']),100)))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Never log subscriber details, provider bodies or tokens.
        reason = str(exc) if type(exc) is ValueError and str(exc) in (
            'published deadline conflict; draft only','delivery disabled','empty audience or quota exceeded',
            'another broadcast within 24 hours','existing edition requires review','stale catalog watch',
            'unknown or unconfirmed audience','stale verification','missing watch or unresolved issue') else type(exc).__name__
        sys.exit('Delivery blocked or unconfirmed: '+reason+'. Check provider state before any manual action.')
