"""Offline cross-checks. Hints never authorize automatic publication."""
import json
import sys
from pathlib import Path
from candidate import hints

rows = json.loads(Path(sys.argv[1]).read_text())
targets = {'B01':'2026-04-24','B05':'2025-05-15','B06':'2025-05-25',
           'B09':'2026-08-07','B10':'2026-12-10'}
assert len(rows)==10 and len(set(r['sha256'] for r in rows))==7
for r in rows:
    if r['id'] in targets:
        target = targets[r['id']]
        print(r['id'], target, target in r['detected_cutoffs'], target in r['extra_hints'])
        assert set(r['detected_cutoffs'] + r['extra_hints']) == {target}
for word in ['pagamento', 'esiti', 'graduatoria', 'repertorio', 'versamento', 'risultati']:
    text = f'Le domande di ammissione dovranno pervenire previa verifica {word} entro le ore 17:00 di martedì 2 marzo 2027.'
    assert not list(hints(text)), word
pages = json.loads(Path('data/italy_official_page_reviews.json').read_text())['pages']
texts = [p['content_excerpt'] for p in pages if p.get('content_excerpt')]
print('negative controls: 6, excerpts:', len(texts), 'with hints:',sum(bool(list(hints(t))) for t in texts))
