"""Read-only REA experiment. Compare date cues on identical public excerpts."""
import hashlib
import json
import os
import time
from pathlib import Path
from candidate import hints
from extract_official_opportunity_pages import classify_date_mentions

# Reviewed historical deadline clauses and independent exclusions.
PROBES = [
    ('Il termine di presentazione della domanda è stato prorogato a Domenica 25 Maggio 2025.', '2025-05-25'),
    ('Le domande di ammissione dovranno pervenire tramite il portale entro le ore 23:59 di venerdì 7 agosto 2026.', '2026-08-07'),
    ('Il modulo per la domanda di ammissione è scaricabile al seguente link. Compilato entro e non oltre le ore 23.59 giovedi 10 dicembre 2026.', '2026-12-10'),
]


def run(pages):
    probes = 0
    for phrase, target in PROBES:
        if set(hints(phrase)) != {target}:
            raise ValueError('deadline regression')
        probes += 1
    for cue in ('pagamento','esiti','graduatoria','repertorio','versamento','risultati'):
        sentence = f'Le domande di ammissione dovranno pervenire con {cue} entro le ore 17:00 di martedì 2 marzo 2027.'
        if list(hints(sentence)):
            raise ValueError('non-application date regression')
    tested, new, sample = 0, 0, []
    fingerprint = hashlib.sha256()
    for row in pages:
        text = row.get('content_excerpt')
        if not text or row.get('fetch_status') != 'ok':
            continue
        tested += 1
        fingerprint.update(json.dumps([row['url'],text],ensure_ascii=False).encode())
        candidate = set(hints(text))
        if not candidate:
            continue
        baseline = {x['date'] for x in classify_date_mentions(text)
                    if x['role']=='application_deadline'}
        if candidate - baseline:
            new += 1
            if len(sample)<5:
                sample.append(hashlib.sha256(row['url'].encode()).hexdigest()[:16])
    if not tested:
        raise ValueError('No usable evidence')
    return dict(decision='PARTIAL' if new else 'BLOCKED', reviewed_clauses=probes,
                negatives=6, excerpts=tested, input_hash=fingerprint.hexdigest(),
                new_unverified=new, review_url_hashes=sample, production_write=False,
                next_step='verify differences at organizer' if new else 'obtain independent examples')


if __name__ == '__main__':
    start=time.monotonic()
    report=run(json.loads(Path('data/italy_official_page_reviews.json').read_text())['pages'])
    report.update(revision=os.getenv('GITHUB_SHA','local'),seconds=round(time.monotonic()-start,3))
    message=json.dumps(report,sort_keys=True)
    print(message)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
            print('## REA · PDF candidate vs baseline\n\n    '+message,file=f)
