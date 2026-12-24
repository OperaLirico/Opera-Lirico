"""Cross-check full-length references and make sure no trial can release a translation."""
import copy
import shutil
import unittest
from unittest.mock import patch

import repertoire_study as study
from research.learning_segments import subtitles
from research.paired import compare


class PairedTests(unittest.TestCase):
    def test_decisions_are_fail_closed(self):
        def trial(new):
            return [(k, k, {1, 2}, {1}, new) for k in ("dev", "acceptance")]
        for candidate, decision in [({1, 2}, "PASS"), ({1}, "REJECTED"), ({2}, "FAIL"),
                                    ({1, 2, 3}, "PARTIAL")]:
            self.assertEqual(compare(trial(candidate))["decision"], decision)
        self.assertEqual(compare(trial({1, 2})[:1])["decision"], "BLOCKED")
        with self.assertRaises(ValueError):
            compare(trial({1, 2}) * 2)

    def test_webvtt_bilingual_millisecond_boundaries_and_errors(self):
        cue = "00:00:00.250 --> 00:00:01.501\nHello.\n你好。"
        data = "\ufeffWEBVTT\r\n\r\n" + cue
        self.assertEqual(subtitles(data, 1501)[0], dict(span=[250, 1501], role="双语字幕",
                                                        source="Hello.", translation="你好。"))
        for bad in (data+"\n\n"+cue, data.replace("Hello.", "<v Mia>Hello."),
                    data.replace("1.501", "1.502"), data.replace("1.501", "1.501 align:left"),
                    "WEBVTT", data.replace("你好。", "")):
            with self.assertRaises(ValueError):
                subtitles(bad, 1501)


class ScoreTrialTests(unittest.TestCase):
    def setUp(self):
        self.items = study.load("data/repertoire.json")["items"]
        self.draft = study.load(".github/study/annotations.json")

    def test_plain_letters_other_page_and_collisions_are_not_hints(self):
        token = (1, 200, 200, "p")
        for glyphs in ([], [(2, 200, 200, "p")], [(1, 200, 200, "f")], [token, token]):
            self.assertEqual(study.dynamics([token], glyphs, {"p": "p"}, 2), ([], []))
        self.assertEqual(study.dynamics([token,(1, 200, 200, "Andante")], [token], {"p":"p"}, 1),
                         ([], [["p",1,200,200]]))

    def test_extraction_failure_uses_control_then_retries_on_next_sweep(self):
        item = next(i for i in self.items if i.get("downloadUrl") and not i.get("studyId"))
        words = [(1,10,5,"dolce"), (1,20,5,"p")]
        with patch.object(study, "positions", return_value=words), patch.object(
                study, "music_glyphs", side_effect=[OSError(), words[1:]]) as extract:
            before = study.term_candidates([item], self.draft, {}, enable_short=True)
            entry = before["files"][item["downloadUrl"]]
            self.assertEqual(entry["fallback"], "OSError")
            self.assertEqual(entry["sample"], [["dolce", 1, 10, 5]])
            after = study.term_candidates([item], self.draft, {"termCandidates": before}, enable_short=True)
            self.assertEqual(after["files"][item["downloadUrl"]]["dynamics"], 1)
            study.term_candidates([item], self.draft, {"termCandidates": after}, enable_short=True)
            self.assertEqual(extract.call_count, 2)

    def test_blocked_comparison_cannot_inherit_new_matches(self):
        with patch.object(study, "term_trial", side_effect=FileNotFoundError()), patch.object(
                study, "term_candidates") as cache:
            result, _ = study.evaluate_hints([], self.draft, {})
            self.assertEqual(result["decision"], "BLOCKED")
            cache.assert_called_once_with([], self.draft, {}, enable_short=False)

    @unittest.skipUnless(all(shutil.which(x) for x in ("pdftotext", "pdffonts", "pdftohtml")), "Poppler unavailable")
    def test_pinned_pdf_reference_and_missing_mark(self):
        result = study.term_trial(self.draft)
        self.assertEqual(result["decision"], "PASS")
        for group in result["splits"].values():
            self.assertEqual(group["candidate"], group["labels"])
            self.assertGreater(group["candidate"], group["baseline"])
        missing = copy.deepcopy(self.draft)
        home = next(e for e in missing["editions"] if e["id"] == "mutopia-435")
        home["terms"] = [m for m in home["terms"] if m["at"] != [1,308,817]]
        self.assertEqual(study.term_trial(missing)["decision"], "PARTIAL")
        self.assertEqual(study.release(self.draft), study.load("data/study/index.json"))
