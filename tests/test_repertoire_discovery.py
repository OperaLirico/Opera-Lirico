"""Cross-check a scanned reading against a previously published handout and IIIF identity."""
import unittest
from unittest.mock import patch
import json
import shutil

from research.iiif import manifest_url, summary, rotate, PUBLIC_MARK
import repertoire_study as study


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.book = study.load(".github/study/annotations.json")
        self.scan = next(e for e in self.book["editions"] if "scanAnchors" in e)

    def test_existing_handout_does_not_publish_draft(self):
        e = self.scan
        e["phrases"][0]["translation"] = "DRAFT"
        self.book["terms"]["p"]["zh"] = "DRAFT"
        public = study.release(self.book)
        self.assertNotIn("DRAFT", str(public))
        only = next(i for i in public["editions"] if i["id"] == e["id"])
        self.assertFalse(only["phrases"] or only["terms"] or only["intro"])
        self.assertEqual(len(only["handout"]), 6)
        self.assertEqual(only["handout"][-1]["source"], "negli occhi suoi spuntò.")
        self.assertEqual([a[0] for a in only["handout"][-1]["at"]], [1,2])
        with patch.dict(e,sha256="f"*64), self.assertRaises(ValueError):
            study.release(self.book)

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler unavailable")
    def test_scan_coordinates_and_word_direction(self):
        small = dict(self.book, editions=[self.scan])
        self.assertEqual(study.check_positions(small)[self.scan["id"]],
                         dict(terms=12,lyrics=24,method="visual"))
        phrase = self.scan["phrases"][0]
        with patch.dict(phrase,source="altro"), self.assertRaises(ValueError):
            study.check_positions(small)
        with patch.object(study,"positions",return_value=[(1,1,1,"text")]), self.assertRaises(ValueError):
            study.check_positions(small)
        phrase["at"][0][2] += 12
        with self.assertRaises(ValueError):
            study.check_positions(small)


class CatalogueTest(unittest.TestCase):
    def setUp(self):
        self.key = 'bsb00148461'
        self.url = manifest_url(self.key)
        self.m = {"@id":self.url, "@type":"sc:Manifest", "label":"Air", "license":PUBLIC_MARK,
                  "sequences":[{"canvases":[{"@id":str(n),"@type":"sc:Canvas","images":[
                      {"resource":{"@type":"dctypes:Image","@id":"image/"+str(n)}}]} for n in range(2)]}]}

    def test_no_download_on_label_match_or_rights(self):
        fetch = unittest.mock.Mock(return_value=json.dumps(self.m))
        def probe(state,day):
            return rotate([],state,day,fetch,[self.key])
        first=probe({},"2026-12-28")
        self.assertEqual(first["records"][self.key]["status"],"review_edition")
        self.assertEqual(first,probe(first,"2026-12-28"))
        fetch.assert_called_once_with(self.url)
        self.m["sequences"][0]["canvases"].reverse()
        fetch.return_value=json.dumps(self.m)
        changed=probe(first,"2026-12-29")
        self.assertEqual(changed["records"][self.key]["status"],"review_change")
        fetch.side_effect=TimeoutError()
        failed=probe(changed,"2026-12-30")["records"][self.key]
        self.assertEqual(failed["status"],"retry")
        self.assertEqual(first["records"][self.key]["baseline"],failed["baseline"])

    def test_first_live_check_compares_with_the_reviewed_manifest(self):
        item = {"score":{"source_url":"https://www.digitale-sammlungen.de/en/view/bsb00148461?page=4"}}
        result = rotate([item], {}, "2026-12-29", lambda url: json.dumps(self.m))
        record = result["records"][self.key]
        self.assertEqual(record["status"], "review_change")
        self.assertEqual(record["baseline"]["canvases"], 10)
        self.assertEqual(record["observed"]["canvases"], 2)

    def test_manifest_id_and_canvas_identity(self):
        with self.assertRaises(ValueError):
            manifest_url("../other")
        with self.assertRaises(ValueError):
            summary(self.m,self.url+"/different")
        canvases=self.m["sequences"][0]["canvases"]
        canvases.append(canvases[0])
        with self.assertRaises(ValueError):
            summary(self.m,self.url)

    def test_iiif3_and_time_based_negative_control(self):
        page={"type":"Canvas","id":"p1","items":[{"items":[{"motivation":"painting",
              "body":{"type":"Image","id":"original"}}]}]}
        data={"id":self.url,"type":"Manifest","label":{"it":["Atto I"]},"items":[page]}
        self.assertIsNone(summary(data,self.url)["rights"])
        page["duration"]=72
        with self.assertRaises(ValueError):
            summary(data,self.url)
