import unittest
from pathlib import Path

class MasterclassReviewEvidenceContractTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        self.worker = (root / "ops-dashboard" / "worker.js").read_text(encoding="utf-8")

    def test_one_click_confirmation_uses_captured_official_page_evidence(self):
        self.assertIn('"确认并发布"', self.worker)
        self.assertIn('alreadyConfirmed?"已确认，等待发布"', self.worker)
        self.assertIn('"confirmed_for_publication"', self.worker)
        self.assertIn('item.source_url,item.evidence_excerpt', self.worker)
        self.assertNotIn('粘贴官方页面/文件中直接支持', self.worker)

    def test_only_official_candidates_can_be_confirmed_for_publication(self):
        self.assertIn('candidate.publisher_status !== "official"', self.worker)
        self.assertIn('official_source_required', self.worker)

    def test_backend_requires_original_https_page_and_retained_excerpt(self):
        self.assertIn('official_evidence_url_required', self.worker)
        self.assertIn('officialEvidenceExcerpt.length < 40', self.worker)
        self.assertIn('official_evidence_domain_mismatch', self.worker)
        self.assertIn('new URL(officialEvidenceUrl)', self.worker)

    def test_confirmation_is_distinct_from_publication_worker_completion(self):
        self.assertIn('confirmed_for_publication', self.worker)
        self.assertIn('published:"已发布"', self.worker)
        self.assertIn('filter(item=>!["published","rejected"].includes(item.review?.status))', self.worker)

if __name__ == "__main__":
    unittest.main()
