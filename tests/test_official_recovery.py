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
