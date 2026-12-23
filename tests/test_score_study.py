"""Edition-specific release checks. No external fetch or renderer required by CI."""
import hashlib
import json
from pathlib import Path
import re
import unittest

from lxml import html

from collect_vocal_scores import inspect_pdf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'study/lagrima'
SOURCE = '953e5c0d83b4977175401c4193267a2990ce1cdde6af07a9d72c668031659f73'
ART = json.loads((ROOT / 'tests/lagrima-reviewed.json').read_text())
CORE = json.loads((ROOT / 'data/repertoire.json').read_text())['items']
LIBRARY = json.loads((ROOT / 'data/vocal_scores.json').read_text())['items']


class ScoreStudy(unittest.TestCase):
    def test_source_and_derivative(self):
        item = next(i for i in CORE if i['title'] == 'Una furtiva lagrima')
        self.assertIn('偷洒一滴泪', item['aliases'])
        self.assertEqual(item['score']['rights_status'], 'public_domain_verified')
        self.assertEqual(item['score']['publication_year'], 1874)
        self.assertEqual(hashlib.sha256((ROOT / item['downloadUrl']).read_bytes()).hexdigest(), SOURCE)
        self.assertEqual(item['scoreSha256'], SOURCE)
        for filename, digest in ART.items():
            self.assertEqual(hashlib.sha256((OUT / filename).read_bytes()).hexdigest(), digest, filename)
        pdf = (OUT / 'opera-lab-lagrima.pdf').read_bytes()
        self.assertTrue(pdf.startswith(b'%PDF-') and pdf.rstrip().endswith(b'%%EOF'))
        objects = re.sub(rb'\bstream\r?\n.*?\bendstream\b', b'', pdf, flags=re.S)
        self.assertEqual(len(re.findall(rb'/Type\s*/Page\b', objects)), 1)
        self.assertNotRegex(objects, rb'/(?:JavaScript|JS|AA|OpenAction|Launch|EmbeddedFile|URI|RichMedia|AcroForm)\b')

    def test_cross_page_lyric(self):
        doc = html.fromstring((OUT / 'index.html').read_text(encoding='utf-8'))
        self.assertEqual(doc.xpath('//@data-cue'), ['tempo','soft','grow','ease','tear','eyes'])
        self.assertEqual(doc.xpath('//@data-mark'), ['tempo','soft','grow','ease','tear','eyes','eyes'])
        self.assertEqual(doc.xpath('//*[@data-mark="eyes"]/../img/@src'), ['s4.png','s5.png'])
        self.assertEqual(doc.xpath('//*[@class="phrases"]//i/text()'), ['Una furtiva lagrima','negli occhi suoi spuntò.'])
        self.assertEqual(doc.xpath('//script/@src'), ['study.js'])
        self.assertEqual(len(doc.xpath('//img[@alt]')), 5)

    def test_in_volume_entries_are_bound_to_the_volume(self):
        for edition in LIBRARY:
            for cue in edition.get('vocalEntries', []):
                self.assertEqual(edition['scoreType'], 'opera')
                self.assertEqual(cue['editionSha256'],edition['scoreSha256'])
                self.assertTrue(0 < cue['startPage'] <= edition['scorePages'])
                self.assertTrue(cue['title'] and cue['aliases'][0])
                self.assertFalse('downloadUrl' in cue or 'score' in cue)

    def test_reject_active_pdf_dictionary(self):
        for name in [b'AA', b'SubmitForm', b'ImportData', b'GoToR']:
            with self.assertRaisesRegex(ValueError, 'active content'):
                inspect_pdf(b'%PDF-1.6\n<< /' + name + b' 2 0 R >>\n%%EOF','aria')
