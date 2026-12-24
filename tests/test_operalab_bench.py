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
