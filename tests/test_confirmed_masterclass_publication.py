import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from publish_confirmed_masterclasses import build_public_record, is_official_candidate

class ConfirmedMasterclassPublicationTests(unittest.TestCase):
    def candidate(self):
        return {
            "candidate_id": "a1b2c3d4e5f6",
            "title_hint": "Italian Opera Winter Masterclass",
            "source_name": "Accademia dell'Opera Italiana",
            "publisher_status": "official",
            "source_url": "https://academy.example/masterclass",
            "checked_at": "2026-12-07T10:00:00+01:00",
            "evidence_excerpt": "Official page: Italian Opera Winter Masterclass, 4–9 January 2027, Nardò.",
            "date_context": ["4–9 January 2027 · Nardò, Puglia"],
        }
    def review(self):
        return {
            "candidate_id": "a1b2c3d4e5f6",
            "status": "confirmed_for_publication",
            "official_evidence_url": "https://academy.example/masterclass",
            "official_evidence_excerpt": "Official page confirms Italian Opera Winter Masterclass, 4–9 January 2027, Nardò.",
            "reviewed_at": "2026-12-07T12:00:00+01:00",
        }
    def test_confirmed_official_candidate_becomes_public_record(self):
        record = build_public_record(self.candidate(), self.review())
        self.assertEqual(record["publisher_status"], "official")
        self.assertEqual(record["review_status"], "verified")
        self.assertEqual(record["publication_status"], "published")
        self.assertEqual(record["evidence"][0]["url"], "https://academy.example/masterclass")
        self.assertNotIn("start_at", record)
        self.assertIn("以主办方原始页面为准", record["description_zh"])
    def test_third_party_candidate_cannot_be_published(self):
        candidate = self.candidate()
        candidate["publisher_status"] = "third_party"
        self.assertFalse(is_official_candidate(candidate))
        self.assertIsNone(build_public_record(candidate, self.review()))
    def test_confirmation_must_match_candidate_official_page(self):
        review = self.review()
        review["official_evidence_url"] = "https://unrelated.example/event"
        self.assertIsNone(build_public_record(self.candidate(), review))
    def test_workflow_uses_real_github_expressions_and_finalizes_after_deploy(self):
        workflow = (ROOT / ".github" / "workflows" / "publish-confirmed-masterclasses.yml").read_text(encoding="utf-8")
        self.assertNotIn(r"\${{", workflow)
        self.assertIn("${{ secrets.CF_ACCOUNT_ID }}", workflow)
        self.assertIn("Mark KV confirmations as published after Pages deployment succeeds", workflow)
        self.assertLess(workflow.index("uses: actions/deploy-pages@"), workflow.index("Mark KV confirmations as published"))

    def test_missing_evidence_cannot_be_published(self):
        review = self.review()
        review["official_evidence_excerpt"] = "short"
        self.assertIsNone(build_public_record(self.candidate(), review))

if __name__ == "__main__":
    unittest.main()
