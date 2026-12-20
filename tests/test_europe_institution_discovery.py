import unittest

from discover_europe_institutions import (
    EUROPEAN_COUNTRIES,
    member_cards,
    official_website,
)


class EuropeInstitutionDiscoveryTests(unittest.TestCase):
    def test_directory_parser_keeps_european_member_and_reads_city_and_status(self):
        page = b"""<html><body>
          <h2>Austria</h2>
          <div class="member-card">
            <p>Wien, Austria | Active members</p>
            <h3><a href="/member/mdw-vienna">mdw - University of Music and Performing Arts Vienna</a></h3>
          </div>
          <h2>Australia</h2>
          <div class="member-card">
            <p>Melbourne, Australia | Associate members</p>
            <h3><a href="/member/melbourne-music">University of Melbourne Music</a></h3>
          </div>
        </body></html>"""
        records = member_cards(page, "https://aec-music.eu/members/our-members")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["institution"], "mdw - University of Music and Performing Arts Vienna")
        self.assertEqual(records[0]["country"], "Austria")
        self.assertEqual(records[0]["city"], "Wien")
        self.assertEqual(records[0]["aec_membership"], "active_members")
        self.assertEqual(records[0]["id"], "mdw-vienna")

    def test_profile_parser_prefers_explicit_website_field(self):
        page = b"""<html><body>
          <li>Website <a href="https://www.mdw.ac.at/">www.mdw.ac.at</a></li>
          <a href="https://facebook.com/example">Facebook</a>
        </body></html>"""
        self.assertEqual(
            official_website(page, "https://aec-music.eu/member/mdw"),
            "https://www.mdw.ac.at/",
        )

    def test_profile_uses_first_explicit_address_and_excludes_invalid_hosts(self):
        for raw, expected in (
            ("http://www.csmsev.es; www.example.es", "http://www.csmsev.es"),
            (" https://school.example/   and our campus: https://other.example/", "https://school.example/"),
            ("https://rome.example; ", "https://rome.example"),
            ("https://example.org/programme?q=opera", "https://example.org/programme?q=opera"),
            ("https://127.0.0.1", None), ("https://user:pass@fake.example", None),
            ("https://bad;name.example", None), ("javascript:void(0)", None),
        ):
            with self.subTest(raw=raw):
                page = f'<li><span>Website</span><a href="{raw}">Link</a></li>'
                self.assertEqual(official_website(page.encode(), "https://aec-music.eu/member/test"), expected)

    def test_profile_without_official_site_is_not_given_a_fabricated_url(self):
        page = b"""<html><body><p>Member details</p>
          <a href="https://facebook.com/example">Facebook</a>
        </body></html>"""
        self.assertIsNone(official_website(page, "https://aec-music.eu/member/example"))

    def test_european_allow_list_excludes_overseas_associate_members(self):
        self.assertIn("Austria", EUROPEAN_COUNTRIES)
        self.assertIn("United Kingdom", EUROPEAN_COUNTRIES)
        self.assertIn("Ukraine", EUROPEAN_COUNTRIES)
        self.assertNotIn("Australia", EUROPEAN_COUNTRIES)
        self.assertNotIn("United States", EUROPEAN_COUNTRIES)


class EuropePaginationTests(unittest.TestCase):
    def test_follow_past_old_limit_and_non_european_page(self):
        import discover_europe_institutions as aec
        from unittest.mock import patch

        def directory(url):
            n = 1 if url == aec.BASE else int(url.rsplit("-", 1)[-1])
            country = "Canada" if n == 5 else "France"
            link = f'<a href="{aec.BASE}/page-{n+1}">Next</a>' if n < 13 else ""
            return (f'<h2>{country}</h2><a href="/member/a{n}">Example</a>' + link).encode()

        with patch.object(aec, "load_existing", return_value={}), patch.object(aec, "fetch", directory), \
             patch.object(aec, "MAX_PROFILE_FETCHES", 0), patch.object(aec.time, "sleep"):
            report = aec.discover()
        self.assertEqual(report["pages_scanned"], 13)
        self.assertEqual(report["total_institutions"], 12)
        self.assertEqual(report["pagination_status"], "complete")
        self.assertTrue(all(x["admissions_status"] == "not_checked" for x in report["items"]))

    def test_skip_external_member_and_unlabelled_links(self):
        import discover_europe_institutions as aec
        page = b'<h2>Italy</h2><a href="https://elsewhere.org/member/bad">Fake</a>'
        self.assertEqual(member_cards(page, aec.BASE), [])
        self.assertIsNone(official_website(b'<a href="https://tickets.example/">Tickets</a>', aec.BASE))
        self.assertIsNone(official_website(b'<p>Website <a href="https://facebook.com/x">FB</a></p>', aec.BASE))


if __name__ == "__main__":
    unittest.main()
