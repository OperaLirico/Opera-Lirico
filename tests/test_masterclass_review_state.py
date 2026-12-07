import unittest
from pathlib import Path

class AutomaticReviewStateTests(unittest.TestCase):
    def test_worker_no_longer_reads_or_writes_masterclass_review_state(self):
        worker=(Path(__file__).resolve().parents[1]/"ops-dashboard"/"worker.js").read_text(encoding="utf-8")
        self.assertNotIn("attachMasterclassReview",worker)
        self.assertNotIn("masterclass-review:",worker)
        self.assertNotIn("confirmed_for_publication",worker)
        self.assertIn("无需逐条人工审核",worker)

if __name__=="__main__": unittest.main()
