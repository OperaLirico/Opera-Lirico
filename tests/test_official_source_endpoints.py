import unittest

from discover_official_source_endpoints import parse_rss_links, parse_sitemap, relevant_pages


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
