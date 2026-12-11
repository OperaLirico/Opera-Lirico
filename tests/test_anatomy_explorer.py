import re
import unittest
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "voice-anatomy.html").read_text(encoding="utf-8")


class ExplorerParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.groups = set()
        self.panels = set()
        self.organ_ids = set()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-organ-group" in attrs:
            self.groups.add(attrs["data-organ-group"])
        if "data-organ-panel" in attrs:
            self.panels.add(attrs["data-organ-panel"])
        if "data-organ-select" in attrs:
            self.organ_ids.add(attrs["data-organ-select"])


class AnatomyExplorerTests(unittest.TestCase):
    def test_system_tabs_and_panels_match(self):
        parser = ExplorerParser()
        parser.feed(HTML)
        self.assertEqual(parser.groups, {"airway", "larynx", "breath"})
        self.assertEqual(parser.panels, parser.groups)

    def test_all_ten_organ_controls_remain_available_in_one_group(self):
        parser = ExplorerParser()
        parser.feed(HTML)
        expected = {
            "nose", "palate", "tongue", "pharynx", "larynx", "trachea",
            "lungs", "diaphragm", "ribs", "abdomen",
        }
        self.assertEqual(parser.organ_ids, expected)

    def test_selected_organ_updates_group_and_detail(self):
        self.assertIn("const groupFor={nose:'airway'", HTML)
        self.assertIn("el.hidden=el.dataset.organPanel!==group", HTML)
        self.assertIn("if(first)select(first.dataset.organSelect)", HTML)
        self.assertIn("select('nose')", HTML)

    def test_smoke_checks_system_switch_and_live_selection(self):
        smoke = (ROOT / "scripts" / "responsive-smoke.mjs").read_text(encoding="utf-8")
        self.assertRegex(smoke, re.compile(r"data-organ-group='breath'.*?title === \"气管\"", re.S))
        self.assertIn("artifacts/anatomy-${suffix}.png", smoke)
        self.assertIn("await captureAnatomySamples()", smoke)


if __name__ == "__main__":
    unittest.main()

