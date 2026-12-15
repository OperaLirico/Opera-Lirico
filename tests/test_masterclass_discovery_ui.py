import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "masterclasses.html").read_text(encoding="utf-8")
HOME = (ROOT / "index.html").read_text(encoding="utf-8")


class MasterclassDiscoveryUiTests(unittest.TestCase):
    def test_masterclass_discovery_controls_and_clear_action_are_present(self):
        for control in ("masterSearch", "masterCity", "masterDeadline", "masterSort", "masterClear"):
            with self.subTest(control=control):
                self.assertIn(f'id="{control}"', PAGE)
        self.assertIn('role="search" aria-label="搜索和筛选大师班"', PAGE)
        self.assertIn("清除筛选", PAGE)

    def test_official_evidence_is_expandable_and_unknown_deadline_is_explicit(self):
        self.assertIn('<details class="master-evidence"><summary>主办方原文</summary>', PAGE)
        self.assertIn("读原文 ↗", PAGE)
        self.assertIn('["报名时间","尚未公布"]', PAGE)
        self.assertNotIn("上次核对已超过", PAGE)
        self.assertIn("查阅于 '+esc(verified)", PAGE)

    def test_shareable_masterclass_detail_view_uses_an_official_record_id(self):
        self.assertIn('new URLSearchParams(location.search).get("id")', PAGE)
        self.assertIn('id="masterDetailBack"', PAGE)
        self.assertIn('getElementById("master-list-title").textContent="课程详情"', PAGE)
        self.assertIn('masterclasses.html?id=', PAGE)

    def test_conservatory_and_european_directory_are_distinguished(self):
        self.assertIn("意大利公立音乐学院招生考试", HOME)
        self.assertIn("欧洲院校目录", HOME)
        self.assertIn("学校是否开设声乐专业、今年是否招收国际学生，请看各校招生简章。", HOME)


if __name__ == "__main__":
    unittest.main()
