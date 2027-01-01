import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "masterclasses.html").read_text(encoding="utf-8")
HOME = (ROOT / "index.html").read_text(encoding="utf-8")


class MasterclassUnderlineTests(unittest.TestCase):
    def test_page_uses_versioned_stylesheet_and_scoped_page_class(self):
        self.assertRegex(PAGE, r"href=[\"\']styles\.css\?v=[^\"\']+[\"\']")
        self.assertIn('<body class="master-page">', PAGE)

    def test_masterclass_page_hides_past_events_without_an_end_date(self):
        self.assertIn('const eventEnd=x.end_at||x.start_at', PAGE)
        self.assertIn('eventNotPast', PAGE)

    def test_date_only_application_deadlines_are_displayed_and_filtered_by_local_date(self):
        self.assertIn('deadlineRaw?fmt(deadlineRaw)', PAGE)
        self.assertIn('String(deadlineRaw).slice(0,10)<Opera.localDay(x)', PAGE)
        self.assertIn('function romeTodayDate', (ROOT / "app.js").read_text(encoding="utf-8"))
        self.assertIn('String(raw).slice(0,10)<romeToday', PAGE)
        self.assertIn('x.application_deadline_at||x.application_deadline_date', PAGE)
        import json
        schema = json.loads((ROOT / "data" / "masterclass.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["application_deadline_date"]["format"], "date")

    def test_new_official_italian_masterclasses_are_in_public_data(self):
        import json
        data = json.loads((ROOT / "data" / "masterclasses.json").read_text(encoding="utf-8"))
        by_id = {item["id"]: item for item in data["items"]}
        for item_id, deadline in (
            ("accademia-opera-italiana-winter-masterclass-2027", "2026-12-21"),
            ("accademia-lirica-osimo-masterclasses-2026-27", "2027-01-07"),
        ):
            with self.subTest(item=item_id):
                item = by_id[item_id]
                self.assertEqual(item["publisher_status"], "official")
                self.assertEqual(item["review_status"], "verified")
                cutoff = item.get("end_at") or item.get("start_at") or deadline
                expected = "archived" if cutoff[:10] < data["updated_at"][:10] else "published"
                self.assertEqual(item["publication_status"], expected)
                self.assertEqual(item["application_deadline_date"], deadline)
                self.assertTrue(item["evidence"])

    def test_all_masterclass_page_text_and_link_states_disable_underlines(self):
        self.assertIn('.master-page,.master-page *', PAGE)
        self.assertIn('-webkit-text-decoration:none!important', PAGE)
        self.assertIn('text-decoration-line:none!important', PAGE)
        self.assertIn('a:-webkit-any-link', PAGE)
        self.assertIn('border-bottom:0!important', PAGE)

    def test_homepage_masterclass_tile_has_no_underline_in_all_link_states(self):
        self.assertRegex(HOME, r"href=[\"\']styles\.css\?v=[^\"\']+[\"\']")
        self.assertIn('taste-home.css?v=1', HOME)
        clean_css = (ROOT / 'assets' / 'opera-clean.css').read_text(encoding="utf-8")
        self.assertIn('.home-card-grid .tile', clean_css)
        self.assertIn('text-decoration:none', clean_css)
        self.assertIn('.home-card-grid .tile:hover', clean_css)
        self.assertIn('class="tile tile-link"', HOME)


if __name__ == "__main__":
    unittest.main()
