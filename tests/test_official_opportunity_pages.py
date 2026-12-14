import unittest

from extract_official_opportunity_pages import BATCH_SIZE, classify_page, extract_html_page, extraction_start_index, is_currently_reviewed, merge_page_reviews, rotating_batch_advance, run_extraction, select_page_batch


class OfficialPageExtractionTests(unittest.TestCase):
    def test_extracts_title_description_and_visible_text(self):
        html = """
        <html><head><title>Audizioni per cantanti lirici</title>
        <meta name="description" content="Selezione per soprani e tenori"></head>
        <body><nav>Menu</nav><h1>Audizioni 2027</h1>
        <p>Selezione per soprano, tenore e baritono.</p>
        <script>ignore this script</script></body></html>
        """
        page = extract_html_page(html)
        self.assertEqual(page["title"], "Audizioni per cantanti lirici")
        self.assertIn("Selezione per soprani", page["meta_description"])
        self.assertIn("soprano", page["text"])
        self.assertNotIn("ignore this script", page["text"])
        self.assertNotIn("Menu", page["text"])

    def test_extracts_related_vocal_announcement_links_from_main_content_only(self):
        html = """
        <html><head><title>Student orchestra collaboration</title></head>
        <body>
          <main>
            <article>
              <h1>Student collaboration notice</h1>
              <a href="/bando-audizione-cantanti-esterni">Bando di AUDIZIONE per cantanti lirici esterni</a>
            </article>
          </main>
          <aside>
            <a href="/sidebar-audizione-cantanti">Bando di AUDIZIONE per cantanti lirici</a>
          </aside>
        </body></html>
        """
        result = extract_html_page(html, "https://example.it/student-notice")
        self.assertEqual(result["related_announcement_links"], [{
            "url": "https://example.it/bando-audizione-cantanti-esterni",
            "anchor_text": "Bando di AUDIZIONE per cantanti lirici esterni",
        }])

    def test_extracts_same_site_pdf_links_but_not_external_or_image_assets(self):
        html = """
        <html><body><main>
          <a href="/files/bando-canto-2027.pdf">Scarica il bando PDF</a>
          <a href="https://other.example/files/rules.pdf">Regolamento PDF</a>
          <a href="/uploads/masterclass-canto.jpg">Locandina</a>
        </main></body></html>
        """
        page = extract_html_page(html, "https://www.example.it/news/audizioni")
        self.assertEqual(page["pdf_links"], ["https://www.example.it/files/bando-canto-2027.pdf"])

    def test_prefers_main_article_and_excludes_sidebar_noise(self):
        html = """
        <html><body>
          <header><h1>Menu Canto Masterclass</h1></header>
          <main><article class="entry-content">
            <h1>Avviso amministrativo generale</h1>
            <p>La segreteria comunica gli orari di apertura.</p>
          </article><aside>Masterclass per pianoforte e canto lirico</aside></main>
          <footer>Audizioni per soprani e tenori</footer>
        </body></html>
        """
        page = extract_html_page(html)
        self.assertIn("orari di apertura", page["text"])
        self.assertNotIn("Masterclass", page["text"])
        self.assertNotIn("Audizioni", page["text"])
        classification = classify_page(page["title"] or page["heading"], page["meta_description"], page["text"], "https://example.it/news")
        self.assertEqual(classification["classification"], "not_vocal")

    def test_classifies_voice_and_opportunity_signals(self):
        result = classify_page(
            "Audizioni per cantanti lirici",
            "Bando per soprani e tenori",
            "Selezione aperta per canto lirico, audizioni a giugno 2027",
            "https://example.it/audizioni-canto",
        )
        self.assertEqual(result["classification"], "potential_vocal_opportunity")
        self.assertTrue(result["has_voice_signal"])
        self.assertTrue(result["has_opportunity_signal"])

    def test_separates_application_deadline_from_event_date(self):
        result = classify_page(
            "Bando per cantanti lirici",
            "",
            "Le domande devono pervenire entro il 15 gennaio 2027. "
            "Le audizioni si terranno il 20 febbraio 2027.",
            "https://example.it/bando-cantanti",
        )
        roles = {row["date"]: row["role"] for row in result["date_mentions"]}
        self.assertEqual(roles["2027-01-15"], "application_deadline")
        self.assertEqual(roles["2027-02-20"], "event_date")
        self.assertEqual(result["application_deadline_candidates"], ["2027-01-15"])
        self.assertEqual(result["classified_event_date_candidates"], ["2027-02-20"])

    def test_date_roles_do_not_leak_across_adjacent_archive_items(self):
        result = classify_page(
            "Archivio bandi",
            "",
            "Bando 2024, scadenza ore 12 del 24 febbraio 2024. "
            "ConservatorioMon 2026-06-25T09:13:04+01:00. "
            "Bando di audizione per cantanti esterni, scadenza 17 dicembre 2026. "
            "Le audizioni si terranno il 20 febbraio 2027.",
            "https://example.it/archivio",
        )
        roles = {row["date"]: row["role"] for row in result["date_mentions"]}
        self.assertEqual(roles["2026-06-25"], "unknown")
        self.assertEqual(roles["2026-12-17"], "application_deadline")
        self.assertEqual(roles["2027-02-20"], "event_date")

    def test_excludes_orchestra_recruitment_without_singer_specific_signal(self):
        result = classify_page(
            "Bando selezione orchestra esterni",
            "",
            "Selezione per orchestra e musicisti. Le prove includono esercizi di canto.",
            "https://example.it/bando-orchestra",
        )
        self.assertEqual(result["classification"], "excluded_instrumental_only")

    def test_keeps_orchestra_context_when_singers_are_explicit(self):
        result = classify_page(
            "Audizioni per tenori con orchestra",
            "",
            "Bando per cantanti lirici: selezione di tenori e soprani.",
            "https://example.it/audizioni-tenori",
        )
        self.assertEqual(result["classification"], "potential_vocal_opportunity")

    def test_excludes_teacher_recruitment(self):
        result = classify_page(
            "Bando docenti AFAM canto",
            "",
            "Reclutamento personale docente per incarico di insegnamento canto",
            "https://example.it/bando-docenti",
        )
        self.assertEqual(result["classification"], "excluded_faculty_admin")

    def test_extractor_version_resets_rotation_for_reprocessing(self):
        self.assertEqual(extraction_start_index({"extractor_version": 2, "next_page_index": 48}), 0)
        self.assertEqual(extraction_start_index({"extractor_version": 3, "next_page_index": 48}), 0)
        self.assertEqual(extraction_start_index({"extractor_version": 4, "next_page_index": 48}), 0)
        self.assertEqual(extraction_start_index({"extractor_version": 5, "next_page_index": 48}), 48)

    def test_generic_meta_description_cannot_create_a_false_positive(self):
        result = classify_page(
            "Bando Erasmus mobilita",
            "Masterclass per tenori e soprani",
            "Avviso per la mobilita internazionale degli studenti e la presentazione delle domande Erasmus.",
            "https://example.it/erasmus",
        )
        self.assertEqual(result["classification"], "not_vocal")

    def test_rotation_cursor_advances_only_for_general_queue_pages(self):
        selected = [
            {"url": "https://example.it/files/bando.pdf", "_selected_as_priority": True},
            {"url": "https://example.it/audizioni-canto-2027", "_selected_as_priority": True},
            {"url": "https://example.it/news/general", "_selected_as_priority": False},
        ]
        self.assertEqual(rotating_batch_advance(selected), 1)

    def test_only_successfully_processed_pages_are_skipped(self):
        self.assertTrue(is_currently_reviewed({
            "extractor_version": 5, "fetch_status": "ok",
        }))
        self.assertTrue(is_currently_reviewed({
            "extractor_version": 5, "fetch_status": "blocked_by_robots",
        }))
        self.assertFalse(is_currently_reviewed({
            "extractor_version": 5, "fetch_status": "fetch_error",
        }))
        self.assertFalse(is_currently_reviewed({
            "extractor_version": 5, "fetch_status": "robots_unavailable",
        }))
        self.assertFalse(is_currently_reviewed({
            "extractor_version": 3, "fetch_status": "ok",
        }))

    def test_rotating_page_batch_is_bounded_and_wraps(self):
        items = [{"url": str(i)} for i in range(5)]
        batch = select_page_batch(items, 4, 3)
        self.assertEqual([row["url"] for row in batch], ["4", "0", "1"])

    def test_prioritizes_unreviewed_pdfs_and_singer_pages(self):
        items = [
            {"url": "https://example.it/news/general"},
            {"url": "https://example.it/files/old.pdf", "evidence_type": "official_page_pdf_link"},
            {"url": "https://example.it/bandi/audizioni-canto-2027"},
            {"url": "https://example.it/files/new.pdf", "evidence_type": "official_page_pdf_link", "last_seen_at": "2026-12-03T10:00:00+01:00"},
            {"url": "https://example.it/masterclass-canto-2027"},
            {"url": "https://example.it/news/other"},
        ]
        batch = select_page_batch(
            items, 0, 4,
            reviewed_urls={"https://example.it/files/old.pdf"},
        )
        self.assertEqual(batch[0]["url"], "https://example.it/files/new.pdf")
        self.assertIn("audizioni-canto", batch[1]["url"])
        self.assertEqual(len(batch), 4)
        self.assertEqual(len({row["url"] for row in batch}), 4)

    def test_default_batch_size_increases_backlog_throughput(self):
        self.assertEqual(BATCH_SIZE, 72)
        items = [{"url": f"https://example.it/page/{index}"} for index in range(90)]
        self.assertEqual(len(select_page_batch(items, 0, BATCH_SIZE)), 72)

    def test_invalid_batch_size_is_rejected_before_io(self):
        with self.assertRaises(ValueError):
            run_extraction(0)

    def test_reviewed_page_persists_extractor_version_for_future_deduplication(self):
        incoming = [{
            "url": "https://example.it/audizione",
            "extracted_at": "2026-12-06T10:00:00+01:00",
            "last_seen_at": "2026-12-06T10:00:00+01:00",
            "extractor_version": 5,
            "review_status": "pending_source_verification",
            "publication_status": "not_publishable",
        }]
        merged = merge_page_reviews([], incoming)
        reviewed_urls = {
            row.get("url", "")
            for row in merged
            if int(row.get("extractor_version", 0) or 0) >= 4
        }
        self.assertIn("https://example.it/audizione", reviewed_urls)

    def test_fetch_error_does_not_invalidate_prior_approval(self):
        existing = [{
            "url": "https://example.it/audizione", "content_sha256": "same",
            "review_status": "approved", "publication_status": "published",
        }]
        incoming = [{
            "url": "https://example.it/audizione", "fetch_status": "fetch_error",
            "extracted_at": "2026-12-03T10:00:00+01:00", "last_seen_at": "2026-12-03T10:00:00+01:00",
        }]
        merged = merge_page_reviews(existing, incoming)
        self.assertEqual(merged[0]["review_status"], "approved")
        self.assertEqual(merged[0]["publication_status"], "published")
        self.assertEqual(merged[0]["content_sha256"], "same")

    def test_changed_page_invalidates_prior_approval(self):
        existing = [{
            "url": "https://example.it/audizione", "content_sha256": "old",
            "review_status": "approved", "publication_status": "published",
        }]
        incoming = [{
            "url": "https://example.it/audizione", "content_sha256": "new",
            "extracted_at": "2026-12-03T10:00:00+01:00", "last_seen_at": "2026-12-03T10:00:00+01:00",
            "review_status": "pending_source_verification", "publication_status": "not_publishable",
        }]
        incoming[0]["content_excerpt"] = "x" * 1000
        merged = merge_page_reviews(existing, incoming)
        self.assertEqual(merged[0]["review_status"], "needs_re_review")
        self.assertEqual(merged[0]["publication_status"], "not_publishable")
        self.assertEqual(len(merged[0]["content_excerpt"]), 700)



    def test_official_opportunity_seed_file_has_unique_pages_and_known_domains(self):
        import json
        from pathlib import Path
        seed = json.loads((Path(__file__).resolve().parents[1] / "data" / "italy_official_opportunity_seeds.json").read_text(encoding="utf-8"))
        domains = {row["domain"] for row in seed["sources"]}
        urls = [row["url"] for row in seed["pages"]]
        self.assertGreaterEqual(len(seed["sources"]), 6)
        self.assertGreaterEqual(len(urls), 8)
        self.assertEqual(len(urls), len(set(urls)))
        self.assertTrue(all(row["source_domain"] in domains for row in seed["pages"]))

if __name__ == "__main__":
    unittest.main()
