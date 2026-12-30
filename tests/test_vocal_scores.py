"""No network in CI. Test promotion, repeat runs, changes of edition and source failures."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.request import Request

import collect_vocal_scores as scores


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


CORE = read(scores.ROOT / "data/repertoire.json")["items"]
RAW = read(scores.ROOT / "data/repertoire_archive.json")["items"]
EDITIONS = read(scores.CATALOG)["items"]
DAY = "2026-12-22"


class VocalScoreTests(unittest.TestCase):
    def test_external_edition_contract(self):
        keys = set()
        files = set()
        for item in EDITIONS:
            with self.subTest(key=item["editionId"]):
                score = item["score"]
                self.assertNotIn(item["editionId"], keys)
                self.assertNotIn(score["file_url"], files)
                keys.add(item["editionId"])
                files.add(score["file_url"])
                self.assertEqual(score["rights_status"], "link_only")
                self.assertTrue(scores.permitted(score["source_url"]))
                self.assertTrue(scores.edition_url(score["file_url"]))
                for field in ("rights_basis", "rights_checked_at", "attribution", "edition_title", "source_name"):
                    self.assertTrue(score[field].strip())
                self.assertFalse(item.get("downloadUrl"))
                self.assertIn(item["scoreType"], scores.GENRES)
                self.assertRegex(item["scoreSha256"], r"^[a-f0-9]{64}$")
                self.assertGreaterEqual(item["scorePages"], 100 if item["scoreType"] == "opera" else 1)
                self.assertTrue(item["scoreOnly"])
                if item.get("archiveSource"):
                    self.assertTrue(any(x["textSource"] == item["archiveSource"] and
                                        x["title"] == item["title"] and x["composer"] == item["composer"] for x in RAW))

    def test_coverage_counts_unique_archive_records_and_keeps_scene_links_separate(self):
        archive = list(scores.archive_items(CORE, RAW))
        report = scores.coverage(archive, [], EDITIONS)
        self.assertEqual(len(archive), report["total"])
        self.assertEqual(report["total"], len(report["edition"])+len(report["related_opera"])+report["unresolved"])
        self.assertNotIn("La traviata · Atto I · Scena I", report["edition"])
        self.assertLess(len(archive), len(RAW))

    def test_redirect_must_still_serve_the_same_file_through_proxy(self):
        req = Request("https://archive.org/download/example/example.pdf")
        req.set_proxy("proxy:8080", "https")
        redirect = scores.LibraryRedirect()
        target = "https://ia801234.us.archive.org/21/items/example/example.pdf"
        self.assertEqual(redirect.redirect_request(req, None, 302, "", {}, target).full_url, target)
        for url in (target.replace("example.pdf", "other.pdf"), target.replace("us.archive.org", "us.archive.org.evil"),
                    "http://127.0.0.1/admin", "https://archive.org.evil/a.pdf"):
            with self.assertRaises(ValueError):
                redirect.redirect_request(req, None, 302, "", {}, url)
        for url in ("http://archive.org/download/x/test.pdf", "https://archive.org/download/../x.pdf",
                    "https://archive.org/metadata/file.pdf", "https://user@archive.org/download/x/a.pdf"):
            self.assertFalse(scores.edition_url(url))

    def test_truncated_active_and_substituted_files_fail_closed(self):
        for bad in (b"<html>file missing", b"%PDF-1.6\ntruncated", b"%PDF-1.6\n/JavaScript /JS (x)\n%%EOF"):
            with self.assertRaises(ValueError):
                scores.inspect_pdf(bad, "song")
        with self.assertRaisesRegex(ValueError, "checksum"):
            scores.inspect_pdf(b"%PDF-1.6\n%%EOF", "song", {"size": 880, "sha1": "a"*40})
        self.assertFalse(scores.staff_page(b"P5\n32 40\n255\n"+bytes([255])*1280))

    def test_song_selection_instrumental_and_libretto_are_not_whole_opera(self):
        row = dict(identifier="testopera", creator="Verdi, Giuseppe, 1813-1901", year=1902,
                   collection=["facultyofmusic"], title="Rigoletto : opera in three acts",
                   subject="Operas -- Vocal scores with piano")
        self.assertEqual(scores.library_fields(row, "opera")[:2], ("Rigoletto", "Giuseppe Verdi"))
        for change in (dict(title="Rigoletto, Act I"), dict(title="Rigoletto : opera in three acts (libretto)"),
                       dict(subject="Operas -- Excerpts -- Vocal scores with piano"),
                       dict(subject="Piano music, Arranged"), dict(year=1990), dict(collection=["opensource"])):
            with self.assertRaises(ValueError):
                scores.library_fields({**row, **change}, "opera")
        song = {**row, "title": "Ein Ton", "subject": "Songs with piano"}
        self.assertEqual(scores.library_fields(song, "song")[0], "Ein Ton")

    def test_ocr_evidence_and_last_page_are_both_required(self):
        row = dict(identifier="testopera", creator="Verdi, Giuseppe", year=1902,
                   collection=["facultyofmusic"], title="Rigoletto : opera in three acts",
                   subject="Operas -- Vocal scores with piano")
        metadata = {"metadata": row, "files": [{"name": "testopera.pdf", "format": "Text PDF", "size": 10}]}
        def fetch(url, *args):
            return json.dumps(metadata).encode() if "/metadata/" in url else b"mock"
        with patch.object(scores, "inspect_pdf") as inspect:
            for ocr in [(250,"Rigoletto by Donizetti","Fine"),(250,"Rigoletto Verdi","Act II")]:
                inspect.return_value = ocr
                with self.assertRaises(ValueError):
                    scores.verify_library(row, "opera", fetch, DAY)
            inspect.return_value = (250,"Rigoletto Verdi","Fine")
            entry, _ = scores.verify_library(row, "opera", fetch, DAY)
            self.assertEqual(entry["scoreType"], "opera")

    def test_matching_archive_title_alone_cannot_bind_a_score(self):
        row = dict(title="Elegie", composer="Henri Duparc", textSource="example",
                   text="Singing under the trees in the garden tonight")
        edition = dict(title="Élégie", composer="Henri Duparc", scoreType="song")
        with self.assertRaises(ValueError):
            scores.bind_archive(edition, [row], "A different poem")
        scores.bind_archive(edition, [row], row["text"])
        self.assertEqual(edition["archiveSource"], "example")

    def test_changed_pdf_is_held_and_temporary_failure_recovers(self):
        item = copy.deepcopy(EDITIONS[0])
        body = b"%PDF-1.6\nexample\n%%EOF"
        item.update(checked="2020-01-01", scoreSha256=hashlib.sha256(body).hexdigest())
        state = {"failures": {}}
        active = [item]
        def offline(*args):
            raise OSError("timeout")
        for day in ("2026-12-01", "2026-12-02"):
            scores.audit_existing(active, offline, day, state)
            self.assertEqual(len(active), 1)
        scores.audit_existing(active, offline, "2026-12-03", state)
        self.assertFalse(active)
        scores.audit_existing(active, lambda *args: body, "2026-12-10", state)
        self.assertEqual(active, [item])
        scores.audit_existing(active, lambda *args: b"%PDF-1.6\nreplacement\n%%EOF", "2026-12-28", state)
        self.assertFalse(active)
        self.assertEqual(state["held"][item["editionId"]]["reason"], "changed")

    def test_priority_titles_share_one_archive_query(self):
        from urllib.parse import parse_qs, urlsplit
        seen = []
        def empty(url,*args):
            if "advancedsearch" in url:
                seen.append(parse_qs(urlsplit(url).query)["q"][0])
                return b'{"response":{"docs":[],"numFound":0}}'
            raise OSError()
        scores.discover(empty,{},[{"title":"Another Song","composer":"Other Author"}],CORE)
        together = [query for query in seen if "nessun dorma" in query]
        self.assertEqual(len(together),1)
        self.assertIn('creator:"puccini"',together[0])
        self.assertIn('title:"another song"',together[0])
        self.assertNotIn('la donna',together[0])

    def test_title_match_requires_a_musical_subject(self):
        paper = dict(title="Nessun Dorma", identifier="pubmed-PMC3010078", subject="Research article")
        self.assertIsNone(scores.score_subject(paper))
        self.assertEqual(scores.score_subject(dict(paper,subject="Songs with piano")), "song")
        self.assertEqual(scores.score_subject(dict(paper,subject="Operas -- Excerpts -- Vocal scores")), "aria")

    def test_restricted_score_never_requested(self):
        fetch = scores.Fetch()
        with patch.object(scores, "check_url", return_value={"allowed":False, "status":"robots_disallowed"}), \
                patch.object(fetch, "open") as opener:
            with self.assertRaisesRegex(ValueError, "robots_disallowed"):
                fetch("https://archive.org/details/example")
            opener.assert_not_called()

    def test_two_days_duplicate_and_outage(self):
        state, current = {}, []
        song = copy.deepcopy(next(i for i in EDITIONS if i["editionId"].startswith("mutopia-")))
        song["checked"] = DAY
        row = (song["editionId"], "Title", "Composer", song["score"]["file_url"])
        with patch.object(scores, "discover", return_value=([], [row], {})) as discover, \
             patch.object(scores, "verify_mutopia", return_value=(song, "text")) as verify:
            for day in (DAY, DAY, "2026-12-23"):
                scores.daily([], [], current, state, None, day)
            self.assertEqual(len(current), 1)
            self.assertEqual(discover.call_count, 2)
            self.assertEqual(verify.call_count, 1)
        with patch.object(scores, "discover", return_value=([], [], {"error": "down"})):
            with self.assertRaises(ValueError):
                scores.daily([], [], current, state, None, "2026-12-24")
        self.assertEqual(current, [song])
        self.assertEqual(state["run"], "2026-12-23")


if __name__ == "__main__":
    unittest.main()


class PianoReferenceTests(unittest.TestCase):
    def test_metadata_only_and_restricted_holdings(self):
        row=dict(identifier="31761034234963",collection=["facultyofmusic"],creator="Chopin, Frédéric, 1810-1849",
                 title="Deuxième scherzo : op. 31",year=1900,subject="Piano music",publisher="H. Litolff")
        def fetch(url):
            self.assertEqual(url,"https://archive.org/metadata/"+row["identifier"])
            return json.dumps({"metadata":row})
        result=scores.piano_reference(row,fetch,DAY)
        self.assertEqual(result["score"]["rights_status"],"link_only")
        self.assertNotIn("file_url",result["score"])
        for bad in ({"year":1950},{"access-restricted-item":"true"},{"subject":["Piano music","Violin"]}):
            with self.assertRaises(ValueError):
                scores.piano_reference({**row,**bad},lambda url:json.dumps({"metadata":{**row,**bad}}),DAY)
