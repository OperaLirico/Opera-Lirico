import hashlib
from pathlib import Path
import unittest

from scripts.skill_docs import PINS, LIMIT, NoRedirect, documents


class SkillDocs(unittest.TestCase):
    def setUp(self):
        digest = hashlib.sha256(b'notes').hexdigest()
        self.pin = dict(repo="owner/project",commit="1"*40,license="MIT",
                        files={"LICENSE":digest,"skills/test/SKILL.md":digest})

    def test_documents_only(self):
        self.assertEqual(len(documents(self.pin,lambda _:b'notes')),2)
        for bad in [b'',b'changed',b'x'*(LIMIT+1)]:
            with self.assertRaises(ValueError):
                documents(self.pin,lambda _:bad)
        with self.assertRaises(ValueError):
            NoRedirect().redirect_request(None)

    def test_paths_revisions_scripts_and_unlicensed_files_fail(self):
        for path in ['../SKILL.md','/SKILL.md','cmd.sh','a%2fb.md','payload.py']:
            with self.assertRaises(ValueError):
                documents({**self.pin,'files':{**self.pin['files'],path:'x'}},lambda _:b'notes')
        for change in [dict(repo='other/../repo'),dict(commit='main'),dict(license='unknown')]:
            with self.assertRaises(ValueError):
                documents({**self.pin,**change},lambda _:b'notes')

    def test_registered_shims(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(set(PINS),{f.parent.name for f in (root/'skills').glob('*/sync.sh')})
        for key,pin in PINS.items():
            self.assertRegex(pin['commit'],r'^[a-f0-9]{40}$')
            self.assertIn("LICENSE",pin["files"])
            script=(root/'skills'/key/'sync.sh').read_text()
            self.assertIn('exec python3 -I "$HERE/../../scripts/skill_docs.py" '+key,script)
            self.assertNotRegex(script,r'\b(?:curl|tar|rm|wget|eval)\b')
        license_hash=hashlib.sha256((root/'skills/taste-skill/LICENSE').read_bytes()).hexdigest()
        self.assertEqual(license_hash,PINS['taste-skill']['files']['LICENSE'])
