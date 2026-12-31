"""Release, rollback and domain boundaries for OperaLab and timed language drills."""
import copy
import re
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import repertoire_study as study
from research.learning_segments import align_excerpt, practice, subtitles, validate


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.items = study.load("data/repertoire.json")["items"]
        self.data = study.load(".github/study/annotations.json")
        self.edition = self.data["editions"][0]

    def test_offline_review_uses_only_embedded_assets(self):
        with TemporaryDirectory() as folder:
            out = Path(folder) / "review.html"
            study.export_review(out, self.data, self.items)
            html = out.read_text(encoding="utf-8")
            self.assertEqual(html.count("function compareReviews("), 1)
            self.assertIn("Object.hasOwn(pages,path)", html)
            self.assertIn("const preview = true;", html)
            self.assertNotIn("fetch(", html)
            self.assertNotIn("/* REVIEW_", html)

    def test_lyric_anchor_cannot_be_claimed_twice_in_one_verse(self):
        rows = self.edition['phrases']
        rows[1]['at'] = [rows[0]['at'][0]]
        with self.assertRaisesRegex(ValueError, 'overlapping lyric anchors'):
            study.verify(self.items, self.data)
        rows[1]['verse'] = 3
        study.verify(self.items, self.data)

    def test_published_subset_is_reproducible(self):
        study.verify(self.items, self.data)
        self.assertEqual(study.release(self.data), study.load("data/study/index.json"))

    def test_unreviewed_translation_stays_out_even_if_valid(self):
        self.edition.pop("review", None)
        self.edition["experimental"] = "DRAFT"
        result = study.release(self.data)["editions"][0]
        self.assertFalse(result["phrases"] or result["terms"])
        self.assertNotIn("experimental", result)
        self.assertEqual(result["pages"], self.edition["pages"])

    def test_review_is_pinned_to_the_edition_terms_and_words(self):
        self.edition["review"] = dict(result="PASS", evidence="test only", reviewer="fixture",
                                      sha256=study.review_hash(self.edition, self.data))
        self.assertEqual(study.release(self.data)["editions"][0]["phrases"], self.edition["phrases"])
        self.data["terms"][self.edition["terms"][0]["term"]]["zh"] = "stale"
        with self.assertRaises(ValueError):
            study.release(self.data)

    def test_questions_block_pass_and_internal_notes_stay_private(self):
        e = self.edition
        e["questions"] = ["check an ambiguous spelling"]
        e["pages"][0]["private"] = "DRAFT"
        e["phrases"][0]["private"] = "DRAFT"
        self.data["private"] = "DRAFT"
        self.assertNotIn("DRAFT", str(study.release(self.data)))
        e["review"] = dict(result="PASS", evidence="test only", reviewer="fixture",
                           sha256=study.review_hash(e, self.data))
        with self.assertRaisesRegex(ValueError, "Resolve"):
            study.release(self.data)
        e["questions"].clear()
        e["review"]["sha256"] = study.review_hash(e, self.data)
        self.assertNotIn("DRAFT", str(study.release(self.data)))

    def test_holding_and_restoring_the_same_source_counts_only_one_score(self):
        edition = next(i for i in self.items if i.get("editionId") == "mutopia-435")
        # A real source can be temporarily withdrawn. Recreate only its identity
        # here so a hold in tomorrow's feed cannot break opportunity collection.
        external = dict(edition, composer=edition["composer"].split(" · ")[0],
                        scoreSha256=edition["sourceSha256"])
        public = study.release(self.data)
        before = study.daily_state([], public, self.data, [external], {})
        both = study.daily_state([edition], public, self.data, [external], before)
        self.assertEqual(both["localAndLibrary"], ["mutopia-435"])
        self.assertEqual(both["libraryOnly"], 0)
        self.assertEqual(both["additions"]["scores"], 0)
        self.assertEqual(both["additions"]["works"], 0)
        self.assertEqual(both["additions"]["pdfWorks"], 1)
        local = study.daily_state([edition], public, self.data, [], both)
        self.assertEqual(local["inventory"], both["inventory"])
        self.assertNotEqual(edition["sourceSha256"], edition["scoreSha256"])
        with patch.object(study, "load", return_value={"items": []}):
            study.verify(self.items, self.data)
        with patch.object(study, "load", return_value={"items": [external]}):
            study.verify(self.items, self.data)
            for key, wrong in (("sourceSha256","f"*64), ("composer","Wrong Composer")):
                with self.subTest(key=key), patch.dict(edition, {key:wrong}), self.assertRaises(ValueError):
                    study.verify(self.items, self.data)

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler unavailable")
    def test_elided_poetry_first_token_and_explicit_repetition(self):
        self.assertEqual(study.lyric_fragment("’Mid"), "mid")
        self.assertEqual(study.lyric_fragment("——"), "")
        home = next(e for e in self.data["editions"] if e["id"] == "mutopia-435")
        row = home["phrases"][0]
        with patch.dict(row, source="roam " + row["source"]), self.assertRaises(ValueError):
            study.check_positions(self.data)
        lullaby = next(e for e in self.data["editions"] if e["id"] == "mutopia-1037")
        for bad in ([], [1], [4], [3,3]):
            with patch.dict(lullaby["phrases"][1], repeatAt=bad), self.assertRaises(ValueError):
                study.check_positions(self.data)

    def test_reject_swapped_editions_missing_rights_and_wrong_singers(self):
        for field in ("lyrics", "composition", "edition", "digital", "translation", "arrangement"):
            altered = copy.deepcopy(self.data)
            del altered["editions"][0]["rights"][field]
            with self.assertRaises(ValueError):
                study.verify(self.items, altered)
        for key, wrong in (("file","data/scores/libiamo.pdf"), ("roles", ["另一角色"]),
                           ("sha256","bad"), ("credit",""), ("pages",self.edition["pages"][::-1])):
            altered = copy.deepcopy(self.data)
            altered["editions"][0][key] = wrong
            with self.subTest(key=key), self.assertRaises(ValueError):
                study.verify(self.items, altered)

    def test_incomplete_or_cross_volume_pages(self):
        volume = next(t for t in self.items if "volume" in t)["volume"]
        volume["sourcePages"][0] += 1
        with self.assertRaises(ValueError):
            study.verify(self.items, self.data)
        volume["sourcePages"] = None
        with self.assertRaises(ValueError):
            study.verify(self.items, self.data)

    def test_link_only_and_duplicate_pdfs_never_get_a_reader(self):
        item = next(t for t in self.items if not t.get("downloadUrl"))
        item["studyId"] = self.edition["id"]
        with self.assertRaises(ValueError):
            study.verify(self.items, self.data)
        item.pop("studyId")
        self.items.append(next(t for t in self.items if t.get("downloadUrl")))
        with self.assertRaises(ValueError):
            study.verify(self.items, self.data)

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler unavailable")
    def test_real_bbox_and_wrong_word(self):
        counts = study.check_positions(self.data)
        self.assertEqual(counts["mutopia-1001"], {"terms":7,"lyrics":18})
        self.assertEqual(counts["mutopia-1037"]["lyrics"], 10)
        self.edition["terms"][0]["at"][2] += 90
        with self.assertRaises(ValueError):
            study.check_positions(self.data)

    def test_record_only_delta_no_initial_growth_or_repeat(self):
        current = {"works":["A", "B"]}
        self.assertEqual(study.additions(current, {}), {"works":None})
        self.assertEqual(study.additions(current, current), {"works":0})
        self.assertEqual(study.additions(current, {"works":["B", "C"]}), {"works":1})

    def test_internal_suggestions_are_bounded_cached_and_never_approved(self):
        samples = [i for i in self.items if i.get("downloadUrl") and not i.get("studyId")][:2]
        words = [(1,10,5,"p"), (1,20,5,"cresc."), (1,30,5,"poco"), (1,40,5,"a"),
                 (1,50,5,"poco"), (1,60,5,"dolce"), (2,10,5,"f")]
        public = study.release(self.data)
        with patch.object(study, "positions", return_value=words) as extract:
            batch = study.term_candidates(samples, self.data, {}, limit=1)
            first, second = batch["files"].values()
            self.assertEqual(first["sample"], [["gradual",1,20,5], ["dolce",1,60,5]])
            self.assertEqual(second["status"], "queued")
            cached = {"termCandidates": batch}
            extract.assert_called_once()
            extract.reset_mock()
            extract.return_value = []
            again = study.term_candidates(samples, self.data, cached)
            extract.assert_called_once_with(samples[1]["downloadUrl"])
            self.assertEqual(again["files"][samples[1]["downloadUrl"]]["status"], "no_text")
            samples[0]["scoreSha256"] = "0"*64
            extract.side_effect = OSError("no reader")
            updated = study.term_candidates(samples, self.data, {"termCandidates": again})
            self.assertEqual(updated["files"][samples[0]["downloadUrl"]]["status"], "error")
            self.assertEqual(study.release(self.data), public)
            self.data["terms"]["gradual"]["original"] = "other"
            extract.reset_mock()
            study.term_candidates(samples, self.data, {"termCandidates": again})
            self.assertEqual(extract.call_count, 2)

    def test_open_question_blocks_edition_even_when_added_to_reader_later(self):
        e = self.edition
        self.data.setdefault("editionQuestions", {})[e["file"]] = {
            "sha256": e["sha256"], "source": e["source"], "question": "edition not confirmed"}
        e["review"] = dict(result="PASS", evidence="test only", reviewer="fixture",
                           sha256=study.review_hash(e, self.data))
        with self.assertRaisesRegex(ValueError, "Resolve"):
            study.release(self.data)
        self.data["editionQuestions"][e["file"]]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "another edition"):
            study.verify(self.items, self.data)

    def test_inventory_includes_verified_library_links_but_not_held_volumes(self):
        editions = study.load("data/vocal_scores.json")["items"]
        public = study.release(self.data)
        first = study.daily_state(self.items, public, self.data, editions, {})
        self.assertIsNone(first["additions"]["scores"])
        self.assertEqual(first["totals"]["volumes"],sum(e["scoreType"] == "opera" for e in editions))
        self.assertEqual(first["curatedCoverage"]["pdfWorks"][0],sum(bool(t.get("downloadUrl")) for t in self.items))
        second = study.daily_state(self.items, public, self.data, [], first)
        self.assertEqual(second["totals"]["volumes"],0)
        self.assertEqual(set(second["inactiveVolumes"]),set(self.data["volumes"]))
        self.assertEqual(second["additions"]["scores"],0)

    def test_discovery_cannot_follow_untrusted_catalogue_links(self):
        for entry in self.data["editions"] + list(self.data["volumes"].values()):
            entry["source"] = "https://archive.org.invalid/details/1001"
        with patch.object(study, "fetch") as fetch:
            self.assertEqual(set(study.links(self.data).values()), {"No approved adapter"})
            fetch.assert_not_called()

    def test_parallel_collection_stages_only_internal_state(self):
        text = (study.ROOT / ".github/workflows/daily-scrape-and-publish.yml").read_text()
        job = text.split("  repertoire-collection:")[1].split("  deploy:")[0]
        self.assertNotIn("needs: build",job)
        self.assertEqual(text.count("python collect_vocal_scores.py"), 1)
        self.assertEqual(text.count("python repertoire_study.py --daily"), 1)
        self.assertNotIn("collect_vocal_scores",job)
        self.assertIn("inputs.scores_only != true",job)
        self.assertEqual(set(re.findall(r"git add ([^;\s]+)", job)),
                         {"data/repertoire_candidates.json"})


class DrillTests(unittest.TestCase):
    SRT = "1\n00:00:00,650 --> 00:00:02,624\nCould you say that again?\n能请你再说一遍吗？"

    def test_recorded_english_lesson_matches_the_chorus_in_the_selected_edition(self):
        editions = study.load(".github/study/annotations.json")["editions"]
        song = next(e for e in editions if e["id"] == "mutopia-435")
        chorus = [r for r in song["phrases"] if r.get("section") == "副歌"]
        srt = (study.ROOT / ".github/study/home.srt").read_text(encoding="utf-8")
        timed = subtitles(srt, 36000)
        match = align_excerpt("There’s no place like home", page_rows=chorus, pages=len(song["pages"]),
                              timed_rows=timed, duration_ms=36000)
        self.assertEqual(match, {"pages":[1], "cues":[0,4,5]})
        self.assertEqual(chorus[match["pages"][0]]["at"][0], [2,878,386])
        self.assertEqual([timed[i]["span"] for i in match["cues"]], [[650,3092],[24650,27092],[33250,35692]])

    def test_page_and_time_match_complete_words_in_the_requested_section(self):
        page = dict(source="There's no place like home, Oh!", translation="还是家好", role="歌者", at=[[2,878,386]])
        cue = dict(source="There’s no place like home.", translation="还是家好", role="旁白", span=[500,2200])
        args = dict(page_rows=[page], pages=2, timed_rows=[cue, dict(cue,span=[2400,3700])], duration_ms=4000)
        self.assertEqual(align_excerpt("THERE’S no place", **args), {"pages":[0],"cues":[0,1]})
        for bad in ("hom", "like a home", "Oh", "..."):
            with self.assertRaises(ValueError):
                align_excerpt(bad, **args)
        cue["span"] = [True, 900]
        with self.assertRaises(ValueError):
            align_excerpt("home", **args)

    def test_bilingual_prompts_accept_time_or_page(self):
        timed = subtitles(self.SRT, 36000)
        page = dict(source="Guten Abend", translation="晚上好", role="歌者", at=[[1,403,186]])
        self.assertEqual(list(practice("英语",timed))[0][2], "0.650s–2.624s")
        self.assertIn("第 1 页", list(practice("音乐",validate([page],pages=1)))[0][2])
        for bad in ([2,1,1], [1,-1,0], [1,1000,1], [True,1,1]):
            with self.assertRaises(ValueError):
                validate([{**page,"at":[bad]}],pages=1)
        with self.assertRaises(ValueError):
            validate([{**page, "span":[0,2]}], duration_ms=36000)

    def test_overlap_out_of_range_and_incomplete_subtitles_fail(self):
        for text, duration in [(self.SRT, 2000), (self.SRT+"\n\n2"+self.SRT[1:],36000),
                               (self.SRT.rsplit("\n",1)[0],36000)]:
            with self.assertRaises(ValueError):
                subtitles(text,duration)


if __name__ == "__main__":
    unittest.main()
