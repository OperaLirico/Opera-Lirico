import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WorkflowSeparationTests(unittest.TestCase):
    def test_daily_source_refresh_does_not_run_for_frontend_or_opportunity_edits(self):
        workflow = (ROOT / ".github/workflows/daily-scrape-and-publish.yml").read_text(encoding="utf-8")
        self.assertIn("group: daily-source-refresh", workflow)
        self.assertIn("cancel-in-progress: false", workflow)
        self.assertIn('"data/sources.json"', workflow)
        self.assertIn('"scrape_sources.py"', workflow)
        self.assertNotIn('"app.js"', workflow)
        self.assertNotIn('"data/**"', workflow)
        # The daily refresh deploys its generated snapshot; Pages handles other site changes.
        self.assertIn("pages: write", workflow)
        self.assertIn("upload-pages-artifact", workflow)
        self.assertIn("group: github-pages-deploy", workflow)

    def test_pages_deploy_handles_site_content_without_running_scrapers(self):
        workflow = (ROOT / ".github/workflows/pages-deploy.yml").read_text(encoding="utf-8")
        # The deployment workflow intentionally uses paths-ignore rather than a
        # fragile site-file allowlist: every site change (including new CSS/JS
        # assets) must publish, while documentation-only changes stay excluded.
        self.assertIn("paths-ignore:", workflow)
        self.assertIn('"docs/**"', workflow)
        self.assertIn('"skills/**"', workflow)
        self.assertIn('".agents/**"', workflow)
        self.assertIn('"**/*.md"', workflow)
        self.assertIn('".github/**"', workflow)
        self.assertIn('"data/repertoire_candidates.json"', workflow)
        self.assertIn('"data/masterclass_candidates.json"', workflow)
        self.assertIn("group: github-pages-deploy", workflow)
        self.assertRegex(workflow, r"actions/deploy-pages@(?:v5|[0-9a-f]{40})(?: # v5)?")
        self.assertNotIn("scrape_sources.py", workflow)
        self.assertNotIn("daily-source-refresh", workflow)



    def test_auto_publisher_waits_until_its_pages_artifact_is_visible(self):
        workflow = (ROOT / ".github/workflows/auto-publish-official-events.yml").read_text(encoding="utf-8")
        self.assertLess(workflow.index("git rebase origin/main"), workflow.index("node scripts/build-public.mjs"))
        self.assertLess(workflow.index("node scripts/build-public.mjs"), workflow.index("node scripts/check-public.mjs"))
        self.assertLess(workflow.index("node scripts/check-public.mjs"), workflow.index("git push origin HEAD:main"))
        self.assertIn("Upload website", workflow)
        self.assertIn("Wait for Pages artifact metadata", workflow)
        self.assertIn('select(.name == "github-pages" and .expired == false)', workflow)
        self.assertLess(workflow.index("Wait for Pages artifact metadata"), workflow.index("Deploy website"))

    def test_health_check_only_probes_current_ops_routes_and_accepts_archived_records(self):
        health = (ROOT / "system_health_check.py").read_text(encoding="utf-8")
        worker = (ROOT / "ops-dashboard/worker.js").read_text(encoding="utf-8")
        self.assertIn('"/api/discovery/coverage"', health)
        self.assertNotIn('"/api/masterclasses/candidates"', health)
        self.assertIn('if item.get("publication_status") not in {"published", "archived"}', health)
        self.assertIn("/api/discovery/coverage", worker)

    def test_weekly_coverage_has_independent_concurrency(self):
        workflow = (ROOT / ".github/workflows/weekly-source-coverage.yml").read_text(encoding="utf-8")
        self.assertIn("group: weekly-source-coverage-${{ github.event_name }}", workflow)
        self.assertNotIn("group: auditions-data-and-pages", workflow)

    def test_weekly_discovery_has_independent_concurrency(self):
        workflow = (ROOT / ".github/workflows/weekly-source-discovery.yml").read_text(encoding="utf-8")
        self.assertIn("group: weekly-source-discovery", workflow)
        self.assertNotIn("group: auditions-data-and-pages", workflow)


if __name__ == "__main__":
    unittest.main()
