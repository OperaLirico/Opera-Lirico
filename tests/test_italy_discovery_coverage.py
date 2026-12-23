import json
import tempfile
import unittest
from pathlib import Path

from build_italy_discovery_coverage import REGIONS, build_report, extraction_gaps


class ItalyDiscoveryCoverageTests(unittest.TestCase):
    def test_readable_response_is_not_a_complete_announcement(self):
        rows = [
            {"url": "https://a.it/blank", "extraction_status": "html", "content_excerpt": "  "},
            {"url": "https://a.it/docs", "extraction_status": "html", "pdf_links": ["file.pdf"]},
            {"url": "https://a.it/menu", "extraction_status": "html", "monitor_only": True},
            {"url": "https://a.it/one.pdf", "extraction_status": "pdf_parse_error:PdfStreamError"},
            {"url": "https://a.it/apply", "classification": "potential_vocal_opportunity",
             "extraction_status": "html", "content_excerpt": "Deadline: May 30th, 2027."},
        ]
        rows.append(dict(rows[-1], url="https://a.it/read", application_deadline_candidates=["2027-05-30"]))
        before = json.dumps(rows)
        report = extraction_gaps(rows)
        self.assertEqual(report["counts"], {"04_empty_html": 1, "05_unreadable_pdf": 1,
                                             "07_deadline_cue_only": 1})
        self.assertEqual(report["examples"]["07_deadline_cue_only"], ["https://a.it/apply"])
        self.assertEqual(json.dumps(rows), before)

    def test_directory_and_external_seed_do_not_inflate_candidate_reads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            empty, sources, reviews = (root / f for f in ("empty", "sources", "reviews"))
            empty.write_text("{}")
            sources.write_text(json.dumps({"sources":[{"domain":"a.it"},{"domain":"b.it"}],
                                           "items":[{"url":"https://a.it/bando"}]}))
            reviews.write_text(json.dumps({"pages":[
                {"url":"https://a.it/", "source_domain":"a.it","fetch_status":"ok"},
                {"url":"https://c.it/", "source_domain":"c.it","fetch_status":"ok"}]}))
            summary = build_report(empty,empty,empty,sources,reviews)["national_summary"]
            self.assertEqual(summary["monitored_domains_read"],1)
            self.assertEqual(summary["monitored_domains_without_reads"],["b.it"])
            self.assertEqual(summary["candidate_urls_read"],0)
            self.assertEqual(summary["candidate_urls_pending"],1)

    def test_report_includes_all_regions_and_does_not_claim_complete_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conservatories = root / "conservatories.json"
            network = root / "network.json"
            leads = root / "leads.json"
            conservatories.write_text(json.dumps({"institutions": [
                {"name": "A", "region": "Veneto", "official_website": "https://a.example/"},
                {"name": "B", "region": "Veneto", "official_website": "https://b.example/"},
            ]}), encoding="utf-8")
            network.write_text(json.dumps({"aiam_directory_refresh": {"status": "success", "last_success_at": "2026-12-03T10:00:00+01:00"}, "organizations": [
                {"name": "C", "region": "Umbria", "directory": "AIAM", "directory_profile_url": "https://www.aiam-musica.it/socio/c", "website_discovery_status": "scanned", "website_candidates": [{"url": "https://c.example/"}]},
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
        self.assertEqual(report["national_summary"]["aiam_member_profiles_available"], 1)
        self.assertEqual(report["national_summary"]["aiam_member_profiles_scanned"], 1)
        self.assertEqual(report["national_summary"]["aiam_website_candidates"], 1)
        self.assertEqual(report["national_summary"]["agis_atit_seeds"], 1)
        self.assertEqual(report["national_summary"]["official_website_seeds"], 3)
        veneto = next(row for row in report["regions"] if row["region"] == "Veneto")
        self.assertEqual(veneto["official_website_seeds"], 3)
        veneto = next(row for row in report["regions"] if row["region"] == "Veneto")
        self.assertEqual(veneto["agis_atit_seeds"], 1)
        self.assertEqual(report["national_summary"]["leads_with_resolved_region"], 1)
        self.assertEqual(report["national_summary"]["leads_with_unverified_region"], 1)
        self.assertIn("not the total number", report["measurement_note"])

    def test_report_includes_official_source_monitoring_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            c, n, l, e, p = (root / name for name in ("c.json", "n.json", "l.json", "e.json", "p.json"))
            c.write_text('{"institutions":[]}', encoding="utf-8")
            n.write_text('{"organizations":[], "aiam_directory_refresh":{"status":"success","last_success_at":"2026-12-03T10:00:00+01:00"}}', encoding="utf-8")
            l.write_text('{"items":[]}', encoding="utf-8")
            e.write_text(json.dumps({
                "sources": [{
                    "domain": "example.it", "regions": ["Veneto"], "checked_at": "2026-12-03T10:00:00+01:00",
                    "scan_status": "ok", "sitemap_status": "found", "rss_feeds": ["https://example.it/feed.xml"],
                }],
                "items": [{"url": "https://example.it/bandi/canto", "regions": ["Veneto"], "evidence_type": "official_related_announcement_link"}],
            }), encoding="utf-8")
            p.write_text(json.dumps({"pages": [
                {"regions": ["Veneto"], "fetch_status": "ok",
                 "classification": "potential_vocal_opportunity", "extraction_status": "pdf_text",
                 "application_deadline_candidates": ["2027-01-15"],
                 "classified_event_date_candidates": ["2027-02-20"]},
                {"regions": ["Veneto"], "fetch_status": "ok",
                 "classification": "not_vocal", "extraction_status": "pdf_no_text_requires_ocr"},
            ]}), encoding="utf-8")
            report = build_report(c, n, l, e, p)
        veneto = next(row for row in report["regions"] if row["region"] == "Veneto")
        self.assertEqual(veneto["official_sites_monitored"], 1)
        self.assertEqual(veneto["official_sitemaps_found"], 1)
        self.assertEqual(veneto["official_rss_feeds_found"], 1)
        self.assertEqual(veneto["official_candidate_pages"], 1)
        self.assertEqual(veneto["official_related_announcement_candidates"], 1)
        self.assertEqual(veneto["official_pages_reviewed"], 2)
        self.assertEqual(veneto["official_vocal_opportunity_candidates"], 1)
        self.assertEqual(veneto["official_pdf_pages_extracted"], 1)
        self.assertEqual(veneto["official_pdf_needs_ocr"], 1)
        self.assertEqual(report["national_summary"]["official_sites_discovered"], 1)
        self.assertEqual(report["national_summary"]["official_related_announcement_candidates"], 1)
        self.assertEqual(report["national_summary"]["official_pages_with_application_deadline"], 1)
        self.assertEqual(report["national_summary"]["official_pages_with_classified_event_dates"], 1)
        self.assertEqual(report["national_summary"]["aiam_directory_refresh_status"], "success")
        self.assertEqual(report["national_summary"]["official_vocal_opportunity_candidates"], 1)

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
