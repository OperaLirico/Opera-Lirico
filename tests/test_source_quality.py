import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import audit_opportunity_quality as audit
import run_conservatori as schools
import scrape_conservatori as collector

import grow_sources
import scrape_sources


class PreserveLastGoodTests(unittest.TestCase):
    def test_failed_refresh_keeps_previous_extract(self):
        previous = {
            "number": 1,
            "source": "Opera House",
            "url": "https://example.org/auditions",
            "status": "ok",
            "checked_at": "2026-11-09T10:00:00+01:00",
            "relevant_lines": ["Audizioni per cantanti lirici"],
            "relevant_links": [{"text": "Bando ufficiale", "url": "https://example.org/bando.pdf"}],
            "consecutive_failures": 0,
        }
        failed = {
            "number": 1,
            "source": "Opera House",
            "url": "https://example.org/auditions",
            "status": "http_error",
            "http_status": 403,
            "title": "",
            "relevant_lines": [],
            "relevant_links": [],
            "error": "HTTP 403",
        }
        result = scrape_sources.preserve_last_good(
            previous, failed, "2026-11-10T10:00:00+01:00"
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["relevant_lines"], previous["relevant_lines"])
        self.assertEqual(result["relevant_links"], previous["relevant_links"])
        self.assertTrue(result["stale"])
        self.assertEqual(result["last_attempt_http_status"], 403)
        self.assertEqual(result["consecutive_failures"], 1)
        self.assertEqual(result["checked_at"], previous["checked_at"])

    def test_extract_relevant_links_preserves_absolute_targets_and_excludes_noise(self):
        html = b"""<html><body>
          <a href="/uploads/2026/bando.pdf">Bando di selezione</a>
          <a href="https://example.org/application">Modulo domanda online</a>
          <a href="/privacy.pdf">Informativa privacy</a>
          <a href="javascript:void(0)">Audizioni</a>
          <a href="/uploads/2026/bando.pdf">Bando di selezione</a>
        </body></html>"""
        links, total, truncated = scrape_sources.extract_relevant_links(
            html, "https://example.org/audizioni/"
        )
        self.assertEqual(total, 2)
        self.assertFalse(truncated)
        self.assertEqual(
            {item["url"] for item in links},
            {"https://example.org/uploads/2026/bando.pdf", "https://example.org/application"},
        )

    def test_extract_relevant_links_uses_accessible_labels_for_icon_only_links(self):
        html = b"""<html><body>
          <a href="/apply/123" aria-label="Download audition application form" title="Official application"></a>
        </body></html>"""
        links, total, truncated = scrape_sources.extract_relevant_links(
            html, "https://example.org/audizioni/"
        )
        self.assertEqual(total, 1)
        self.assertFalse(truncated)
        self.assertEqual(links[0]["url"], "https://example.org/apply/123")
        self.assertEqual(links[0]["aria_label"], "Download audition application form")
        self.assertEqual(links[0]["title"], "Official application")

    def test_extract_relevant_links_classifies_documents_and_external_application_forms(self):
        html = b"""<html><body>
          <a href="/download/bando-2027.pdf" rel="noopener">Scarica il bando</a>
          <a href="//forms.example.net/apply/123" target="_blank"
             aria-label="Online application form"> </a>
          <a href="/audizioni/#details">Dettagli audizioni</a>
          <a href="/privacy.pdf">Informativa privacy</a>
        </body></html>"""
        links, total, truncated = scrape_sources.extract_relevant_links(
            html, "https://www.example.org/audizioni/"
        )
        by_type = {item["link_type"]: item for item in links}
        self.assertEqual(total, 3)
        self.assertFalse(truncated)
        self.assertIn("official_document", by_type)
        self.assertEqual(by_type["official_document"]["host"], "www.example.org")
        self.assertTrue(by_type["official_document"]["same_host"])
        self.assertEqual(by_type["official_document"]["rel"], "noopener")
        self.assertIn("application", by_type)
        self.assertEqual(by_type["application"]["host"], "forms.example.net")
        self.assertFalse(by_type["application"]["same_host"])
        self.assertEqual(
            by_type["application"]["aria_label"], "Online application form"
        )
        self.assertIn("notice", by_type)

    def test_extract_relevant_links_deduplicates_fragment_variants(self):
        html = b"""<html><body>
          <a href="/bando/2027.pdf#page=1">Bando ufficiale</a>
          <a href="/bando/2027.pdf#page=2">Bando ufficiale - seconda pagina</a>
        </body></html>"""
        links, total, truncated = scrape_sources.extract_relevant_links(
            html, "https://example.org/"
        )
        self.assertEqual(total, 1)
        self.assertFalse(truncated)
        self.assertEqual(len(links), 1)

    def test_extract_relevant_links_reports_truncation_instead_of_silently_dropping(self):
        html = ("<html><body>" + "".join(
            f'<a href="/bando-{i}.pdf">Bando {i}</a>' for i in range(1010)
        ) + "</body></html>").encode()
        links, total, truncated = scrape_sources.extract_relevant_links(html, "https://example.org/")
        self.assertEqual(total, 1010)
        self.assertEqual(len(links), 1000)
        self.assertTrue(truncated)

    def test_successful_refresh_replaces_snapshot_and_resets_failures(self):
        previous = {"status": "ok", "consecutive_failures": 3}
        current = {
            "number": 1,
            "status": "ok",
            "title": "New notice",
            "relevant_lines": ["Audizioni per tenori"],
        }
        result = scrape_sources.preserve_last_good(
            previous, current, "2026-11-10T10:00:00+01:00"
        )
        self.assertFalse(result["stale"])
        self.assertEqual(result["consecutive_failures"], 0)
        self.assertEqual(result["last_success_at"], "2026-11-10T10:00:00+01:00")

    def test_first_failure_is_recorded_without_inventing_snapshot(self):
        current = {"status": "error", "error": "timeout", "relevant_lines": []}
        result = scrape_sources.preserve_last_good(
            None, current, "2026-11-10T10:00:00+01:00"
        )
        self.assertTrue(result["stale"])
        self.assertEqual(result["last_attempt_status"], "error")
        self.assertEqual(result["relevant_lines"], [])

    def test_voice_related_audition_passes_to_review_queue(self):
        probe = {
            "status": "ok",
            "source": "Opera competition",
            "title": "International opera singing competition",
            "relevant_lines": [
                "Concorso internazionale di canto lirico",
                "Audizioni per soprano e tenore",
                "Application deadline 30 November 2026",
            ],
        }
        self.assertIsNone(
            grow_sources.candidate_rejection_reason(probe, "https://example.org/competition")
        )

    def test_instrument_only_audition_is_rejected(self):
        probe = {
            "status": "ok",
            "source": "Orchestra competition",
            "title": "Concorso 2026 - Primo Oboe",
            "relevant_lines": [
                "Concorso per primo oboe",
                "Audizione per strumentisti",
                "Prova finale il 15 dicembre 2026",
            ],
        }
        self.assertEqual(
            grow_sources.candidate_rejection_reason(probe, "https://example.org/oboe"),
            "non_vocal_role_only",
        )

    def test_actor_only_casting_is_rejected_even_on_an_opera_page(self):
        probe = {
            "status": "ok",
            "source": "Opera theatre",
            "title": "Audizioni per attori e attrici",
            "relevant_lines": [
                "Audizioni per attori e attrici per una nuova produzione",
                "Selezione per ruoli teatrali",
                "La produzione è realizzata da un teatro d'opera",
            ],
        }
        self.assertEqual(
            grow_sources.candidate_rejection_reason(probe, "https://example.org/auditions"),
            "non_vocal_role_only",
        )

    def test_instrument_notice_is_rejected_even_with_generic_opera_context(self):
        probe = {
            "status": "ok",
            "source": "Orchestra",
            "title": "Concorso per primo oboe",
            "relevant_lines": [
                "Audizione per primo oboe nell'orchestra del teatro d'opera",
                "La produzione operistica prevede prove orchestrali",
                "Domanda di partecipazione al concorso strumentale",
            ],
        }
        self.assertEqual(
            grow_sources.candidate_rejection_reason(probe, "https://example.org/oboe"),
            "non_vocal_role_only",
        )

    def test_legacy_irrelevant_sources_are_flagged_not_removed(self):
        item = {
            "source": "Orchestra competition",
            "title": "Concorso Primo Oboe",
            "status": "ok",
            "relevant_lines": ["Audizione per oboe", "Concorso strumentale"],
        }
        status, reason = grow_sources.legacy_relevance_status(item)
        self.assertEqual(status, "irrelevant_candidate")
        self.assertEqual(reason, "non_vocal_role_only")
        self.assertEqual(item["source"], "Orchestra competition")

    def test_legacy_vocal_source_still_requires_publisher_review(self):
        item = {
            "source": "Opera competition",
            "title": "Concorso internazionale di canto",
            "status": "ok",
            "relevant_lines": ["Audizioni per soprano e tenore"],
        }
        status, reason = grow_sources.legacy_relevance_status(item)
        self.assertEqual(status, "needs_review")
        self.assertEqual(reason, "vocal_signal_found_but_publisher_not_verified")

    def test_review_labels_survive_successful_refresh(self):
        previous = {
            "review_status": "legacy_unreviewed",
            "publisher_status": "unverified",
            "auto_review_status": "irrelevant_candidate",
            "auto_review_reason": "non_vocal_role_only",
            "auto_review_checked_at": "2026-11-11T09:00:00+01:00",
        }
        fresh = {"status": "ok", "title": "Updated page"}
        result = grow_sources.carry_review_metadata(fresh, previous)
        self.assertEqual(result["review_status"], "legacy_unreviewed")
        self.assertEqual(result["publisher_status"], "unverified")
        self.assertEqual(result["auto_review_status"], "irrelevant_candidate")
        self.assertEqual(result["auto_review_reason"], "non_vocal_role_only")
        self.assertEqual(result["auto_review_checked_at"], "2026-11-11T09:00:00+01:00")

    def test_evidence_based_audit_survives_refresh_and_is_not_overwritten(self):
        checked_at = "2026-11-12T11:49:52+01:00"
        previous = {
            "review_status": "legacy_unreviewed",
            "publisher_status": "official",
            "auto_review_status": "needs_review",
            "auto_review_reason": "music_project_proposal_not_individual_audition",
            "auto_review_checked_at": checked_at,
            "audit_method": "evidence_based",
            "audit_date": "2026-11-12",
            "relevance_status": "uncertain",
            "confidence": "medium",
            "evidence_urls": ["https://example.org/official-call"],
            "audit_evidence": [{
                "url": "https://example.org/official-call",
                "page_title": "Official call",
                "excerpt": "Music project proposals only.",
                "checked_at": checked_at,
            }],
            "review_notes": "Keep for review; do not activate.",
            "production_activation": False,
        }
        fresh = {
            "status": "ok",
            "title": "Updated page",
            "relevant_lines": ["Audizioni per soprano e tenore"],
        }
        result = grow_sources.carry_review_metadata(fresh, previous)
        grow_sources.apply_legacy_review(result, checked_at="2026-11-13T09:00:00+01:00")
        self.assertEqual(result["auto_review_status"], "needs_review")
        self.assertEqual(result["auto_review_checked_at"], checked_at)
        self.assertEqual(result["audit_method"], "evidence_based")
        self.assertEqual(result["evidence_urls"], previous["evidence_urls"])
        self.assertEqual(result["audit_evidence"], previous["audit_evidence"])
        self.assertFalse(result["production_activation"])

    def test_unaudited_legacy_entries_still_receive_heuristic_screening(self):
        item = {
            "source": "Theatre casting",
            "title": "Audizioni attori",
            "status": "ok",
            "relevant_lines": ["Selezione per attori e attrici"],
        }
        grow_sources.apply_legacy_review(item, checked_at="2026-11-12T11:49:52+01:00")
        self.assertEqual(item["auto_review_status"], "irrelevant_candidate")
        self.assertEqual(item["audit_method"], "heuristic")

    def test_generic_actor_casting_is_rejected(self):
        probe = {
            "status": "ok",
            "source": "Casting",
            "title": "Audizioni attori e attrici",
            "relevant_lines": [
                "Audizioni per attori",
                "Candidature aperte",
                "Selezione per spettacolo teatrale",
            ],
        }
        self.assertEqual(
            grow_sources.candidate_rejection_reason(probe, "https://example.org/casting"),
            "non_vocal_role_only",
        )



class SnapshotGuardTests(unittest.TestCase):
    def setUp(self):
        self.home = "https://example.org/"
        self.before = "2026-12-29T15:00:00+01:00"
        self.now = "2026-12-30T15:00:00+01:00"
        self.old = dict(number=4, city="Bologna", school="Martini", title="Ammissioni",
                        url=self.home + "ammissioni/", documents=["bando.pdf"],
                        status="ok", checked_at=self.before, discovered=True)
        self.wait = dict(self.old, title="One moment, please...", url=self.home,
                         checked_at=self.now, http_status=200, documents=[])

    def test_staff_elections_and_work_study_are_not_entrance_exams(self):
        genuine = "Esami di ammissione al triennio di canto il 12 marzo 2027"
        notices = ["Decreto Presidenziale n. 7 del 14.11.2025 Indizione elezioni del Direttore triennio 2026.2029",
                   "Bando di selezione studenti per incarichi di collaborazione a tempo parziale 12 marzo 2027",
                   "Graduatoria studenti per collaborazioni studentesche 12 marzo 2027"]
        self.assertEqual(collector.extract_dates(notices + [genuine]), [genuine])
        self.assertEqual(collector.keyword_lines(notices + [genuine]), [genuine])

    def test_discovered_admin_links_and_documents_do_not_displace_admissions(self):
        from unittest.mock import Mock
        page = Mock()
        page.css.return_value.getall.return_value = [
            "/bando-di-collaborazione-a-tempo-parziale/", "/notizie/bandi-e-graduatorie",
            "/selezione-di-collaborazione-studentesche/", "/ammissioni/",
            "/bando-collaborazione%20a%20tempo%20parziale.pdf", "/bando-ammissioni.pdf"]
        self.assertEqual(collector.collect_candidates(page, self.home), [self.home+"ammissioni/"])
        self.assertEqual(collector.collect_documents(page, self.home), [self.home+"bando-ammissioni.pdf"])

    def test_challenge_does_not_replace_or_redate_an_admission(self):
        kept = schools.retain_school(self.old, self.wait)
        self.assertEqual(kept["last_attempt_status"], "access_challenge")
        self.assertEqual(kept["last_attempt_at"], self.now)
        self.assertTrue(kept["cached"])
        for key in ("title", "url", "documents", "checked_at"):
            self.assertEqual(kept[key], self.old[key])
        self.assertEqual(schools.retain_school(kept, self.wait), kept)
        fresh = dict(self.old, title="Nuovo bando", checked_at=self.now)
        self.assertEqual(schools.retain_school(kept, fresh), fresh)

    def test_school_identity_cross_origin_and_non_admission_refused(self):
        for other in (None, self.wait, dict(self.old, school="Other"), dict(self.old, number=9),
                      dict(self.old, url=self.home+"collaborazione/"), dict(self.old, discovered=False),
                      dict(self.old, url="https://other.example/ammissioni/")):
            with self.subTest(other=other):
                row = schools.retain_school(other, self.wait)
                self.assertEqual(row["status"], "access_challenge")
                self.assertFalse(row["title"] or row["documents"] or row.get("cached"))

    def test_no_parsing_or_following_links_on_blocked_landing(self):
        with patch.object(collector.time, "sleep"), patch.object(collector, "fetch_page",
                return_value=(200, "Just a moment...", [], object())), patch.object(collector, "collect_candidates") as follow:
            row = collector.scrape_entry((4, "Bologna", "Martini", self.home))
            self.assertEqual(row["status"], "access_challenge")
            follow.assert_not_called()

    def test_blocked_admissions_child_cannot_replace_admissions_with_empty_home(self):
        with patch.object(collector.time, "sleep"), patch.object(collector, "fetch_page",
                side_effect=[(200, "School", [], object()), (200, "Just a moment...", [], object())]), \
                patch.object(collector, "collect_candidates", return_value=[self.old["url"]]), \
                patch.object(collector, "collect_documents", return_value=[]):
            row = collector.scrape_entry((4, "Bologna", "Martini", self.home))
            self.assertEqual(row["status"], "access_challenge")
            self.assertEqual(schools.retain_school(self.old, row)["documents"], ["bando.pdf"])

    def test_source_cache_rejects_reused_number_changed_url_and_old_placeholder(self):
        old = dict(number=1, source="Theatre", url=self.home, checked_at=self.before,
                   status="ok", title="Bandi", relevant_lines=["Canto"])
        waiting = dict(old, title="One moment, please...", checked_at=self.now, last_success_at=self.now)
        for previous in [None, dict(old, url=self.home+"else"), dict(old, source="Else"), waiting]:
            row = scrape_sources.preserve_last_good(previous, waiting, self.now)
            self.assertEqual(row["status"], "access_challenge")
            self.assertNotIn("last_success_at", row)
            self.assertEqual(row["relevant_lines"], [])
        row = scrape_sources.preserve_last_good(old, waiting, self.now)
        self.assertTrue(row["stale"])
        self.assertEqual(row["checked_at"], self.before)
        self.assertEqual(row["last_attempt_status"], "access_challenge")

    def test_extra_sources_never_harvest_verification_pages(self):
        with patch.object(scrape_sources.Fetcher, "get") as fetch:
            fetch.return_value.status = 200
            fetch.return_value.css.return_value.get.return_value = "Just a moment..."
            fetch.return_value.get_all_text.return_value = "Bando"
            page = grow_sources.fetch(self.home)
            self.assertEqual(page["status"], "access_challenge")
            self.assertIsNone(page["response"])

    def test_independent_gate_detects_wrong_success_and_redated_cache(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"sources.json").write_text("[]")
            for bad in [self.wait, dict(self.old, cached=True, last_attempt_status="access_challenge",
                                        last_attempt_at=self.before)]:
                (root/"conservatori.json").write_text(json.dumps({"items": [bad]}))
                with self.assertRaisesRegex(ValueError, "conservatori#4"):
                    audit.check_source_snapshots(root)
            good = schools.retain_school(self.old, self.wait)
            (root/"conservatori.json").write_text(json.dumps({"items": [good]}))
            audit.check_source_snapshots(root)


if __name__ == "__main__":
    unittest.main()
