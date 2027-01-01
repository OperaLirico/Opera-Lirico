import json
import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from discover_masterclasses import canonical_url, has_future_date, is_already_published, make_candidate, preserve_review_state, slug


class MasterclassDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.source = {
            "id": "test-source",
            "name": "Test Academy",
            "url": "https://example.org/masterclasses",
            "publisher_status": "official",
            "source_type": "organizer",
        }

    def test_published_event_is_matched_against_candidate_evidence_not_only_title(self):
        candidate = {
            "source_url": "https://www.veniceoperaarts.com/index.php/masterclass",
            "title_hint": "Masterclass Canto Lirico Padova 2-5 Dicembre 2026",
            "evidence_excerpt": "02-05 December 2026 Padova. M° Simone Piazzola (baritone) and M° Alberto Bellio (pianist).",
            "date_context": ["Padova, 02-05 December 2026"],
        }
        published = {
            "source_url": "https://www.veniceoperaarts.com/index.php/masterclass",
            "title": "Masterclass internazionale di canto lirico — Simone Piazzola & Alberto Bellio",
            "teacher": "M° Simone Piazzola (baritone); M° Alberto Bellio (pianist)",
            "publisher_status": "official",
            "review_status": "verified",
            "publication_status": "published",
        }
        self.assertTrue(is_already_published(candidate, [published]))

        unrelated = {
            **candidate,
            "evidence_excerpt": "Masterclass with Elena Rossi, 12 January 2027.",
            "date_context": ["Elena Rossi, 12 January 2027"],
        }
        self.assertFalse(is_already_published(unrelated, [published]))

    def test_detects_vocal_masterclass(self):
        candidate = make_candidate(
            self.source,
            "https://example.org/course-2027",
            "Summer Vocal Masterclass 2027",
            "Opera singers, soprano, tenor. 12 July 2027. Applications open.",
            "2026-11-12T10:00:00+01:00",
        )
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["review_status"], "pending_automatic_publication")
        self.assertEqual(candidate["publication_status"], "not_published")
        self.assertIn("2027", candidate["date_signals"])

    def test_official_osimo_programme_uses_curated_title_and_month_first_dates(self):
        source = {
            **self.source,
            "id": "accademia-lirica-osimo",
            "url": "https://accademialiricaosimo.com/",
            "name": "Accademia d'Arte Lirica Osimo",
            "title_hint": "Accademia d'Arte Lirica Osimo 2026–2027 masterclass programme and applications",
        }
        text = (
            "During the 2026–2027 academic year, masterclasses for young opera singers "
            "will be organized. The schedule will be announced by December 10, 2026. "
            "Applications close January 7, 2027. Applicants submit three video-recorded arias."
        )
        candidate = make_candidate(
            source,
            "https://www.accademialiricaosimo.com/en/master-class/",
            "Master Class – Accademia Lirica Osimo",
            text,
            "2026-11-13T22:00:00+01:00",
        )
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["title_hint"], source["title_hint"])
        self.assertIn("January 7, 2027", candidate["date_signals"])
        self.assertTrue(any("Applications close January 7, 2027" in item for item in candidate["date_context"]))
        self.assertEqual(candidate["publisher_status"], "official")
        self.assertEqual(candidate["publication_status"], "not_published")

    def test_dashboard_describes_automatic_publication_not_manual_review(self):
        root = Path(__file__).resolve().parents[1]
        worker = (root / "ops-dashboard" / "worker.js").read_text(encoding="utf-8")
        self.assertIn("等待官方信息验证与自动发布规则匹配", worker)
        self.assertIn("无需逐条人工审核", worker)
        self.assertNotIn("仍需人工核验", worker)

    def test_collaborative_piano_programme_requires_current_official_evidence(self):
        src = dict(self.source, title_hint='Academy Pianist Program Italy · Summer program for collaborative pianists and vocal coaches')
        def lead(text):
            return make_candidate(src, src["url"], "Pianists", text, "2026-12-31T09:00:00+01:00")
        self.assertIsNone(lead("Collaborative Piano Studio, June 12, 2003."))
        candidate = lead("Collaborative Piano Studio, June 12, 2098.")
        self.assertEqual(candidate["disciplines"], ["opera_coaching", "collaborative_piano"])
        self.assertEqual(candidate["publication_status"], "not_published")
        previous = dict(source_url=src["url"], title="Academy Pianist Program Italy 2098",
                        review_status="verified", publication_status="published", publisher_status="official")
        self.assertTrue(is_already_published(candidate, [previous]))
        self.assertFalse(is_already_published(lead("Collaborative Piano Studio, June 12, 2099."), [previous]))

    def test_programme_menu_link_is_not_a_second_edition(self):
        import discover_masterclasses as dc
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from scrapling.parser import Selector
        url = 'https://academy.example/pianist-program-ita'
        page = Selector('<title>Pianist Program</title><a href="#apply">Pianists Program</a>'
                        '<a href="/summer">Summer Vocal Masterclass</a>')
        self.assertEqual(dc.extract_page(page, url)[2], [('Summer Vocal Masterclass', 'https://academy.example/summer')])
        source = dict(self.source, url=url, title_hint='Academy Pianist Program Italy · Summer program')
        published = dict(title='Academy Pianist Program Italy 2098', source_url=url,
                         start_at='2098-06-30', end_at='2098-08-01', publisher_status='official',
                         publication_status='published', review_status='verified')
        old = dict(candidate_id='entry', source_url=url, discovered_from=url, title_hint='Pianists Program',
                   review_status='pending_automatic_publication',
                   date_signals=['2098', 'June 30, 2098', 'August 1, 2098'])

        def refresh(row):
            with TemporaryDirectory() as tmp, patch.object(dc, 'CANDIDATES_PATH', Path(tmp)/'queue.json'), \
                    patch.object(dc, 'load_json', side_effect=[{'sources': [source]}, {'items': [row]}, {'items': [published]}]), \
                    patch.object(dc, 'fetch_allowed', return_value=(None, {'status':'http_error','http_status':403})):
                result = dc.discover()
                self.assertEqual(result['fetch_errors'][0]['url'], url)
                return result['items']

        self.assertEqual(refresh(old), [])
        self.assertEqual(len(refresh(dict(old, date_signals=['June 30, 2099', 'August 1, 2099']))), 1)
        self.assertEqual(len(refresh(dict(old, date_signals=['July 11, 2098']))), 1)
        self.assertEqual(refresh(dict(old, review_status='rejected'))[0]['review_status'], 'rejected')

    def test_piano_masterclass_enters_discovery_only(self):
        candidate = make_candidate(
            self.source,
            "https://example.org/piano",
            "Piano Masterclass 2027",
            "Masterclass for piano students and pianists.",
            "2026-11-12T10:00:00+01:00",
        )
        self.assertEqual(candidate["publication_status"], "not_published")
        self.assertIsNone(make_candidate(self.source, "https://example.org/cello",
            "Cello Masterclass 2027", "Masterclass for cello students.",
            "2026-11-12T10:00:00+01:00"))

    def test_rejects_vocal_course_without_masterclass_signal(self):
        candidate = make_candidate(
            self.source,
            "https://example.org/choir",
            "Choir auditions",
            "Auditions for tenor and bass singers.",
            "2026-11-12T10:00:00+01:00",
        )
        self.assertIsNone(candidate)

    def test_rejects_generic_academy_page_with_navigation_keywords(self):
        candidate = make_candidate(
            self.source,
            "https://example.org/",
            "Academy Home",
            "Masterclasses for opera singers and voice students. Applications for 2027.",
            "2026-11-12T10:00:00+01:00",
        )
        self.assertIsNone(candidate)

    def test_future_date_filter_rejects_expired_and_accepts_upcoming_dates(self):
        reference_day = date(2026, 11, 15)
        self.assertFalse(has_future_date("10 Novembre 2026", today=reference_day))
        self.assertTrue(has_future_date("30 Novembre 2026", today=reference_day))
        self.assertTrue(has_future_date("January 7, 2027", today=reference_day))
        self.assertFalse(has_future_date("October 1, 2026", today=reference_day))
        self.assertTrue(has_future_date("15 Novembre 2026", today=reference_day))
        self.assertTrue(has_future_date("16 Novembre 2026", today=reference_day))
        self.assertTrue(has_future_date("Vocal programme season 2027", today=reference_day))
        self.assertTrue(has_future_date("Academic year 2026–2027", today=reference_day))
        self.assertFalse(has_future_date("Archive programme season 2025", today=reference_day))

    def test_navigation_year_does_not_revive_past_courses(self):
        day = date(2026, 12, 23)
        for text in ("2027 Alida Ferrarini, Venezia masterclass 28 Luglio 2026",
                     "Masterclass Milano 2026, 27 febbraio 2026",
                     "2027 signup. April 15, 2026", "2027 18/12/2026",
                     "2027 31/02/2027"):
            self.assertFalse(has_future_date(text, day), text)
        self.assertTrue(has_future_date("Season 2026–2027", day))
        self.assertTrue(has_future_date("28 Luglio 2026. Next session 9 January 2027", day))

    def test_external_link_cannot_inherit_organizer_status(self):
        from discover_masterclasses import source_status
        for url in ["https://example.org.evil.invalid/class", "https://teacher.example.org/",
                    "https://example.org@external.invalid/class"]:
            candidate = make_candidate(self.source, url, "Vocal Masterclass",
                                       "Opera singers, soprano. 22 July 2099.", "2026-12-23")
            self.assertEqual(candidate["publisher_status"], "third_party")
        self.assertEqual(source_status("https://example.org", "https://www.example.org/page", "official"), "official")
        self.assertEqual(source_status("https://example.org", "https://example.org/", "third_party"), "third_party")

    def test_canonical_url_removes_fragment(self):
        self.assertEqual(
            canonical_url("https://example.org/masterclass#details"),
            "https://example.org/masterclass",
        )

    def test_ignores_generic_navigation_labels_and_uses_page_title(self):
        candidate = make_candidate(
            self.source,
            "https://example.org/course-2027",
            "Masterclass di Canto con Anna Rossi",
            "Opera singers, soprano and tenor. 12 July 2027. Applications open.",
            "2026-11-12T10:00:00+01:00",
            "Salta al contenuto",
        )
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["title_hint"], "Masterclass di Canto con Anna Rossi")

    def test_rejects_source_homepage_title(self):
        from discover_masterclasses import is_generic_candidate_title
        self.assertTrue(is_generic_candidate_title("WJ Opera Music Academy - Milano", "WJ Opera Music Academy"))
        self.assertTrue(is_generic_candidate_title("CONSERVATORIO", "Conservatorio di Musica Fausto Torrefranca"))

    def test_rejects_generic_listing_page_title(self):
        candidate = make_candidate(
            self.source,
            "https://example.org/masterclasses",
            "MASTERCLASS - Test Academy",
            "Masterclasses for opera singers and voice students. 12 July 2027.",
            "2026-11-12T10:00:00+01:00",
        )
        self.assertIsNone(candidate)

        em_dash_candidate = make_candidate(
            self.source,
            "https://example.org/masterclasses",
            "Masterclasses — Test Academy",
            "Masterclasses for opera singers and voice students. 12 July 2027.",
            "2026-11-12T10:00:00+01:00",
        )
        self.assertIsNone(em_dash_candidate)

    def test_skips_candidates_already_published_from_same_official_page(self):
        from discover_masterclasses import is_already_published
        candidate = {
            "source_url": "https://example.org/thomas-heyer",
            "title_hint": "Masterclass di Canto - Prof. Thomas Heyer",
        }
        published = [{
            "source_url": "https://example.org/thomas-heyer#details",
            "title": "Voce – Risonanza – Respiro: Masterclass di Canto",
            "teacher": "Prof. Thomas Heyer",
            "publisher_status": "official",
            "review_status": "verified",
            "publication_status": "published",
        }]
        self.assertTrue(is_already_published(candidate, published))

    def test_preserves_manual_review_state_and_timestamp_across_refreshes(self):
        fresh = {"title_hint": "Updated candidate", "checked_at": "2026-11-14T08:00:00+01:00"}
        previous = {
            "first_seen_at": "2026-11-12T08:00:00+01:00",
            "review_status": "rejected",
            "review_notes": "Application deadline has passed.",
            "reviewed_at": "2026-11-13T21:40:00+01:00",
        }
        merged = preserve_review_state(fresh, previous, "2026-11-14T08:00:00+01:00")
        self.assertEqual(merged["first_seen_at"], previous["first_seen_at"])
        self.assertEqual(merged["review_status"], "rejected")
        self.assertEqual(merged["review_notes"], previous["review_notes"])
        self.assertEqual(merged["reviewed_at"], previous["reviewed_at"])

    def test_deduplicates_fragment_urls_and_preserves_review(self):
        from discover_masterclasses import deduplicate_candidates
        base = {
            "source_name": "Test Academy",
            "source_url": "https://example.org/masterclass#main",
            "checked_at": "2026-11-12T10:00:00+01:00",
            "review_status": "pending_manual_review",
            "review_notes": "",
        }
        reviewed = {
            **base,
            "candidate_id": "aaaaaaaaaaaa",
            "source_url": "https://example.org/masterclass#details",
            "checked_at": "2026-11-12T09:00:00+01:00",
            "review_status": "verified_pending_publication",
            "review_notes": "Checked against organizer page",
        }
        fresh = {**base, "candidate_id": "bbbbbbbbbbbb"}
        result = deduplicate_candidates([reviewed, fresh])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["source_url"], "https://example.org/masterclass")
        self.assertEqual(result[0]["review_status"], "verified_pending_publication")
        self.assertEqual(result[0]["review_notes"], "Checked against organizer page")
        self.assertCountEqual(result[0]["legacy_candidate_ids"], ["aaaaaaaaaaaa"])

    def test_published_masterclasses_are_official_verified_and_evidenced(self):
        root = Path(__file__).resolve().parents[1]
        data = json.loads((root / "data" / "masterclasses.json").read_text(encoding="utf-8"))
        schema = json.loads((root / "data" / "masterclass.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema.get("title"), "Opera Lirico masterclass")
        self.assertIn("title_zh", schema.get("required", []))
        self.assertIn("description_zh", schema.get("required", []))
        items = data.get("items", [])
        self.assertTrue(items)
        ids = [item.get("id") for item in items]
        self.assertEqual(len(ids), len(set(ids)), "Published masterclass IDs must be unique")
        for item in items:
            self.assertEqual(item.get("publisher_status"), "official")
            self.assertEqual(item.get("review_status"), "verified")
            self.assertIn(item.get("publication_status"), {"published", "archived"})
            if item.get("publication_status") == "archived":
                cutoff = (item.get("end_at") or item.get("start_at") or
                          item.get("application_deadline_at") or item.get("application_deadline_date"))
                self.assertTrue(cutoff, f"Missing course or application cutoff: {item.get('id')}")
                self.assertLess(date.fromisoformat(cutoff[:10]), datetime.now(ZoneInfo("Europe/Rome")).date())
            self.assertTrue(item.get("source_url", "").startswith(("https://", "http://")))
            self.assertTrue(item.get("title_zh", "").strip(), f"Missing Chinese display title for {item.get('id')}")
            self.assertTrue(item.get("description_zh", "").strip(), f"Missing Chinese editorial description for {item.get('id')}")
            self.assertTrue(item.get("evidence"), f"Missing evidence for {item.get('id')}")
            for evidence in item["evidence"]:
                self.assertTrue(evidence.get("url", "").startswith(("https://", "http://")))
                self.assertTrue(evidence.get("excerpt", "").strip())
                datetime.fromisoformat(evidence["checked_at"])
            if item.get("start_at") and item.get("end_at"):
                self.assertGreaterEqual(
                    datetime.fromisoformat(item["end_at"]),
                    datetime.fromisoformat(item["start_at"]),
                )

    def test_masterclass_page_keeps_undated_announced_programmes_as_previews(self):
        root = Path(__file__).resolve().parents[1]
        page = (root / "masterclasses.html").read_text(encoding="utf-8")
        self.assertIn("const eventNotPast=!eventEnd||", page)
        self.assertIn('item.registration_status==="preview"', page)
        self.assertIn('["报名时间","尚未公布"]', page)
        self.assertIn("registrationRank={open:0,unconfirmed:1,preview:2,closed:3}", page)
        self.assertIn('value="unconfirmed">报名待确认', page)
        self.assertIn("stateDiff=registrationRank[registrationState(a)]-registrationRank[registrationState(b)]", page)

    def test_pages_deploy_validator_accepts_verified_archived_records(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "pages-deploy.yml").read_text(encoding="utf-8")
        self.assertIn('item.get("publication_status") not in {"published", "archived"}', workflow)
        self.assertIn("Validated {published} published and {archived} archived masterclass records.", workflow)

    def test_masterclass_page_prevents_link_underlines_in_all_interaction_states(self):
        root = Path(__file__).resolve().parents[1]
        page = (root / "masterclasses.html").read_text(encoding="utf-8")
        self.assertIn("a:any-link:visited", page)
        self.assertIn("text-decoration-line:none!important", page)
        self.assertIn("master-link-primary", page)
        self.assertIn("title_zh||x.title", page)

    def test_slug_is_stable_and_safe(self):
        self.assertEqual(slug("Verdi Marathon 2027"), "verdi-marathon-2027")

    def test_masterclass_registration_states_are_visible_and_closed_deadlines_do_not_hide_upcoming_events(self):
        page = (Path(__file__).resolve().parents[1] / "masterclasses.html").read_text(encoding="utf-8")
        self.assertIn("报名截止", page)
        self.assertIn('value="preview">课程预告', page)
        self.assertIn("开放报名", page)
        self.assertIn("const eventNotPast", page)
        self.assertNotIn("applicationStillOpen", page)


if __name__ == "__main__":
    unittest.main()
