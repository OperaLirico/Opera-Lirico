import json
import tempfile
import unittest
from pathlib import Path

from build_italy_discovery_coverage import REGIONS, build_report


class ItalyDiscoveryCoverageTests(unittest.TestCase):
    def test_report_includes_all_regions_and_does_not_claim_complete_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conservatories = root / "conservatories.json"
            network = root / "network.json"
            leads = root / "leads.json"
            conservatories.write_text(json.dumps({"institutions": [
                {"name": "A", "region": "Veneto"},
                {"name": "B", "region": "Veneto"},
            ]}), encoding="utf-8")
            network.write_text(json.dumps({"organizations": [
                {"name": "C", "region": "Umbria", "directory": "AIAM"},
                {"name": "D", "region": "Veneto", "directory": "AGIS_ATIT", "official_website": "https://example.it"},
            ]}), encoding="utf-8")
            leads.write_text(json.dumps({"items": [
                {"region": "Veneto", "category": "masterclass", "publisher_domain": "example.it",
                 "review_status": "pending_source_verification", "publication_status": "not_publishable",
                 "freshness_status": "recent"},
                {"region": "unverified", "category": "institutional_vocal_reference",
                 "publisher_domain": "example.it", "review_status": "pending_source_verification",
                 "publication_status": "not_publishable", "freshness_status": "unknown"},
            ]}), encoding="utf-8")
            report = build_report(conservatories, network, leads)

        self.assertEqual(len(report["regions"]), 20)
        self.assertEqual({row["region"] for row in report["regions"]}, set(REGIONS))
        self.assertEqual(report["national_summary"]["regions_with_mur_seed"], 1)
        self.assertEqual(report["national_summary"]["regions_with_music_network_seed"], 2)
        self.assertEqual(report["national_summary"]["aiam_member_seeds"], 1)
        self.assertEqual(report["national_summary"]["agis_atit_seeds"], 1)
        self.assertEqual(report["national_summary"]["official_website_seeds"], 1)
        veneto = next(row for row in report["regions"] if row["region"] == "Veneto")
        self.assertEqual(veneto["agis_atit_seeds"], 1)
        self.assertEqual(report["national_summary"]["leads_with_resolved_region"], 1)
        self.assertEqual(report["national_summary"]["leads_with_unverified_region"], 1)
        self.assertIn("not the total number", report["measurement_note"])

    def test_empty_lead_queue_is_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            c, n, l = root / "c.json", root / "n.json", root / "l.json"
            c.write_text('{"institutions":[]}', encoding="utf-8")
            n.write_text('{"organizations":[]}', encoding="utf-8")
            l.write_text('{"items":[]}', encoding="utf-8")
            report = build_report(c, n, l)
        self.assertEqual(report["national_summary"]["unique_discovery_leads"], 0)


if __name__ == "__main__":
    unittest.main()
