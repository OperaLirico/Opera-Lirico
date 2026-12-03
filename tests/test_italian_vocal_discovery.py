import unittest
from discover_italian_vocal_web import REGIONS, classify, merge_leads, parse_feed


class ItalianVocalDiscoveryTests(unittest.TestCase):
    def test_inventory_covers_all_twenty_regions(self):
        self.assertEqual(len(REGIONS), 20)
        self.assertIn("Umbria", REGIONS)
        self.assertIn("Sicilia", REGIONS)
        self.assertIn("Valle d'Aosta", REGIONS)

    def test_parse_feed_keeps_social_media_as_unverified_lead(self):
        xml = """<?xml version="1.0"?>
        <rss><channel><item>
          <title>Masterclass di canto lirico a Perugia</title>
          <link>https://news.google.com/rss/articles/example</link>
          <description>Corso con soprano e tenore.</description>
          <source url="https://www.instagram.com/koca_perugia/">Instagram</source>
          <pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>
        </item></channel></rss>"""
        rows = parse_feed(xml, "Umbria", "region:Umbria", "2026-12-03T10:00:00+01:00")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["category"], "masterclass")
        self.assertEqual(rows[0]["publisher_type"], "social_media")
        self.assertEqual(rows[0]["review_status"], "pending_source_verification")
        self.assertEqual(rows[0]["publication_status"], "not_publishable")

    def test_parse_feed_ignores_non_vocal_noise(self):
        xml = """<rss><channel><item>
          <title>Masterclass di violino</title>
          <link>https://example.org/violin</link>
          <description>Corso per violinisti.</description>
          <source url="https://example.org">Example</source>
        </item></channel></rss>"""
        self.assertEqual(parse_feed(xml, "Lazio", "test", "now"), [])

    def test_merge_preserves_manual_review_state(self):
        old = [{
            "article_url": "https://example.org/event",
            "review_status": "verified",
            "publication_status": "published",
            "review_notes": "Checked against organizer",
            "discovered_at": "old",
        }]
        fresh = [{
            "article_url": "https://example.org/event",
            "review_status": "pending_source_verification",
            "publication_status": "not_publishable",
            "discovered_at": "new",
        }]
        merged, added = merge_leads(old, fresh)
        self.assertEqual(added, 0)
        self.assertEqual(merged[0]["review_status"], "verified")
        self.assertEqual(merged[0]["publication_status"], "published")
        self.assertEqual(merged[0]["review_notes"], "Checked against organizer")

    def test_classifies_auditions_separately(self):
        category, _ = classify("Audizioni per cantanti lirici", "", "https://theatre.example")
        self.assertEqual(category, "audition_or_competition")


if __name__ == "__main__":
    unittest.main()
