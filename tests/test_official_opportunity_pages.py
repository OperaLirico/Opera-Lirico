import unittest

from extract_official_opportunity_pages import BATCH_SIZE, classify_page, extract_html_page, extraction_start_index, is_currently_reviewed, merge_page_reviews, rotating_batch_advance, run_extraction, select_page_batch


class OfficialPageExtractionTests(unittest.TestCase):
    def test_related_student_prize_does_not_turn_lesson_into_call(self):
        url = "https://conservatorio.tn.it/lezioni/"
        html = """<main><div class="block-content"><h1>Inizio lezioni</h1>
          <p>Calendario lezioni di tecnica vocale per il biennio.</p></div>
          <div class="block-students"><h2>Storie di studenti</h2>
          <a href="/premio-canto/">Premio di canto</a></div>
          <div class="block-sedi">Le nostre sedi</div></main>"""
        page = extract_html_page(html, url)
        self.assertEqual(page["heading"], "Inizio lezioni")
        self.assertNotIn("Premio", page["text"])
        self.assertNotIn("sedi", page["text"])
        self.assertEqual(page["related_announcement_links"], [])
        self.assertEqual(classify_page(page["heading"], "", page["text"], url)["classification"],
                         "vocal_reference")
        self.assertIn("Premio", extract_html_page(html, "https://other.example/")["text"])
        self.assertIn("Premio", extract_html_page("<main>Premio di canto</main>", url)["text"])

    def test_award_recipient_and_next_call_are_distinct(self):
        title = "Il Premio Musica 2026"
        story = "La soprano è stata insignita del prestigioso Premio Musica."
        self.assertEqual(classify_page(title, "", story, "")["classification"], "vocal_reference")
        self.assertEqual(classify_page(title, "", story + " Iscrizioni aperte per il nuovo bando.", "")["classification"],
                         "potential_vocal_opportunity")

    def test_no_notification_as_registration(self):
        from extract_official_opportunity_pages import classify_date_mentions
        dates = classify_date_mentions("Termine di scadenza per la presentazione delle domande di iscrizione è il giorno sabato 9 gennaio 2027. I nomi degli ammessi alla semifinale saranno comunicati entro il 30 gennaio 2027.")
        self.assertEqual([x["date"] for x in dates if x["role"] == "application_deadline"], ["2027-01-09"])

    def test_repertoire_changes_in_italian_are_not_application_deadlines(self):
        from extract_official_opportunity_pages import classify_date_mentions
        dates = classify_date_mentions(
            "Le domande d’iscrizione dovranno essere inviate entro le ore 23.59 del 20 gennaio 2027. "
            "Il programma deve essere presentato. Eventuali variazioni al programma presentato "
            "dovranno essere comunicate per iscritto entro il 23 gennaio 2027."
        )
        self.assertEqual([(x["date"], x["role"]) for x in dates], [
            ("2027-01-20", "application_deadline"),
            ("2027-01-23", "unknown"),
        ])

    def test_english_repertoire_deadline_does_not_hide_registration(self):
        from extract_official_opportunity_pages import classify_date_mentions
        for line in (
            "Submit your repertoire changes by 2027-01-23, but apply by 2027-01-20.",
            "The deadline for changes to the musical programme is 2027-01-23; "
            "applications close on 2027-01-20.",
            "Changes to the submitted repertoire are optional and applications close on 2027-01-20.",
            "Include the repertoire programme when you submit your application by 2027-01-20.",
            "Your application must include any changes to the repertoire and be submitted by 2027-01-20.",
            "Le modifiche al repertorio sono facoltative e le domande devono pervenire entro il 20 gennaio 2027.",
        ):
            with self.subTest(line=line):
                dates = classify_date_mentions(line)
                self.assertEqual(
                    [x["date"] for x in dates if x["role"] == "application_deadline"],
                    ["2027-01-20"],
                )
                if "2027-01-23" in line:
                    self.assertIn(("2027-01-23", "unknown"), [(x["date"], x["role"]) for x in dates])

    def test_homepage_navigation_stays_local(self):
        from extract_official_opportunity_pages import navigation_links
        html = '<nav><a href="/info#x">Ammissioni</a><a href="//other.it/ban">Bandi</a><a href="/info">Ammissioni</a></nav>'
        self.assertEqual([x["url"] for x in navigation_links(html,"https://a.it/")],["https://a.it/info"])

    def test_missing_feeds_and_retry_window(self):
        from datetime import datetime
        from extract_official_opportunity_pages import coverage_batch, cooling
        now = datetime.fromisoformat("2026-12-15T12:00:00+01:00")
        src = {"a.it": {"official_website":"https://a.it/"}}
        batch = coverage_batch([], src, {}, 1, now)
        self.assertTrue(batch[0]["monitor_only"])
        row = dict(fetch_status="fetch_error",last_seen_at="2026-12-15T10:00:00+01:00")
        self.assertFalse(coverage_batch([], src, {"https://a.it/":row}, 1, now))
        row["last_seen_at"]="2026-12-15T01:00:00+01:00"
        self.assertFalse(cooling(row, now))
        self.assertTrue(cooling(dict(row, fetch_error="HTTP 403"), now))
        self.assertTrue(cooling(dict(row, fetch_status="blocked_by_robots"), now))

    def test_robots_and_domain_failures_do_not_stop_other_pages(self):
        from unittest.mock import patch, Mock
        import extract_official_opportunity_pages as m
        robot = Mock()
        robot.can_fetch.side_effect = [False, True]
        rows = [{"url":"https://a.it/private"}, {"url":"https://a.it/public"}]
        with patch.object(m,"get_robots",return_value=(robot, "loaded")), patch.object(m,"DELAY",0), patch.object(m,"fetch_page") as fetch:
            result = m.fetch_domain(rows)
            fetch.assert_called_once_with(rows[1]["url"])
            self.assertIsNone(result[rows[0]["url"]][2])

    def test_outage_and_dry_run_leave_both_files_intact(self):
        import json
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        import extract_official_opportunity_pages as m
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            endpoints, reviews = root/"sources.json", root/"reviews.json"
            url = "https://a.it/bando"
            endpoints.write_text(json.dumps({"items":[{"url":url,"source_domain":"a.it"}]}))
            reviews.write_text('{"pages":[{"url":"https://a.it/old","fetch_status":"ok"}]}')
            original = (endpoints.read_bytes(), reviews.read_bytes())
            with patch.multiple(m, ENDPOINTS=endpoints, OUTPUT=reviews, ROOT=root, OPPORTUNITY_SEED_FILE=root/"absent"), patch.object(m,"fetch_domain") as fetch:
                fetch.return_value = {url:(None,"unavailable",None)}
                with self.assertRaises(RuntimeError):
                    m.run_extraction(1)
                self.assertEqual(original, (endpoints.read_bytes(),reviews.read_bytes()))
                body = b'<main><a href="/news.pdf">PDF</a></main>'
                fetch.return_value = {url:(True,"loaded",(body,200,"text/html",url,""))}
                self.assertEqual(m.run_extraction(1, dry_run=True)["pdf_links_discovered"],1)
                self.assertEqual(original, (endpoints.read_bytes(),reviews.read_bytes()))

    def test_discovery_health_catches_silent_stalls(self):
        from datetime import datetime, timezone, timedelta
        from system_health_check import check_discovery_freshness
        now = datetime.now(timezone.utc)
        record = {"pages":[{"fetch_status":"ok"}],"updated_at":now.isoformat()}
        check_discovery_freshness(record,now)
        with self.assertRaises(ValueError):
            check_discovery_freshness(record,now + timedelta(hours=49))
        with self.assertRaises(ValueError):
            check_discovery_freshness({**record, "pages":[]},now)

    def test_empty_batch_cannot_make_stale_discovery_look_fresh(self):
        from datetime import datetime, timezone, timedelta
        from system_health_check import check_discovery_freshness
        now = datetime.now(timezone.utc)
        record = {"pages":[{"fetch_status":"ok"}],"updated_at":now.isoformat(),
                  "runs":[{"pages_read":0, "started_at":now.isoformat()},
                          {"pages_read":4, "started_at":(now-timedelta(hours=60)).isoformat()}]}
        with self.assertRaises(ValueError):
            check_discovery_freshness(record,now)

    def test_extra_source_does_not_repeat_in_main_queue(self):
        import json, tempfile
        from pathlib import Path
        from unittest.mock import patch
        import extract_official_opportunity_pages as m
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            endpoints = root/"sources.json"
            endpoints.write_text(json.dumps({"sources":[{"domain":"a.it","official_website":"https://a.it/"}],
                "items":[{"url":"https://a.it/audizioni","source_domain":"a.it"},
                         {"url":"https://b.it/news","source_domain":"b.it"}]}))
            def fixture(rows):
                return {x["url"]:(True,"loaded",(b"<main>News</main>",200,"text/html",x["url"],"")) for x in rows}
            with patch.multiple(m,ENDPOINTS=endpoints,OUTPUT=root/"reviews",ROOT=root,OPPORTUNITY_SEED_FILE=root/"absent"), patch.object(m,"fetch_domain",side_effect=fixture):
                result=m.run_extraction(1,coverage_limit=1,dry_run=True)
                self.assertEqual(result["successful_domains"],2)

    def test_encode_pdf_url_once(self):
        from extract_official_opportunity_pages import request_url
        self.assertEqual(request_url("https://a.it/à b%20c.pdf?k=è&x=1#p"),
                         "https://a.it/%C3%A0%20b%20c.pdf?k=%C3%A8&x=1")

    def test_repeated_edits_keep_review_required(self):
        rows = [{"url":"u","review_status":"verified","content_sha256":"a"}]
        for digest in ("b","c"):
            rows = merge_page_reviews(rows,[{"url":"u","content_sha256":digest,"extracted_at":"2026-12-15"}])
            self.assertEqual(rows[0]["review_status"],"needs_re_review")

    def test_recovered_page_clears_error(self):
        rows = merge_page_reviews([{"url":"u","fetch_error":"timeout"}],
                                  [{"url":"u","fetch_status":"ok","extracted_at":"2026-12-15"}])
        self.assertNotIn("fetch_error",rows[0])

    def test_first_reads_preserve_rotation(self):
        rows = [{"url":f"https://a.it/{i}.pdf","source_domain":"a.it","_first_read":True} for i in range(90)]
        rows += [{"url":f"https://{i}.it/","source_domain":f"{i}.it","_uncovered":True,"_first_read":True} for i in range(15)]
        batch = select_page_batch(rows,0,72)
        self.assertEqual(len({x["url"] for x in batch}),72)
        self.assertEqual(len({x["source_domain"] for x in batch[:12]}),12)
        self.assertTrue(all(x.get("_uncovered") for x in batch[:12]))
        self.assertGreater(rotating_batch_advance(batch),0)
        self.assertEqual(len(select_page_batch(rows,0,1)),1)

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
        self.assertEqual(extraction_start_index({"extractor_version": 6, "next_page_index": 48}), 48)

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
            "extractor_version": 6, "fetch_status": "ok",
        }))
        self.assertTrue(is_currently_reviewed({
            "extractor_version": 6, "fetch_status": "blocked_by_robots",
        }))
        self.assertFalse(is_currently_reviewed({
            "extractor_version": 6, "fetch_status": "fetch_error",
        }))
        self.assertFalse(is_currently_reviewed({
            "extractor_version": 6, "fetch_status": "robots_unavailable",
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
            "extractor_version": 6,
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
