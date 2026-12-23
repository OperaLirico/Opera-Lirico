"""Offline diagnostic only. Run from repository root with the frozen PDF manifest."""
from candidate import hints
import hashlib
import json
import subprocess
from extract_official_opportunity_pages import extract_pdf, classify_date_mentions
import time
from pathlib import Path

# File prefix, page (None for full document), field, minimal reference text.
CASES = [
    ('4-', 2, 'window', 'dal 21 marzo al 24 aprile 2026'),
    ('4-', 3, 'academic fee', 'versare € 100'),
    ('37-', None, 'reopening', 'dal 22 al 30 settembre'),
    ('44-bando', None, 'Erasmus table', 'supporto ufficio erasmus 2 200 ore/borsa € 12,50'),
    ('305-bando', None, 'original cutoff', '15 maggio 2025'),
    ('305-avviso', 1, 'extension', '25 maggio 2025'),
    ('306-', None, 'age', '18 compiuti e i 35 anni'),
    ('306-', None, 'selection fee', '€ 70,00'),
    ('306-', None, 'deadline', '23:59 di venerdì 7 agosto 2026'),
    ('307-', 2, 'deadline', '23.59 giovedi 10 dicembre 2026'),
]


def run():
    files = json.loads(Path('.github/audits/pdf-integrity-manifest.json').read_text())['files']
    cache = {}
    for n, (prefix, page, field, target) in enumerate(CASES, 1):
        row, = [f for f in files if Path(f['local_path']).name.startswith(prefix)]
        pdf = Path(row['local_path'])
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != row['sha256']:
            raise ValueError(f'Unreviewed PDF change: {pdf}')
        if pdf not in cache:
            start = time.monotonic()
            plain = subprocess.check_output(['pdftotext', '-layout', pdf, '-'], text=True, timeout=30)
            mid = time.monotonic()
            text, status = extract_pdf(pdf.read_bytes())
            cache[pdf] = (' '.join(plain.lower().split()), text, status,
                          mid-start, time.monotonic()-mid)
        plain, text, status, plain_s, existing_s = cache[pdf]
        yield dict(id=f'B{n:02}', url=row['source_url'], sha256=row['sha256'], page=page,
                   field=field, expected=target, plain=target in plain, status=status,
                   matched=target in text.lower(), plain_s=plain_s, existing_s=existing_s,
                   extra_hints=sorted(set(hints(text))),
                   detected_cutoffs=[d['date'] for d in classify_date_mentions(text)
                                     if d['role']=='application_deadline'])


if __name__ == '__main__':
    result = list(run())
    print(json.dumps(result, indent=2, ensure_ascii=False))
    raise SystemExit(int(any(not r['matched'] for r in result)))
