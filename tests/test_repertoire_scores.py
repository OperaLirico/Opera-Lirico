"""Check the published single-aria PDFs and the source attached to each one."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
ITEMS = json.loads((ROOT / "data/repertoire.json").read_text(encoding="utf-8"))["items"]
SCHEMA = json.loads((ROOT / "data/repertoire-score.schema.json").read_text(encoding="utf-8"))
BASE = "https://operalirico.github.io/Opera-Lirico/"


class RepertoireScores(unittest.TestCase):
    def test_reviewed_editions_and_external_only_links(self):
        for item in ITEMS:
            with self.subTest(title=item["title"]):
                score = item.get("score")
                if not score:
                    self.assertFalse(item.get("downloadUrl"))
                    continue
                self.assertFalse(set(SCHEMA["required"]) - score.keys())
                self.assertFalse(score.keys() - SCHEMA["properties"].keys())
                for key in ("format", "rights_status", "access_mode"):
                    self.assertIn(score[key], SCHEMA["properties"][key]["enum"])
                for key in ("source_name", "edition_title", "attribution", "rights_basis"):
                    self.assertTrue(score[key].strip())
                self.assertIsNotNone(datetime.fromisoformat(score["rights_checked_at"]).tzinfo)
                for url in (score["source_url"], score.get("file_url")):
                    if url:
                        parts = urlsplit(url)
                        self.assertEqual(parts.scheme, "https")
                        self.assertTrue(parts.hostname)
                        self.assertIsNone(parts.username)
                if score["rights_status"] == "link_only":
                    self.assertEqual(score["access_mode"], "external_link")
                    self.assertFalse(item.get("downloadUrl"))
                    self.assertFalse((score.get("file_url") or "").startswith(BASE))
                    self.assertEqual(bool(score.get("file_url")), score["format"] == "pdf")
                elif item.get("downloadUrl"):
                    self.assertEqual(score["rights_status"], "public_domain_verified")
                    self.assertTrue(score["territories"])
                    self.assertEqual(score["format"], "pdf")
                    self.assertEqual(score["file_url"], BASE + item["downloadUrl"])

    def test_score_files_match_the_reviewed_pages(self):
        paths = set()
        for item in ITEMS:
            name = item.get("downloadUrl")
            if not name:
                continue
            with self.subTest(title=item["title"]):
                self.assertRegex(name, r"^data/scores/[a-z0-9-]+\.pdf$")
                self.assertNotIn(name, paths)
                paths.add(name)
                content = (ROOT / name).read_bytes()
                self.assertTrue(content.startswith(b"%PDF-"))
                self.assertTrue(content.rstrip().endswith(b"%%EOF"))
                self.assertEqual(hashlib.sha256(content).hexdigest(), item["scoreSha256"])
                # Our exports keep page dictionaries outside compressed streams.
                objects = re.sub(rb"\bstream\r?\n.*?\bendstream\b", b"", content, flags=re.S)
                self.assertGreater(item["scorePages"], 0)
                self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", objects)), item["scorePages"])
                self.assertIsNone(re.search(rb"/(?:JavaScript|JS|AA|OpenAction|Launch|EmbeddedFile|RichMedia|AcroForm)\b", objects))
        self.assertIn("data/scores/la-donna-e-mobile.pdf", paths)
        self.assertEqual(paths, {p.relative_to(ROOT).as_posix() for p in (ROOT / "data/scores").glob("*.pdf")})
