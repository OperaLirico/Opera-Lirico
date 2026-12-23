"""Read-only post-run verification using six organizer checks, no product imports."""
import html
import json
import sys
from pathlib import Path
from datetime import datetime
root=Path(sys.argv[1])
expected={
 'carlofelice-choir-mezzosoprani-2027':'2027-01-19T23:59:00+01:00',
 'carlofelice-choir-tenors-2027':'2027-01-28T23:59:00+01:00',
 'carlofelice-choir-soprani-contralti-2027':'2027-01-14T23:59:00+01:00',
 'operastudio-molise-falstaff-2027':'2027-02-28',
 'amigdala-xvi-opera-singing-online-2027':'2027-03-18',
 'music-fest-perugia-opera-gala-2027':'2027-05-30'}
rows={r['id']:r for r in json.loads((root/'data/opportunities.json').read_text())['items']}
for suffix in ['txt','html']:
 text=html.unescape((root/f'build/email-draft/preview.{suffix}').read_text())
 assert rows['spoleto-libere-audizioni-2027']['title'] not in text
 for key,value in expected.items():
    r=rows[key]
    assert (r.get('application_deadline_at') or r['application_deadline_date'])==value
    label=datetime.fromisoformat(value).strftime('%Y年%m月%d日 %H:%M' if 'T' in value else '%Y年%m月%d日（具体时间未注明')
    pos=text.index(r['title'])
    assert label in text[pos:pos+420], key
    assert r['announcement_url'] in text
 print(suffix,'6 source dates and titles verified, conflict excluded')
