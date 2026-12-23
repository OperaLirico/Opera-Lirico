"""Frozen regression replay, separate from the rolling data suite. No network."""
import hashlib
import html
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import weekly_digest as digest

# Independent of current publication flags. Only for 9ecff524, 22 December 2026.
OPEN = """spoleto-81st-international-singing-competition-2027
agora-lyric-world-competition-2027
gaetano-zinetti-opera-singing-competition-2027
umberto-borso-international-opera-singing-prize-2027
amigdala-xvi-opera-singing-online-2027
carlofelice-choir-mezzosoprani-2027
carlofelice-choir-tenors-2027
carlofelice-choir-soprani-contralti-2027
music-fest-perugia-opera-gala-2027
seghizzi-24-canto-cameristico-2027
operastudio-molise-falstaff-2027
auto-official-opportunity-fc97a824ad718ffc""".split()
EXCLUDE = """spoleto-libere-audizioni-2027
aslico-2027-78th-young-singers
carlofelice-academy-2027
teatro-massimo-2-contralti-2026
georg-solti-bel-canto-course-2027
auto-official-opportunity-326fe9308c6fd210
auto-official-opportunity-567aef4ab5781b93
auto-official-opportunity-83c103f52bba69d6""".split()


def replay(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != 'ee26b0909c56629f4f9012f790b8fc62fd2433c796f9a1dfc3e7999106dc487c':
        raise ValueError('Use data/opportunities.json from 9ecff524, not live data')
    items = digest.load_items(path)
    rows = {x['id']: x for x in items}
    now = datetime.fromisoformat('2026-12-22T20:00:00+01:00')
    ids = [x['id'] for x in digest.eligible_items(items, now)]
    panels = [s for fn in (digest.build_digest, digest.build_personalized_digest)
              for s in fn(items, now)[1:]]
    if len(set(ids)) != len(ids) or set(ids) - set(OPEN + EXCLUDE):
        raise ValueError('Duplicate or unclassified selection')
    for n, key in enumerate(OPEN + EXCLUDE, 1):
        row = rows[key]
        rendered = [row['title'] in html.unescape(s) for s in panels]
        expected = key in OPEN
        yield dict(id=f'A{n:02}', record=key, source=row['announcement_url'],
                   expected=expected, observed=key in ids, rendered=rendered,
                   ok=(key in ids)==expected and all(x==expected for x in rendered))
    for n, (idx, stamp, expected) in enumerate([
        (4, '2027-01-09T22:59:59Z', True), (4, '2027-01-09T23:00:00Z', False),
        (6, '2027-01-19T22:58:59Z', True), (6, '2027-01-19T23:59:01+01:00', False),
        (10, '2027-04-20T21:59:59Z', True), (10, '2027-04-20T22:00:00Z', False),
        (9, '2026-12-31T23:01:00Z', True), (11, '2027-02-28T23:00:00Z', False),
        (2, '2027-02-01T04:00:00+08:00', True), (2, '2027-02-01T07:00:00+08:00', False),
    ], 1):
        row = rows[OPEN[idx-1]]
        actual = bool(digest.eligible_items([row], datetime.fromisoformat(stamp)))
        yield dict(id=f'D{n:02}', record=row['id'], source=row['announcement_url'],
                   at=stamp, expected=expected, observed=actual, ok=expected==actual)


if __name__ == '__main__':
    results = list(replay(Path(sys.argv[1] if len(sys.argv)>1 else 'data/opportunities.json')))
    print(json.dumps(results, indent=2))
    sys.exit(int(not all(r['ok'] for r in results)))
