import unittest
from datetime import datetime, timezone

from discover_official_source_endpoints import (
    parse_rss_links, parse_sitemap, parse_sitemap_records, relevant_pages,
    select_due_sources, source_check_interval_hours,
)


class OfficialSourceEndpointTests(unittest.TestCase):
    def test_sitemap_urlset_extracts_locations(self):
        xml = """<?xml version="1.0"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://example.it/bandi/audizioni-canto-2027</loc></url>
          <url><loc>https://example.it/contatti</loc></url>
        </urlset>"""
        kind, urls = parse_sitemap(xml)
        self.assertEqual(kind, "urlset")
        self.assertEqual(len(urls), 2)
        self.assertEqual(relevant_pages(urls), ["https://example.it/bandi/audizioni-canto-2027"])

    def test_sitemap_lastmod_is_preserved_and_recent_pages_are_prioritized(self):
        xml = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://example.it/audizioni-canto-2025</loc><lastmod>2025-03-01T10:00:00+00:00</lastmod></url>
          <url><loc>https://example.it/audizioni-canto-2026</loc><lastmod>2026-11-20T10:00:00+00:00</lastmod></url>
        </urlset>"""
        kind, records = parse_sitemap_records(xml)
        self.assertEqual(kind, "urlset")
        lastmod = {row["url"]: row["lastmod"] for row in records}
        self.assertEqual(
            relevant_pages(list(lastmod), lastmod_by_url=lastmod),
            [
                "https://example.it/audizioni-canto-2026",
                "https://example.it/audizioni-canto-2025",
            ],
        )

    def test_parses_rss_items_and_selects_vocal_announcements(self):
        xml = """<?xml version="1.0"?>
        <rss version="2.0"><channel>
          <item><title>Audizioni per cantanti lirici</title>
            <link>https://example.it/2027/01/avviso-generale</link>
            <description>Selezione per voci liriche</description>
            <pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>
          </item>
          <item><title>Concerto pianistico</title>
            <link>https://example.it/news/piano</link>
            <description>Recital di pianoforte</description>
          </item>
        </channel></rss>"""
        kind, records = parse_sitemap_records(xml)
        self.assertEqual(kind, "rss")
        self.assertEqual(len(records), 2)
        url = records[0]["url"]
        self.assertEqual(
            relevant_pages([url], content_relevant_urls={url}),
            [url],
        )

    def test_repairs_unescaped_ampersands_in_sitemap_urls(self):
        xml = """<urlset><url>
          <loc>https://example.it/bando?lang=it&year=2027</loc>
          <lastmod>2026-12-01</lastmod>
        </url></urlset>"""
        kind, records = parse_sitemap_records(xml)
        self.assertEqual(kind, "urlset")
        self.assertEqual(records[0]["url"], "https://example.it/bando?lang=it&year=2027")

    def test_recovers_urls_from_malformed_sitemap_markup(self):
        xml = """<urlset><url>
          <loc>https://example.it/audizioni-canto-2027</loc>
          </wrong></url></urlset>"""
        kind, records = parse_sitemap_records(xml)
        self.assertEqual(kind, "urlset")
        self.assertEqual(records[0]["url"], "https://example.it/audizioni-canto-2027")

    def test_sitemap_index_extracts_child_sitemaps(self):
        xml = """<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <sitemap><loc>https://example.it/sitemap-pages.xml</loc></sitemap>
        </sitemapindex>"""
        kind, urls = parse_sitemap(xml)
        self.assertEqual(kind, "sitemapindex")
        self.assertEqual(urls, ["https://example.it/sitemap-pages.xml"])

    def test_rss_autodiscovery_resolves_relative_urls(self):
        html = '<link rel="alternate" type="application/rss+xml" href="/feed.xml">'
        self.assertEqual(parse_rss_links(html, "https://example.it/"), ["https://example.it/feed.xml"])

    def test_adaptive_source_intervals_reflect_activity_and_health(self):
        self.assertEqual(source_check_interval_hours({"rss_feeds": ["https://example.it/feed.xml"], "candidate_page_count": 3}), 24)
        self.assertEqual(source_check_interval_hours({"rss_feeds": ["https://example.it/feed.xml"], "candidate_page_count": 0}), 72)
        self.assertEqual(source_check_interval_hours({"candidate_page_count": 4}), 48)
        self.assertEqual(source_check_interval_hours({"sitemap_status": "found"}), 72)
        self.assertEqual(source_check_interval_hours({"scan_status": "error"}), 24)
        self.assertEqual(source_check_interval_hours({"scan_status": "blocked_by_robots"}), 720)
        self.assertEqual(source_check_interval_hours({}), 168)

    def test_due_source_selection_skips_sources_not_yet_due(self):
        now = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
        sources = [{"domain": "a.example"}, {"domain": "b.example"}, {"domain": "c.example"}]
        state = {
            "a.example": {"next_check_at": "2026-12-02T12:00:00+00:00"},
            "b.example": {"next_check_at": "2026-12-04T12:00:00+00:00"},
        }
        selected = select_due_sources(sources, state, now, limit=3)
        self.assertEqual([row["domain"] for row in selected], ["c.example", "a.example"])

    def test_ignores_wordpress_comment_feeds(self):
        html = """
        <html><head>
          <link rel="alternate" type="application/rss+xml" href="/feed/">
          <link rel="alternate" type="application/rss+xml" href="/comments/feed/">
        </head></html>
        """
        self.assertEqual(parse_rss_links(html, "https://example.it/"), ["https://example.it/feed/"])

    def test_irrelevant_sitemap_urls_are_not_candidates(self):
        urls = ["https://example.it/privacy", "https://example.it/about-us"]
        self.assertEqual(relevant_pages(urls), [])

    def test_sitemap_candidates_skip_images_but_keep_pdf_attachments(self):
        urls = [
            "https://example.it/wp-content/uploads/masterclass-canto.jpg",
            "https://example.it/wp-content/uploads/bando-audizioni-2027.pdf",
            "https://example.it/news/masterclass-canto-2027",
            "https://example.it/news/concerto-generico",
        ]
        self.assertEqual(
            relevant_pages(urls),
            [
                "https://example.it/wp-content/uploads/bando-audizioni-2027.pdf",
                "https://example.it/news/masterclass-canto-2027",
            ],
        )

    def test_singer_specific_pages_are_prioritized_before_generic_course_pages(self):
        urls = [
            "https://example.it/corsi/formazione-musicale",
            "https://example.it/bandi/audizioni-cantanti",
            "https://example.it/accademia/corso-annuale",
        ]
        self.assertEqual(
            relevant_pages(urls, limit=2),
            [
                "https://example.it/bandi/audizioni-cantanti",
                "https://example.it/accademia/corso-annuale",
            ],
        )


if __name__ == "__main__":
    unittest.main()
