import unittest
from pathlib import Path

class AutomaticPublicationDashboardTests(unittest.TestCase):
    def setUp(self):
        self.worker=(Path(__file__).resolve().parents[1]/"ops-dashboard"/"worker.js").read_text(encoding="utf-8")
    def test_dashboard_no_longer_exposes_manual_event_review_queue(self):
        self.assertNotIn('id="masterclassQueue"',self.worker)
        self.assertNotIn("async function loadMasterclassQueue()",self.worker)
        self.assertNotIn("async function saveMasterclassReview(",self.worker)
        self.assertNotIn('url.pathname === "/api/masterclasses/candidates"',self.worker)
        self.assertNotIn('url.pathname.startsWith("/api/masterclasses/candidates/")',self.worker)
    def test_dashboard_explains_automatic_official_source_publication(self):
        self.assertIn("无需逐条人工审核",self.worker)
        self.assertIn("主办方官方页面",self.worker)
        self.assertIn("第三方线索不会直接作为官方活动发布",self.worker)

if __name__=="__main__": unittest.main()
