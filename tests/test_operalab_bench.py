"""Stable offline checks only. Historical catalogue and binary drift run separately."""
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit

from watch_official_catalog import signals


class BenchTests(unittest.TestCase):
    def test_source_excerpts(self):
        cases = json.loads(Path(__file__).with_name("operalab-bench.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        self.assertEqual({c["split"] for c in cases}, {"acceptance", "dev", "regression"})
        sources = {}
        for case in cases:
            host = urlsplit(case["url"]).hostname.removeprefix("www.")
            self.assertEqual(sources.setdefault(host, case["split"]), case["split"], host)
        web = [c for c in cases if c["id"].startswith("C")]
        self.assertEqual(len(web), 10)
        for c in web:
            with self.subTest(case=c["id"], source=c["url"]):
                expected = [c["expected"]] if c["expected"] else []
                self.assertEqual(signals(c["evidence"])["deadlines"], expected)

    def test_multi_discipline_migration_requires_both_editions(self):
        from unittest.mock import patch
        import operalab_bench as bench

        for case in (c for c in bench.CASES if c["id"] in {"A08", "A16"}):
            self.assertEqual(case["expected"]["opportunity_type"], "vocal_competition")
            self.assertEqual(set(case["track_roles"]), {"vocal", "collaborative_piano", "piano"})
            self.assertFalse(set(case["current_fields"]) - {"title", "opportunity_type", "disciplines"})
            original = dict(case["expected"], id=case["record"], source_url=case["url"],
                            evidence=[dict(url=case["url"], excerpt=case["evidence"])])
            tracks = [dict(disciplines=[d], role=r) for d, r in case["track_roles"].items()]
            current = {**original, **case["current_fields"], "tracks": tracks}

            def passes(old, new):
                with patch.object(bench, "frozen_catalog", return_value=[old]), \
                     patch.object(bench, "catalog", return_value=[new]):
                    return bench.evaluate(case)[0]

            with self.subTest(case=case["id"]):
                self.assertTrue(passes(original, current))
                self.assertFalse(passes(current, current))
                self.assertFalse(passes(original, original))
                for change in (dict(title="Other competition"), dict(voice_types=[]), dict(evidence=[]),
                               dict(application_deadline_date="2027-01-01"), dict(source_url="https://invalid.example")):
                    self.assertFalse(passes(original, {**current, **change}))
                    self.assertFalse(passes({**original, **change}, current))
                for i in range(len(tracks)):
                    self.assertFalse(passes(original, dict(current, tracks=tracks[:i] + tracks[i+1:])))
                    swapped = [dict(t) for t in tracks]
                    swapped[i]["disciplines"] = tracks[i-1]["disciplines"]
                    self.assertFalse(passes(original, dict(current, tracks=swapped)))
                    changed = [dict(t) for t in tracks]
                    changed[i]["application_deadline_date"] = "2028-01-01"
                    self.assertFalse(passes(original, dict(current, tracks=changed)))

    def test_market_panel_is_frozen_before_matching(self):
        import hashlib
        from content_engine.market_bench import evaluate, PANEL, rows
        self.assertEqual(hashlib.sha256((PANEL/"panel-20261231.tsv").read_bytes()).hexdigest(),
                         "99b5b9c8fddbf32f51ad16895871780e86567c86dc6097ea2460051e6b2acd0a")
        data=evaluate()
        self.assertEqual(len(data["inventory"]),157)
        self.assertEqual(len({r["url"] for r in rows("panel")}),157)
        self.assertEqual(data["by_provider"],{"YAP":34,"MO":67,"WFIMC":56})
        self.assertEqual(data["quality"]["coverage"][1],4)
        self.assertIsNone(data["quality"]["discovery_hours"])
        self.assertIsNone(data["quality"]["chinese_review"])
        self.assertEqual(set(data["quality"]["pending"]),{"wf23","wf37","wf44"})
        results={r["case"]:r for r in data["results"]}
        for key in ["mco3","ya34","org1"]:
            self.assertEqual(len(results[key]["ids"]),1)
            self.assertTrue(results[key]["labels"] and results[key]["dates"])
        self.assertEqual(data["quality"]["negatives"],[3,3])
