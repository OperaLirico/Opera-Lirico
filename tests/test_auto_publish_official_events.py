import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from datetime import date
import auto_publish_official_events as p

class AutoPublishTests(unittest.TestCase):
    def mc(self,**kw):
        x={"candidate_id":"a1b2c3d4e5f6","title_hint":"Italian Opera Winter Masterclass",
          "source_name":"Accademia dell'Opera Italiana","source_type":"organizer","publisher_status":"official",
          "source_url":"https://academy.example/masterclass","checked_at":"2026-12-07T10:00:00+01:00",
          "date_signals":["4–9 JANUARY 2027","21 December 2026"],
          "date_context":["4–9 JANUARY 2027 · NARDÒ, PUGLIA","Apply by 21 December 2026"],
          "evidence_excerpt":"Italian Opera Winter Masterclass for opera singers and vocalists, 4–9 January 2027."}
        return {**x,**kw}
    def page(self,**kw):
        x={"url":"https://conservatorio.example/audizioni-cantanti","final_url":"https://conservatorio.example/audizioni-cantanti",
          "source_domain":"conservatorio.example","source_names":["Conservatorio Example"],"regions":["Lazio"],
          "fetch_status":"ok","classification":"potential_vocal_opportunity",
          "title":"Bando di audizione per cantanti lirici esterni",
          "content_excerpt":"Bando di AUDIZIONE per cantanti esterni. Selezione per soprani, tenori e baritoni. Domande entro il 17 dicembre 2026. Audizione organizzata dal Conservatorio.",
          "application_deadline_candidates":["2026-12-17"],"classified_event_date_candidates":[],"extracted_at":"2026-12-07T10:00:00+01:00"}
        return {**x,**kw}
    def test_platform_links_never_qualify_even_if_mislabeled_as_official(self):
        today=date(2026,12,7)
        for domain in ("instagram.com","m.facebook.com","news.google.com"):
            link="https://"+domain+"/post"
            self.assertIsNone(p.masterclass(self.mc(source_url=link),today,"now"))
            self.assertIsNone(p.opportunity(self.page(url=link,final_url=link,source_domain=domain),{domain},today,"now"))
        self.assertIsNone(p.opportunity(self.page(publisher_type="social_media"),{"conservatorio.example"},today,"now"))
    def test_auto_publishes_official_future_masterclass(self):
        r=p.masterclass(self.mc(),date(2026,12,7),"now")
        self.assertEqual((r["publisher_status"],r["review_status"],r["publication_status"]),("official","verified","published"))
    def test_masterclass_requires_organizer_official_voice_and_future_date(self):
        self.assertIsNone(p.masterclass(self.mc(publisher_status="third_party"),date(2026,12,7),"now"))
        self.assertIsNone(p.masterclass(self.mc(source_type="discovery_directory"),date(2026,12,7),"now"))
        self.assertIsNone(p.masterclass(self.mc(evidence_excerpt="Piano students and pianists only."),date(2026,12,7),"now"))
        self.assertIsNone(p.masterclass(self.mc(date_signals=["1 January 2026"],date_context=["1 January 2026"]),date(2026,12,7),"now"))
    def test_auto_publishes_official_vocal_audition_with_future_deadline(self):
        r=p.opportunity(self.page(),{"conservatorio.example"},date(2026,12,7),"now")
        self.assertEqual(r["opportunity_type"],"opera_role")
        self.assertEqual(r["application_deadline_date"],"2026-12-17")
        self.assertEqual(r["publication_status"],"published")
        self.assertEqual(r["application_url"], "https://conservatorio.example/audizioni-cantanti")
    def test_opportunity_requires_official_source_vocal_signal_and_future_date(self):
        self.assertIsNone(p.opportunity(self.page(),{"other.example"},date(2026,12,7),"now"))
        self.assertIsNone(p.opportunity(self.page(application_deadline_candidates=["2026-11-17"]),{"conservatorio.example"},date(2026,12,7),"now"))
        self.assertIsNone(p.opportunity(self.page(fetch_status="blocked_by_robots"),{"conservatorio.example"},date(2026,12,7),"now"))
        self.assertIsNone(p.opportunity(self.page(classification="vocal_reference"),{"conservatorio.example"},date(2026,12,7),"now"))

    def test_registered_capture_is_not_a_publisher_grant(self):
        domain = "conservatorio.example"
        page = self.page()
        with TemporaryDirectory() as tmp:
            endpoints, seeds = Path(tmp)/"endpoints.json", Path(tmp)/"seeds.json"
            endpoints.write_text(json.dumps({"items":[{"url":page["url"], "source_domain":domain}]}))
            config = {"sources": []}
            seeds.write_text(json.dumps(config))
            with patch.object(p, "ENDPOINTS", endpoints), patch.object(p, "OPPORTUNITY_SEED_FILE", seeds):
                self.assertIsNone(p.opportunity(page, p.official_domains(), date(2026,12,7), "now"))
                seeds.write_text(json.dumps({"sources":[{"domain":domain, "monitor_only":True}]}))
                self.assertNotIn(domain, p.official_domains())
                endpoints.write_text(json.dumps({"sources":[{"domain":domain}]}))
                self.assertNotIn(domain, p.official_domains())
                seeds.write_text(json.dumps({"sources":[{"domain":domain, "monitor_only":True},{"domain":domain}]}))
                self.assertNotIn(domain, p.official_domains())
                endpoints.write_text(json.dumps({"sources":[]}))
                # Positive control: publication requires separate, explicit source registration.
                seeds.write_text(json.dumps({**config, "sources":[{"domain":domain}]}))
                self.assertIsNotNone(p.opportunity(page, p.official_domains(), date(2026,12,7), "now"))

    def test_conservatory_organised_audition_is_classified_as_opera_role(self):
        blob = (
            "Conservatorio di Musica Example — Bando di audizione per cantanti lirici esterni. "
            "Selezione per soprani, tenori e baritoni."
        )
        self.assertEqual(p.classify_type(blob), "opera_role")

    def test_professional_training_requires_the_vocal_programme(self):
        programme = "Opera Academy for advanced training and professional placement of opera singers"
        self.assertEqual(p.classify_type(programme), "young_artist")
        self.assertEqual(p.classify_type(programme.replace("opera singers", "pianists")), "academy")
        self.assertEqual(p.classify_type("Conservatorio ammissioni " + programme), "conservatory_admission")
        self.assertEqual(p.classify_type("Competition at " + programme), "vocal_competition")
        self.assertEqual(p.classify_type("Casting roles at " + programme), "opera_role")

    def test_residency_requires_a_call_and_performances(self):
        notice = "Opera Studio — bando per la residenza estiva con tre recite"
        self.assertEqual(p.classify_type(notice), "opera_role")
        for token in ("bando", "residenza", "recite", "Opera Studio"):
            self.assertEqual(p.classify_type(notice.replace(token,"")), "other_vocal")
        self.assertEqual(p.classify_type(notice+" per pianisti"), "other_vocal")
        self.assertEqual(p.classify_type(notice+" per il coro"), "choir")
        self.assertEqual(p.classify_type(notice+" ammissioni al conservatorio"), "conservatory_admission")

    def test_solo_cast_with_optional_chorus_participation(self):
        notice = ("Ruoli a bando · due cast. Nannetta soprano, Fenton tenore. "
                  "Altre opzioni: lezioni e coro del III atto.")
        self.assertEqual(p.classify_type(notice), "opera_role")
        self.assertEqual(p.classify_type("Audizione per artisti del coro. "+notice), "choir")
        self.assertEqual(p.classify_type("Ruoli a bando, coro del primo atto."), "choir")

    def test_explicit_admission_notice_is_classified_as_conservatory_admission(self):
        blob = "Conservatorio Example: Bando di ammissione ai corsi accademici 2027."
        self.assertEqual(p.classify_type(blob), "conservatory_admission")

    def test_competition_and_choir_types_keep_their_specific_classification(self):
        self.assertEqual(
            p.classify_type("Conservatorio: concorso internazionale per cantanti lirici"),
            "vocal_competition",
        )
        self.assertEqual(
            p.classify_type("Conservatorio: audizione per il coro e selezione corale"),
            "choir",
        )

    def test_instrument_course_is_rejected_when_page_text_contains_unrelated_vocal_notice(self):
        page = self.page(
            title="Contrabbasso Jazz - propedeutico - Conservatorio di Musica",
            content_excerpt=(
                "Contrabbasso Jazz - propedeutico. Programma di ammissione. "
                "Bando di AUDIZIONE per cantanti esterni. Domande entro il 17 dicembre 2026."
            ),
            application_deadline_candidates=["2026-12-17"],
            classified_event_date_candidates=["2026-12-02"],
        )
        self.assertIsNone(
            p.opportunity(page, {"conservatorio.example"}, date(2026, 12, 7), "now")
        )

    def test_published_pdf_opportunity_exposes_official_pdf_link(self):
        page = self.page(
            url="https://conservatorio.example/bando-cantanti.pdf",
            final_url="https://conservatorio.example/bando-cantanti.pdf",
            title="Bando per cantanti esterni",
        )
        result = p.opportunity(page, {"conservatorio.example"}, date(2026, 12, 7), "now")
        self.assertEqual(result["official_pdf_url"], "https://conservatorio.example/bando-cantanti.pdf")



    def test_cached_reference_deadline_cannot_reopen_applications(self):
        proof = "Applications close: 13 December 2026 at 11:59pm Deadline for references: 4 January 2027"
        page = self.page(extractor_version=6, application_deadline_candidates=["2027-01-04"],
                         date_mentions=[dict(date="2027-01-04", role="application_deadline", evidence=proof)])
        self.assertIsNone(p.opportunity(page, {"conservatorio.example"}, date(2027, 1, 2), "now"))
        page["date_mentions"][0]["evidence"] = "Application deadline: 4 January 2027. References due: 10 January 2027"
        self.assertIsNotNone(p.opportunity(page, {"conservatorio.example"}, date(2027, 1, 2), "now"))

    def test_english_competitions_and_italian_plural_voice_names_are_recognized(self):
        competition = self.page(
            title="XVI Amigdala International Music Competition — Opera Singing Online 2027",
            content_excerpt="Online international competition for Canto Lirico. Section 8 is dedicated to opera singers of all nationalities and accepts applications by video through the official organizer website.",
            application_deadline_candidates=["2027-03-18"],
        )
        result = p.opportunity(competition, {"conservatorio.example"}, date(2026, 12, 14), "now")
        self.assertIsNotNone(result)
        self.assertEqual(result["opportunity_type"], "vocal_competition")
        self.assertEqual(result["application_deadline_date"], "2027-03-18")

        choir = self.page(
            title="Audizione per Artisti del Coro — Mezzosoprani e Contralti",
            content_excerpt="Official choir audition for MEZZOSOPRANI and CONTRALTI at the opera theatre. Applicants must be at least 18 years old and submit identity documents, a signed CV and the required eligibility declarations through the organizer's application form.",
            application_deadline_candidates=["2027-01-19"],
        )
        result = p.opportunity(choir, {"conservatorio.example"}, date(2026, 12, 14), "now")
        self.assertIsNotNone(result)
        self.assertEqual(set(result["voice_types"]), {"mezzo_soprano", "contralto"})


    def test_faq_pages_are_not_published_as_separate_opportunities(self):
        page = self.page(
            url="https://concorsogaetanozinetti.it/domande-frequenti/",
            final_url="https://concorsogaetanozinetti.it/domande-frequenti/",
            source_domain="concorsogaetanozinetti.it",
            title="Domande frequenti 2027: iscrizioni, età e premi | Zinetti",
            content_excerpt="Frequently asked questions for the 2027 international opera singing competition. The same Zinetti competition is open to singers aged 18–40, with applications due 22 March 2027.",
            application_deadline_candidates=["2027-03-22"],
        )
        self.assertIsNone(
            p.opportunity(page, {"concorsogaetanozinetti.it"}, date(2026, 12, 14), "now")
        )

    def test_seeded_official_organizers_are_accepted_by_auto_publisher(self):
        domains = p.official_domains()
        for domain in ("agoralyricworld.com", "concorsogaetanozinetti.it",
                       "amicidellaliricaborso.it", "amigdalainternationalcompetition.it",
                       "tls-belli.it", "carlofelice.it"):
            with self.subTest(domain=domain):
                self.assertIn(domain, domains)


    def test_curated_specific_notice_blocks_reextraction_without_suppressing_shared_lists(self):
        pdf = "https://example.it/docs/Bando-Premio-Borso-IV_ed_2027.pdf"
        event = "https://example.it/bandi-e-concorsi/concorso-pubblico-internazionale-complesso-corale-n-3-tenori/"
        index = "https://example.it/bandi-e-concorsi/"
        home = "https://example.it/"
        curated = {
            "id": "curated-competition", "title": "Official competition title",
            "source_url": home, "announcement_url": index, "official_pdf_url": pdf,
            "opportunity_type": "vocal_competition", "publisher_status": "official",
            "review_status": "verified", "publication_status": "published",
            "application_deadline_date": "2027-01-09",
        }
        choir = {**curated, "id": "curated-choir", "official_pdf_url": None,
                 "source_url": event, "opportunity_type": "chorus_recruitment"}

        def candidate(key, source, kind="vocal_competition"):
            return {"id": "auto-" + key, "title": "Different extracted title",
                    "source_url": source, "opportunity_type": kind,
                    "application_deadline_date": "2027-01-30"}

        duplicate_pdf = candidate("pdf", pdf + "?utm_source=feed#page=2")
        duplicate_event = candidate("same-event", event, "chorus_recruitment")
        different_pdf = candidate("different-pdf", "https://example.it/docs/other-bando.pdf")
        different_type = candidate("different-type", pdf, "chorus_recruitment")
        shared_list = candidate("shared", index)
        shared_home = candidate("home", home)
        tenor_form = "https://example.it/bandi-e-concorsi/concorso-pubblico-internazionale-complesso-corale-n-3-tenori/"
        bass_form = tenor_form.replace("3-tenori", "5-bassi")
        choir["official_pdf_url"] = pdf
        bass_notice = {**candidate("bass-notice", bass_form, "chorus_recruitment"),
                       "official_pdf_url": pdf, "application_url": bass_form}
        bass_pdf_with_form = {**candidate("bass-pdf-with-form", pdf, "chorus_recruitment"),
                              "application_url": bass_form}
        candidates = [duplicate_pdf, duplicate_event, different_pdf, different_type,
                      shared_list, shared_home, bass_notice, bass_pdf_with_form]
        self.assertEqual(p.exclude_curated_opportunities(candidates, [curated, choir]),
                         [different_pdf, shared_list, shared_home, bass_notice, bass_pdf_with_form])
        self.assertEqual(p.exclude_curated_opportunities([different_type], [curated]),
                         [different_type])
        self.assertEqual(curated["application_deadline_date"], "2027-01-09")

    def test_student_support_call_is_not_an_opera_audition(self):
        item = self.page(title="Conservatorio Pollini", content_excerpt=(
            "BANDO PER COLLABORAZIONI STUDENTESCHE A.A. 2026/2027 - 200 ORE. "
            "Bando di selezione per supporto ai corsi di Batteria jazz, Canto, Canto jazz e Pianoforte."))
        self.assertIsNone(p.opportunity(item, {"conservatorio.example"}, date(2026,12,7), "now"))
        # A related item in the footer must not hide a genuine audition.
        real = self.page()
        real["content_excerpt"] += " " + ("Altre notizie " * 22) + item["content_excerpt"]
        self.assertIsNotNone(p.opportunity(real, {"conservatorio.example"}, date(2026,12,7), "now"))

    def test_application_page_matches_only_its_curated_competition(self):
        url = "https://example.it/domanda-di-ammissione-concorso-lirico/"
        curated = dict(id="contest", opportunity_type="vocal_competition",
                       publisher_status="official", review_status="verified",
                       publication_status="published", application_url=url,
                       application_deadline_date="2027-03-22")
        form = dict(id="auto-form", source_url=url+"?utm_source=a",
                    opportunity_type="vocal_competition", application_deadline_date="2027-03-22")
        other = [dict(form, application_deadline_date="2028-03-22"),
                 dict(form, opportunity_type="choir"), dict(form, source_url="https://example.it/iscrizioni/")]
        self.assertEqual(p.exclude_curated_opportunities([form]+other,[curated]),other)
        shared = dict(curated, application_url=other[-1]["source_url"])
        self.assertEqual(p.exclude_curated_opportunities([other[-1]],[shared]),[other[-1]])

    def test_confirmed_translation_needs_the_exact_event_and_edition(self):
        root = "https://concorsogaetanozinetti.it/"
        url = root + "en/cocorso-cantanti-lirici-ing/"
        deadline = "2027-03-22"
        title = "Opera Singers Competition - Concorso Gaetano Zinetti"
        proof = dict(url=url, alternate_announcement=True, page_title=title,
                     content_sha256="b"*64, verified_deadline_date=deadline)
        official = dict(id="zinetti", opportunity_type="vocal_competition",
                        publisher_status="official", review_status="verified",
                        publication_status="published", source_url=root+"premio-zinetti-lirico/",
                        application_deadline_date=deadline, evidence=[proof])
        candidate = dict(source_url=url, title=title, opportunity_type="vocal_competition",
                         application_deadline_date=deadline)
        aliases = [candidate, dict(candidate, source_url=url+"?utm_source=ig#rules")]
        other = [dict(candidate, application_deadline_date="2028-03-22"),
                 dict(candidate, title="Competition for young singers"),
                 dict(candidate, opportunity_type="music_competition"),
                 dict(candidate, source_url=url+"?section=duo"),
                 dict(candidate, source_url=root+"en/futuri-interpreti/")]
        self.assertEqual(p.exclude_curated_opportunities(aliases+other, [official]), other)
        for change in (dict(alternate_announcement=False), dict(content_sha256=""),
                       dict(page_title=""), dict(verified_deadline_date="2026-03-22")):
            self.assertEqual(p.exclude_curated_opportunities(aliases, [dict(official,evidence=[proof|change])]), aliases)
        for change in (dict(source_url="https://elsewhere.example/"), dict(tracks=[{}]),
                       dict(review_status="pending"), dict(id="auto-123")):
            self.assertEqual(p.exclude_curated_opportunities(aliases, [official|change]), aliases)

    def test_translated_form_is_not_a_second_zinetti_competition(self):
        root = "https://concorsogaetanozinetti.it/"
        slug = "domanda-di-ammissione-concorso-lirico"
        official = dict(id="zinetti", opportunity_type="vocal_competition",
                        publisher_status="official", review_status="verified",
                        publication_status="published", application_url=root+slug+"/",
                        application_deadline_date="2027-03-22")
        url = root+"en/"+slug+"-ing/"
        form = dict(id="auto-en", source_url=url, opportunity_type="vocal_competition",
                    application_deadline_date="2027-03-22")
        aliases = [form, dict(form, source_url=url+"?utm_source=ig"),
                   dict(form, source_url=root+"en/"+slug)]
        distinct = [dict(form, application_deadline_date="2028-03-22"),
                    dict(form, source_url=url.replace("lirico", "pianistico")),
                    dict(form, source_url=url.replace(root, "https://example.it/")),
                    dict(form, source_url=url+"?section=two"),
                    dict(form, opportunity_type="music_competition")]
        self.assertEqual(p.exclude_curated_opportunities(aliases+distinct, [official]), distinct)

    def test_competition_across_months_does_not_collapse_to_last_day(self):
        page = self.page(title="Concorso di canto lirico", content_excerpt=(
            "Sez. 8 Canto Lirico (solisti e gruppi max 4 elementi). Scadenza iscrizioni 15 Maggio 2027 "
            "Competizione dal 30 Maggio al 5 Giugno 2027 Gala Conclusivo 6 Giugno 2027"),
            application_deadline_candidates=["2027-05-15"],
            classified_event_date_candidates=["2027-06-05"])
        result = p.opportunity(page,{"conservatorio.example"},date(2026,12,7),"now")
        self.assertEqual(result["audition_start_at"][:10],"2027-05-30")
        self.assertEqual(result["audition_end_at"][:10],"2027-06-05")
        self.assertEqual(result["application_deadline_date"],"2027-05-15")
        page["content_excerpt"]=page["content_excerpt"].replace("30 Maggio","31 Aprile")
        self.assertIsNone(p.opportunity(page,{"conservatorio.example"},date(2026,12,7),"now"))
        page["content_excerpt"]=page["content_excerpt"].replace("31 Aprile","12 Maggio")
        self.assertIsNone(p.opportunity(page,{"conservatorio.example"},date(2026,12,7),"now"))

    def test_merge_preserves_both_organizer_notice_and_application_form_evidence(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "opportunities.json"
            path.write_text(json.dumps({"items": [{
                "id": "existing", "title": "Official singing competition",
                "source_url": "https://example.it/bando.pdf",
                "evidence": [{"url": "https://example.it/notice", "excerpt": "Official deadline notice"}],
            }]}), encoding="utf-8")
            incoming = [{
                "id": "auto", "title": "Official singing competition",
                "source_url": "https://example.it/bando.pdf",
                "last_verified_at": "2026-12-14T16:00:00+01:00",
                "evidence": [{"url": "https://example.it/application", "excerpt": "Official application form"}],
            }]
            p.merge(path, incoming, lambda x: (p.canonical_url(x.get("source_url", "")), x.get("title", "").casefold()))
            merged = json.loads(path.read_text(encoding="utf-8"))["items"][0]
            self.assertEqual({row["url"] for row in merged["evidence"]},
                             {"https://example.it/notice", "https://example.it/application"})

    def test_electric_bass_course_with_embedded_singing_news_is_not_an_audition(self):
        for fields in ({"title":"Basso elettrico Jazz - propedeutico"},
                       {"content_excerpt":"2026-10-24T14:44:10 2026-12-02T11:07:47 " + self.page()["content_excerpt"]}):
            self.assertIsNone(p.opportunity(self.page(**fields),{"conservatorio.example"},date(2026,12,15),"now"))

    def test_new_extractions_must_cite_the_actual_application_deadline(self):
        page = self.page(extractor_version=6)
        def publish(record):
            return p.opportunity(record,{"conservatorio.example"},date(2026,12,15),"now")
        self.assertIsNone(publish(page))
        page["date_mentions"] = [{"role":"application_deadline","date":"2026-12-17","evidence":"Scadenza 17 dicembre 2026"}]
        self.assertIn("Scadenza 17 dicembre 2026",publish(page)["evidence"][0]["excerpt"])
        self.assertIsNone(publish(dict(page,source_domain="another.example")))
        self.assertIsNone(publish(dict(page,classified_event_date_candidates=["2026-12-16","2026-12-20"])))

    def test_skip_cancelled_ocr_and_past_calls(self):
        for fields in ({"monitor_only":True}, {"extractor_version":5},
                       {"title":"Ammissioni A.A. 2024/2025 per cantanti"},
                       {"review_status":"needs_re_review"}, {"title":"Audizione annullata"}, {"extraction_status":"pdf_ocr_pending"},
                       {"application_deadline_candidates":["2026-12-01"],"classified_event_date_candidates":["2027-01-01"]}):
            self.assertIsNone(p.opportunity(self.page(**fields),{"conservatorio.example"},date(2026,12,14),"now"))

    def test_course_dates_and_rome_offset(self):
        self.assertEqual(p.course_dates(["dal 4 al 9 gennaio 2027"]),["2027-01-04","2027-01-09"])
        self.assertFalse(p.course_dates(["2027","Scadenza 2-3 maggio 2027"]))
        result=p.masterclass(self.mc(),date(2026,12,14),"now")
        self.assertEqual(result["start_at"],"2027-01-04T00:00:00+01:00")

    def test_archive_across_new_year_and_keep_dated_courses_until_end(self):
        import json, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"courses.json"
            course = {"id":"course", "publication_status":"published", "application_deadline_date":"2026-12-31"}
            path.write_text(json.dumps({"items":[course,dict(course,id="session",end_at="2027-01-09T23:59:00+01:00"),
                                                   {"id":"preview","publication_status":"published"}]}))
            def step(day):
                p.merge(path, [], lambda x:x["id"], day)
                return [x["publication_status"] for x in json.loads(path.read_text())["items"]]
            self.assertEqual(step(date(2026,12,31)),["published"]*3)
            self.assertEqual(step(date(2027,1,1)),["archived","published","published"])
            self.assertEqual(step(date(2027,1,10)),["archived","archived","published"])

    def test_health_detects_silent_archive_lag_after_grace_day(self):
        from system_health_check import check_archive_lag
        item = {"publication_status":"published", "application_deadline_date":"2026-12-31"}
        check_archive_lag([item],date(2027,1,1))
        with self.assertRaises(ValueError):
            check_archive_lag([item],date(2027,1,2))
        check_archive_lag([dict(item,end_at="2027-01-08")],date(2027,1,2))

    def test_deadline_refresh_is_idempotent_and_archives(self):
        import json, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"calls.json"
            row=p.opportunity(self.page(),{"conservatorio.example"},date(2026,12,14),"now")
            path.write_text(json.dumps({"items":[row]}))
            newer={**row,"application_deadline_date":"2026-12-19","checked_at":"2026-12-15T00:00:00+01:00"}
            key=lambda r:r["source_url"]
            self.assertEqual(p.merge(path,[newer],key,date(2026,12,18)),(0,1))
            self.assertEqual(p.merge(path,[newer],key,date(2026,12,18)),(0,0))
            self.assertEqual(json.loads(path.read_text(encoding="utf8"))["items"][0]["application_deadline_date"],"2026-12-19")
            p.merge(path,[],key,date(2026,12,20))
            self.assertEqual(json.loads(path.read_text(encoding="utf8"))["items"][0]["publication_status"],"archived")


    def test_masterclass_rejects_generic_homepage_copy(self):
        self.assertIsNone(p.masterclass(self.mc(title_hint="Masterclass"),date(2026,12,7),"now"))
        self.assertIsNone(p.masterclass(self.mc(title_hint="Masterclasses — Test Academy"),date(2026,12,7),"now"))

    def test_masterclass_auto_publish_skips_a_curated_copy_of_the_same_official_event(self):
        candidate=self.mc()
        published=[{"source_url":candidate["source_url"],"title":"Italian Opera Winter Masterclass",
          "teacher":"Massimo Modoni","publisher_status":"official","review_status":"verified",
          "publication_status":"published"}]
        self.assertEqual(p.publishable_masterclasses([candidate],published,date(2026,12,7),"now"),[])
        self.assertEqual(len(p.publishable_masterclasses([candidate],[],date(2026,12,7),"now")),1)

if __name__=="__main__": unittest.main()


class DisciplineTests(unittest.TestCase):
    def test_applicants_not_support_staff(self):
        from disciplines import identify
        for title in ["Maestro collaboratore", "Maestro sostituto", "Maestri collaboratori di sala",
                      "Maestro collaboratore al pianoforte", "Répétiteur", "Repetiteur", "Opera coach", "Vocal coach"]:
            self.assertEqual(identify(title), ["opera_coaching"], title)
        for title in ["Pianista accompagnatore", "Collaboratore pianistico", "Accompagnamento pianistico",
                      "Pianista collaboratore", "Collaborative pianist", "Accompanist", "Staff pianist"]:
            self.assertEqual(identify(title), ["collaborative_piano"], title)
        for title in ["Concorso pianistico", "Concorso internazionale di pianoforte", "Masterclass di pianoforte",
                      "Corso di perfezionamento pianistico", "Accademia pianistica", "Piano competition",
                      "Piano masterclass", "Piano academy", "Piano festival", "Young pianist programme"]:
            self.assertEqual(identify(title), ["piano"], title)
        self.assertEqual(identify("Bando per cantanti e maestri collaboratori"), ["vocal","opera_coaching"])
        self.assertEqual(identify("Audizioni per cantanti ESTERNI a supporto della didattica nella classe di Maestro collaboratore"), ["vocal"])
        self.assertEqual(identify("Singing competition · accompanist provided"), ["vocal"])
        self.assertEqual(identify("piano di studi"), [])

    def test_italian_keyboard_roles_and_supplied_accompaniment(self):
        from disciplines import identify
        for title in ['Maestra collaboratrice', 'Maestre sostitute', 'Maestro preparatore']:
            self.assertEqual(identify(title), ['opera_coaching'])
        for title in ['Pianista accompagnatrice', 'Pianisti di accompagnamento', 'Collaboratrice pianistica',
                      'Maestra collaboratrice pianistica', 'Maestro collaboratore pianistico']:
            self.assertEqual(identify(title), ['collaborative_piano'])
        for title in ['Audizione per pianisti solisti', 'Corso pianistico', 'Corsi pianistici']:
            self.assertEqual(identify(title), ['piano'], title)
        for note in ['pianista accompagnatore messo a disposizione', 'con accompagnamento pianistico',
                     'pianista accompagnatrice fornita', 'accompagnamento pianistico incluso']:
            self.assertEqual(identify('Concorso di canto lirico, '+note), ['vocal'], note)

    def test_organizer_deadline_to_publication(self):
        from extract_official_opportunity_pages import classify_page
        title = "Bando di selezione per pianista accompagnatore"
        body = title + ". Domande di partecipazione entro il 17 dicembre 2027. Selezione riservata ai diplomati con esperienza professionale."
        raw = AutoPublishTests().page(title=title,content_excerpt=body,extractor_version=6)
        raw.update(classify_page(title,"",body,raw["url"]))
        self.assertEqual(raw["classification"],"potential_music_opportunity")
        def publish(**changes):
            return p.opportunity({**raw,**changes},{"conservatorio.example"},date(2026,12,30),"now")
        record = publish()
        self.assertIsNotNone(record, raw)
        self.assertEqual(record["disciplines"],["collaborative_piano"])
        self.assertFalse(record["voice_types"])
        self.assertIsNone(publish(date_mentions=[]))
        self.assertIsNone(publish(review_status="rejected"))
        self.assertIsNone(publish(title="Concorso di pianoforte"))
        self.assertIsNone(publish(publisher_type="social_media"))

    def test_titles_do_not_split_same_application(self):
        row={"id":"original","source_url":"https://school.example/academy-2027","disciplines":["vocal","piano"],
             "tracks":[{"source_url":"https://school.example/pianists"}],"review_status":"verified",
             "application_deadline_date":"2027-01-19"}
        other={**row,"source_url":"https://school.example/pianists","opportunity_type":"music_call"}
        self.assertEqual(p.exclude_curated_opportunities([other],[row]),[])
        self.assertEqual(p.exclude_curated_opportunities([{**other,"application_deadline_date":"2028-01-19"}],[row])[0]["id"],"original")

    def test_separate_tracks_and_official_timezone_do_not_split_event(self):
        from watch_official_catalog import evaluate, MISMATCH
        record={"review_status":"verified","source_url":"https://school.example/notice",
                "application_deadline_at":"2027-03-16T00:59:00+01:00",
                "evidence":[{"excerpt":"15 March 2027 (23:59 GMT)"}],
                "tracks":[{"application_deadline_date":"2027-04-15"}]}
        for when in ["2027-03-15","2027-03-16","2027-04-15"]:
            other={**record,"application_deadline_date":when}
            self.assertEqual(p.exclude_curated_opportunities([other],[record]),[])
            self.assertEqual(evaluate(record,[{"signals":{"deadlines":[when]}}]),[])
        self.assertIn(MISMATCH,evaluate(record,[{"signals":{"deadlines":["2027-04-16"]}}]))

    def test_track_cutoffs(self):
        from disciplines import last_deadline
        self.assertEqual(last_deadline({"application_deadline_date":"2027-01-01","tracks":[{},{"application_deadline_date":"2027-02-01"}]}),"2027-02-01")

    def test_piano_course_needs_official_evidence(self):
        row=AutoPublishTests().mc(title_hint="Piano Masterclass 2027",evidence_excerpt="Piano Masterclass in Italy for young soloists, 4–9 January 2027. Individual lessons every day.")
        self.assertEqual(p.masterclass(row,date(2026,12,30),"now")["disciplines"],["piano"])
        self.assertIsNone(p.masterclass(dict(row,publisher_status="third_party"),date(2026,12,30),"now"))
