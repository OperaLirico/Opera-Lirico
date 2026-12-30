import unittest
import re
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
HOME = (ROOT / "index.html").read_text(encoding="utf-8")
MASTER = (ROOT / "masterclasses.html").read_text(encoding="utf-8")


class SeoAndSharingTests(unittest.TestCase):
    def test_homepage_has_canonical_and_social_preview_metadata(self):
        self.assertIn('<title>OperaLab｜古典音乐学习、招募比赛、乐谱与意大利音乐考学平台</title>', HOME)
        self.assertIn('property="og:site_name" content="OperaLab"', HOME)
        self.assertIn('property="og:title" content="OperaLab｜古典音乐学习、招募比赛、乐谱与意大利音乐考学平台"', HOME)
        self.assertIn('name="twitter:title" content="OperaLab｜古典音乐学习、招募比赛、乐谱与意大利音乐考学平台"', HOME)
        self.assertIn('name="page-type" content="software"', HOME)
        self.assertIn('欧洲古典音乐学习与舞台机会', HOME)
        self.assertIn('招募与比赛', HOME)
        self.assertNotIn('Italia Audizioni', HOME)
        self.assertIn('rel="canonical" href="https://operalirico.github.io/Opera-Lirico/"', HOME)
        self.assertIn('property="og:image" content="https://operalirico.github.io/Opera-Lirico/og-image.png"', HOME)
        self.assertIn('name="twitter:card" content="summary_large_image"', HOME)
        self.assertIn('"@type": "WebSite"', HOME)

    def test_every_redesigned_page_uses_taste_hero_entry_and_real_moment_runtime(self):
        pages = [
            "index.html",
            "masterclasses.html",
            "voice-anatomy.html",
            "larynx-mechanism.html",
            "voice-lab.html",
        ]
        for name in pages:
            page = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn('<header class="topbar nav">', page, name)
            self.assertIn("data-enter", page, name)
            self.assertIn('data-moment="word-highlight"', page, name)
            self.assertIn('assets/moments/moments.js', page, name)
        self.assertTrue((ROOT / "assets/moments/lib.js").is_file())
        self.assertTrue((ROOT / "assets/moments/word-highlight/moment.js").is_file())
        self.assertTrue((ROOT / "assets/moments/word-highlight/moment.css").is_file())
        self.assertNotIn("taste-home.js?v=1", HOME)

    def test_taste_moment_runtime_modules_have_valid_javascript_syntax(self):
        import subprocess
        for relative in (
            "assets/moments/moments.js",
            "assets/moments/lib.js",
            "assets/moments/word-highlight/moment.js",
        ):
            subprocess.run(["node", "--check", str(ROOT / relative)], check=True)

    def test_homepage_landmarks_and_section_markup_are_well_formed(self):
        home = (ROOT / "index.html").read_text(encoding="utf-8")
        header_start = home.index('<header class="topbar nav">')
        skip_link = home.index('<a class="skip-link"')
        main_end = home.index("</main>")
        footer = home.index("<footer")
        self.assertLess(header_start, skip_link)
        self.assertLess(main_end, footer)
        self.assertEqual(home.count("<section"), home.count("</section>"))

    def test_anatomy_and_voice_lab_navigation_accessibility(self):
        anatomy = (ROOT / "voice-anatomy.html").read_text(encoding="utf-8")
        voice_lab = (ROOT / "voice-lab.html").read_text(encoding="utf-8")
        larynx = (ROOT / "larynx-mechanism.html").read_text(encoding="utf-8")
        self.assertIn('id="organLink" href="larynx-mechanism.html"', anatomy)
        self.assertIn('<main class="lab-wrap" id="main-content">', anatomy)
        self.assertIn('class="body-system split"', anatomy)
        self.assertIn('<label class="search-label" for="q">搜索结构</label>', voice_lab)
        self.assertIn('class="voice-hero"', voice_lab)
        self.assertIn('<main id="main-content">', voice_lab)
        self.assertIn('<main class="mechanism" id="main-content">', larynx)
        self.assertIn('class="hero-actions"', larynx)

    def test_masterclass_cards_keep_safe_location_display_and_hero_action(self):
        page = (ROOT / "masterclasses.html").read_text(encoding="utf-8")
        self.assertIn('<main class="master-wrap" id="main-content">', page)
        self.assertIn('class="master-hero-cta"', page)
        self.assertIn("const formatLocation=", page)
        self.assertIn('class="master-card-icon"', page)

    def test_masterclass_page_has_page_specific_share_metadata(self):
        self.assertIn('<title>欧洲声乐与钢琴大师班与专业进修｜OperaLab.</title>', MASTER)
        self.assertIn('property="og:site_name" content="OperaLab"', MASTER)
        self.assertNotIn('Italia Audizioni', MASTER)
        self.assertIn('rel="canonical" href="https://operalirico.github.io/Opera-Lirico/masterclasses.html"', MASTER)
        self.assertIn('property="og:title" content="欧洲声乐与钢琴大师班与专业进修｜OperaLab."', MASTER)
        self.assertIn('name="twitter:title" content="欧洲声乐与钢琴大师班与专业进修｜OperaLab."', MASTER)
        self.assertIn('name="twitter:card" content="summary_large_image"', MASTER)

    def test_voice_anatomy_page_has_page_specific_share_metadata(self):
        page = (ROOT / "voice-anatomy.html").read_text(encoding="utf-8")
        self.assertIn('<title>发声机制实验室｜OperaLab.</title>', page)
        self.assertIn('rel="canonical" href="https://operalirico.github.io/Opera-Lirico/voice-anatomy.html"', page)
        self.assertIn('property="og:site_name" content="OperaLab"', page)
        self.assertIn('name="twitter:card" content="summary_large_image"', page)

    def test_larynx_mechanism_page_has_page_specific_share_metadata(self):
        page = (ROOT / "larynx-mechanism.html").read_text(encoding="utf-8")
        self.assertIn('<title>喉部发声机制实验室｜OperaLab.</title>', page)
        self.assertIn('rel="canonical" href="https://operalirico.github.io/Opera-Lirico/larynx-mechanism.html"', page)
        self.assertIn('property="og:site_name" content="OperaLab"', page)
        self.assertIn('name="twitter:card" content="summary_large_image"', page)

    def test_source_evidence_is_not_exposed_in_public_footer(self):
        self.assertNotIn('id="sourcesLink"', HOME)
        self.assertNotIn('id="sources-note"', HOME)
        self.assertNotIn('href="data/sources.json"', HOME)
        self.assertNotIn('href="data/conservatori.json"', HOME)

    def test_robots_points_to_the_project_sitemap(self):
        robots = (ROOT / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("Allow: /", robots)
        self.assertIn("https://operalirico.github.io/Opera-Lirico/sitemap.xml", robots)

    def test_fallback_sitemap_lists_public_static_routes(self):
        tree = ET.parse(ROOT / "sitemap.xml")
        locs = [node.text for node in tree.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertEqual(locs, [
            "https://operalirico.github.io/Opera-Lirico/",
            "https://operalirico.github.io/Opera-Lirico/masterclasses.html",
            "https://operalirico.github.io/Opera-Lirico/study/lagrima/",
            "https://operalirico.github.io/Opera-Lirico/voice-anatomy.html",
            "https://operalirico.github.io/Opera-Lirico/larynx-mechanism.html",
            "https://operalirico.github.io/Opera-Lirico/voice-lab.html",
        ])


    def test_homepage_masterclass_count_excludes_past_events(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn("const eventEnd=item.end_at||item.start_at", app)
        self.assertIn("isCurrentOrUndated", app)
        self.assertIn("Number.isFinite(Date.parse(value))", app)

    def test_repertoire_quick_search_chips_are_unique(self):
        import re
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        chips = re.findall(r'class="search-chip" data-query="([^"]+)"', homepage)
        self.assertEqual(len(chips), len(set(chips)))
        self.assertEqual(len(chips), 12)

    def test_repertoire_archive_and_candidates_load_when_library_is_opened(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn("function ensureArchive()", app)
        self.assertIn("function ensureCandidates()", app)
        self.assertIn("repertoire_archive.json", app)
        self.assertIn("repertoire_candidates.json", app)
        open_panel_start = app.index("function openPanel(")
        back_to_tiles_start = app.index("function backToTiles(", open_panel_start)
        open_panel = app[open_panel_start:back_to_tiles_start]
        self.assertIn("if(name==='music-library'){ensureLibrary();ensureArchive();ensureCandidates();}", open_panel)
        self.assertIn("data/vocal_scores.json", app)

    def test_404_page_exists_and_returns_home_link(self):
        page = (ROOT / "404.html").read_text(encoding="utf-8")
        self.assertIn('name="robots" content="noindex,follow"', page)
        self.assertIn('href="./"', page)
        self.assertIn("ERROR 404", page)

    def test_share_image_source_has_expected_canvas(self):
        svg = ET.parse(ROOT / "og-image.svg").getroot()
        self.assertEqual(svg.attrib.get("width"), "1200")
        self.assertEqual(svg.attrib.get("height"), "630")


if __name__ == "__main__":
    unittest.main()
