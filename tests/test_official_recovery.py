import unittest
from unittest.mock import patch, MagicMock
from io import BytesIO
from datetime import datetime
import discover_official_source_endpoints as endpoints
import extract_official_opportunity_pages as pages
import watch_official_catalog as watch


class SourceRecoveryTests(unittest.TestCase):
    def test_stray_p_does_not_close_main_or_skipped_regions(self):
        html = """<header></p>Scadenza 2 marzo 2027</header><main> <br></p>
            <div>Scadenza iscrizioni: 22 Marzo 2027</div>
            <a href="info@example.it">Bando audizioni canto</a>
            <a href="/audizioni">Audizioni canto</a></main><footer>Scadenza 15 marzo 2027</footer>"""
        page = pages.extract_html_page(html, 'https://example.it')
        self.assertEqual(watch.signals(page['text'])['deadlines'],['2027-03-22'])
        self.assertEqual([x['url'] for x in page['related_announcement_links']],['https://example.it/audizioni'])

    def test_english_deadlines_in_pdf_text_and_reparse(self):
        self.assertEqual(watch.signals("Deadline 1 st February 2027")['deadlines'],['2027-02-01'])
        self.assertEqual(watch.signals("Application submitted no later than 22 March 2027.")['deadlines'],['2027-03-22'])
        self.assertEqual(watch.signals("Results notified no later than 22 March 2027.")['deadlines'],[])
        url='https://example.it/notice'
        data=b'<main>Application submitted no later than 22 March 2027. Official notice for classical singers participating in this edition.</main>'
        old={'digest':watch.hashlib.sha256(data).hexdigest(),'signals':{'deadlines':[]}}
        response=watch.inspect_response(url,(True,'ok',(data,200,'text/html',url,'')),old,datetime.now(watch.ROME))
        self.assertEqual(response['signals']['deadlines'],['2027-03-22'])

    def test_only_a_pdf_can_use_the_extended_size_limit(self):
        with patch.object(pages,'MAX_BYTES',10),patch.object(pages,'MAX_PDF_BYTES',20):
            for raw,ok in ((b'%PDF-'+b'x'*15,True),(b'%PDF-'+b'x'*16,False),(b'<html>'+b'x'*5,False)):
                resp=MagicMock()
                resp.__enter__.return_value=resp
                resp.read.side_effect=BytesIO(raw).read
                with patch.object(pages.urllib.request,'urlopen',return_value=resp):
                    result=pages.fetch_page("https://example.it/data.pdf")
                self.assertEqual(bool(result[0]),ok)

    def test_html_in_place_of_xml_uses_only_same_site_home_links(self):
        rp=MagicMock()
        rp.site_maps.return_value=[]
        home='https://example.it/'
        html='<!DOCTYPE HTML><html><a href="/audizioni">call</a><a href="https://elsewhere.it/bando">no</a></html>'
        with patch.object(endpoints,'robots_parser',return_value=(rp,'loaded')), \
             patch.object(endpoints,'fetch_text',return_value=(html,200,home)):
            r=endpoints.scan_source({'official_website':home,'domain':'example.it'},'now')
        self.assertEqual(r['errors'],[])
        self.assertEqual(r['sitemap_status'],'unavailable')
        self.assertEqual(r['sitemaps_checked'][0]['response_type'],'html')
        self.assertEqual(r['candidate_pages'],[home+'audizioni'])
        self.assertEqual(r['candidate_page_evidence'][home+'audizioni'],'official_homepage')

    def test_broken_child_does_not_hide_valid_sibling(self):
        rp=MagicMock()
        rp.site_maps.return_value=['https://example.it/map.xml']
        home='https://example.it/'
        index='<sitemapindex><sitemap><loc>https://example.it/a</loc></sitemap><sitemap><loc>https://example.it/b</loc></sitemap></sitemapindex>'
        feed='<urlset><url><loc>https://example.it/bando</loc></url></urlset>'
        with patch.object(endpoints,'robots_parser',return_value=(rp,'loaded')), \
             patch.object(endpoints,'fetch_text',side_effect=[(index,200,home),('<bad',200,home),(feed,200,home)]):
            r=endpoints.scan_source({'official_website':home,'domain':'example.it'},'now')
        self.assertEqual(len(r['errors']),1)
        self.assertEqual(r['candidate_pages'],[home+'bando'])


class PolicyEvidenceTests(unittest.TestCase):
    def test_no_sitemap_or_home_request_after_a_policy_challenge(self):
        for text in ("<!DOCTYPE html><html>", " " * 900 + "<meta name='login'>",
                     "Checking your browser", "Error: temporarily unavailable",
                     "\x00User-agent: *", "Disallow: /", "User-agent: *\n" + "#" * 500000):
            with self.subTest(sample=text[:12]), patch.object(endpoints, "fetch_text",
                    return_value=(text, 200, "https://example.it/robots.txt")) as fetch:
                result = endpoints.scan_source({"official_website":"https://example.it/",
                                                "domain":"example.it"}, "now")
                self.assertEqual(result["scan_status"], "robots_unavailable")
                self.assertEqual(fetch.call_count, 1)

    def test_rules_and_bom_are_preserved(self):
        from scripts.robots_evidence import policy_text
        text = "# header\nUser-agent: *\nDisallow: /private\nSitemap: https://example.it/sitemap.xml"
        self.assertEqual(policy_text("\ufeff" + text), text)
        self.assertEqual(policy_text("Sitemap: https://example.it/map"), "Sitemap: https://example.it/map")
        with patch.object(endpoints, "fetch_text", return_value=("\ufeff" + text, 200, "")):
            parser, status = endpoints.robots_parser("https://example.it/robots.txt")
            self.assertEqual(status, "robots_loaded")
            self.assertFalse(parser.can_fetch("Example", "https://example.it/private"))
            self.assertTrue(parser.can_fetch("Example", "https://example.it/news"))

    def test_all_readers_stop_on_invalid_policy(self):
        import robots_policy
        import discover_aiam_member_websites as members
        for code, raw in [(200, b"<title>waiting</title>"), (202, b"User-agent: *\nAllow: /")]:
            response = MagicMock(status=code)
            response.__enter__.return_value = response
            response.read.return_value = raw
            with patch.object(pages.urllib.request, "urlopen", return_value=response):
                self.assertIsNone(pages.get_robots("https://example.it/")[0])
                self.assertIsNone(members.get_aiam_robots()[0])
            with patch.object(robots_policy._OPENER, "open", return_value=response):
                robots_policy.fetch_robots.cache_clear()
                self.addCleanup(robots_policy.fetch_robots.cache_clear)
                self.assertFalse(robots_policy.check_url("https://example.it/news")["allowed"])

    def test_interrupted_policy_does_not_authorize_any_reader(self):
        import robots_policy
        import discover_aiam_member_websites as members
        from scripts.robots_evidence import InvalidPolicy, require_complete
        from email.message import Message
        raw = b"User-agent: *\nAllow: /news\n"
        url = "https://example.it/closed"
        length = str(len(raw))
        require_complete(raw, {"content-length":length})
        require_complete(raw, {})
        duplicate = Message()
        duplicate["Content-Length"] = duplicate["Content-Length"] = length
        for headers in ({"Content-Length":str(len(raw)+18)}, {"content-range":"bytes 0-26/45"},
                        {"content-length":"-1"}, duplicate):
            response = MagicMock(status=200,headers=headers)
            response.__enter__.return_value = response
            response.read.return_value = raw
            with self.assertRaises(InvalidPolicy):
                require_complete(raw, headers)
            with patch.object(pages.urllib.request, "urlopen", return_value=response):
                self.assertIsNone(pages.get_robots(url)[0])
                self.assertIsNone(members.get_aiam_robots()[0])
                parser, cause = endpoints.robots_parser("https://example.it/robots.txt")
                self.assertFalse(parser.can_fetch("Test",url))
                self.assertIn("response",cause)
            with patch.object(robots_policy._OPENER, "open", return_value=response):
                robots_policy.fetch_robots.cache_clear()
                self.addCleanup(robots_policy.fetch_robots.cache_clear)
                self.assertFalse(robots_policy.check_url(url)["allowed"])

    def test_book_about_a_singer_is_not_a_call_for_singers(self):
        title = "Presentazione del libro Carlo Lonati, violinista e cantante"
        page = "In biblioteca. Iscrizioni al conservatorio e bandi di concorso."
        self.assertEqual(pages.classify_page(title, "", page, "")["classification"], "vocal_reference")
        call = title + " e audizioni per cantanti"
        self.assertEqual(pages.classify_page(call, "", page, "")["classification"],
                         "potential_vocal_opportunity")
