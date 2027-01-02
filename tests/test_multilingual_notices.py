import unittest
from datetime import date

from auto_publish_official_events import masterclass, course_dates
from disciplines import identify
from discover_masterclasses import (
    has_future_date, is_already_published, make_candidate, preserve_review_state,
)
from discover_italian_vocal_web import parse_feed
from extract_official_opportunity_pages import classify_date_mentions, classify_page
from notice_dates import extract_event_dates


class MultilingualNotices(unittest.TestCase):
    def test_international_titles_and_dates(self):
        for label, when, subject in [
            ("Masterclass di pianoforte", "15 aprile", "piano"),
            ("Piano Masterclass", "April 15,", "piano"),
            ("Meisterkurs für Klavier", "15. April", "piano"),
            ("Masterclass de piano", "15 avril", "piano"),
            ("Meisterkurs für Gesang", "15. März", "vocal"),
            ("Masterclass de chant", "15 février", "vocal"),
            ("Meisterkurs für Korrepetition", "15. Mai", "opera_coaching"),
            ("Collaborative Piano Studio", "15 May", "collaborative_piano"),
        ]:
            with self.subTest(label=label):
                source = dict(id='test', name='School', url='https://example.org/course', country='DE')
                candidate = make_candidate(source, source["url"], label, f"{label} {when} 2097", "2096")
                self.assertEqual(candidate["disciplines"], [subject])
                self.assertEqual(len(candidate["explicit_dates"]), 1)

    def test_working_languages_and_supplied_accompaniment(self):
        for label, subjects in [
            ("Gesang mit Klavierbegleitung", ["vocal"]),
            ("Masterclass de chant avec une pianiste accompagnatrice", ["vocal"]),
            ("Vocal masterclass, collaborative pianist provided", ["vocal"]),
            ("Liedduos aus Gesang und Klavier", ["vocal", "collaborative_piano"]),
            ("Korrepetitorin", ["opera_coaching"]), ("Chef de chant", ["opera_coaching"]),
            ("Liedbegleitung", ["collaborative_piano"]),
            ("Pianiste accompagnateur", ["collaborative_piano"]),
            ("Stage de piano", ["piano"]),
        ]:
            self.assertEqual(identify(label), subjects, label)

    def test_date_ranges_and_expiry(self):
        for label, begin, end in [
            ("13. – 15. April 2027", "04-13", "04-15"),
            ("15.02.-24.02.2027", "02-15", "02-24"),
            ("26 juillet - 1er août 2027", "07-26", "08-01"),
            ("8th – 14th August, 2027", "08-08", "08-14"),
            ("July 19–22, 2027", "07-19", "07-22"),
            ("7.–13. März 2027", "03-07", "03-13"),
            ("dal 3 al 4 dicembre 2027", "12-03", "12-04"),
        ]:
            self.assertEqual(extract_event_dates(label), ["2027-"+begin, "2027-"+end], label)
            self.assertFalse(has_future_date(label + " © 2029", date(2028, 1, 1)))
        for text in ("February 30, 2027", "13. – 15. April", "30 décembre – 3 janvier 2027"):
            self.assertEqual(extract_event_dates(text), [], text)

    def test_registration_not_results_discounts_or_course_days(self):
        for text in [
            "Anmeldebeginn 1. Januar 2027. Bewerbung bis 31. Januar 2027. Kursbeginn 1. März 2027",
            "Frühbucher-Rabatt bis 1. Januar 2027. Anmeldeschluss: 31. Januar 2027. Zahlung bis 4. März 2027",
            "Ouverture des inscriptions le 1er janvier 2027. Date limite d’inscription : le 31 janvier 2027. Résultats le 10 février 2027.",
            "Tarif réduit jusqu’au 1 janvier 2027. Inscriptions jusqu’au 31 janvier 2027. Paiement avant le 4 février 2027.",
            "Early bird registration deadline January 1, 2027. Apply by January 31, 2027. Payment deadline February 4, 2027.",
            "Applications open January 1, 2027. Applications close January 31, 2027. Course dates July 19–22, 2027.",
        ]:
            deadlines = [m["date"] for m in classify_date_mentions(text) if m["role"] == "application_deadline"]
            self.assertEqual(deadlines, ["2027-01-31"], text)
        self.assertEqual(course_dates(["Anmeldeschluss: 31. Januar 2027"]), [])

    def test_application_cutoff_and_reference_deadline_are_distinct(self):
        from watch_official_catalog import signals
        for notice, expected in [
            ("Applications close: 13 December 2026 at 11:59pm Deadline for references: 4 January 2027",
             ["2026-12-13"]),
            ("Application deadline 1 May 2027. Reference letters due 4 May 2027", ["2027-05-01"]),
            ("6 January 2027 – deadline for submitting applications (23:59 Warsaw time)", ["2027-01-06"]),
            ("4 January 2027 – deadline for references", []),
            ("Scadenza delle lettere di referenza: 7 gennaio 2027", []),
            ("Submit CV and references by 10 January 2027", ["2027-01-10"]),
            ("Bewerbungsfrist: Sonntag, 10.01.2027. Arbeitsbeginn: 1. März 2027", ["2027-01-10"]),
            ("Les candidatures doivent être déposées via le site internet du Conservatoire "
             "au plus tard le 5 janvier 2027 avant minuit heure de Paris.", ["2027-01-05"]),
        ]:
            with self.subTest(notice=notice):
                self.assertEqual(signals(notice)["deadlines"], expected)

    def test_faculty_directory_selects_music_documents_by_filename(self):
        from extract_official_opportunity_pages import directory_notice_pdf
        stem = "https://www.conservatoiredeparis.fr/sites/default/files/Recrutement/2026Dec_CNSMDP_"
        for name in ("DV_Etudes-roles", "DICC_Musique-chambre-profil-pianiste",
                     "DICC_Piano8h", "DV_Technique-vocale-instrumentistes"):
            self.assertTrue(directory_notice_pdf(stem + name + ".pdf"))
        self.assertFalse(directory_notice_pdf(stem + "DICC_Flute.pdf"))
        self.assertFalse(directory_notice_pdf(stem + "2026Poste_Charge-planification-concours-examens.pdf"))

    def test_university_postings_are_not_solo_piano_competitions(self):
        from extract_official_opportunity_pages import navigation_links
        for label in ["Klavier-Kammermusik", "Professorship in Piano Chamber Music",
                      "Musique de chambre – profil recherché pianiste"]:
            self.assertEqual(identify(label), ["collaborative_piano"])
        host = "https://www.mdw.ac.at/bewerbungsportal/"
        links = navigation_links("""
            <a href="professur/122">Klavier-Kammermusik</a>
            <a href="mittelbau/416">Senior Artist für Klavier</a>
            <a href="professur/124">Gesang</a>
            <a href="professur/123">Fagott</a>
            <a href="verwaltung/77">Administrative Assistenz</a>
            <a href="https://example.org/job/262">Piano chamber music</a>
            <a href="login">Gesang</a>""", host)
        self.assertEqual({x["url"] for x in links},
                         {host + p for p in ("professur/122", "mittelbau/416", "professur/124")})

    def test_discovery_and_page_review_agree_on_roles(self):
        for title, role in [("Concours de chant lyrique", "vocal"), ("Gesangswettbewerb", "vocal"),
                            ("Klavierwettbewerb", "piano"), ("Auditions pour chef de chant", "opera_coaching")]:
            feed = f"<rss><channel><item><title>{title}</title><link>https://example.org/c</link></item></channel></rss>"
            lead, = parse_feed(feed, "EU", "test", "2096-01-01")
            self.assertEqual(lead["category"], "audition_or_competition")
            self.assertEqual(lead["disciplines"], [role])
            page = classify_page(title, "", "Bewerbung bis 31. Januar 2097", "https://example.org/c")
            self.assertEqual(page["disciplines"], [role])
            self.assertTrue(page["classification"].startswith("potential_"))

    def test_recurring_programme_requires_matching_evidence_and_manual_release(self):
        url = 'https://example.org/course'
        source = dict(id='example', name='School', url=url, country='DE', timezone='Europe/Berlin',
                      publisher_status='official', title_hint='Meisterkurs Klavier 2097')
        published = [dict(country='DE', publisher_status='official', review_status='verified',
                          publication_status='published', source_url=url, title=source["title_hint"],
                          start_at='2097-03-07', end_at='2097-03-13', application_deadline_date='2097-01-31')]
        def candidate(body):
            return make_candidate(source, url, 'Meisterkurs Klavier', body, "2096")
        text = "Meisterkurs Klavier 7.–13. März 2097. Bewerbung bis 31. Januar 2097."
        fresh = candidate(text)
        self.assertTrue(is_already_published(fresh, published))
        self.assertIsNone(candidate("Meisterkurs Klavier"))
        # A terms page can establish a cutoff but cannot supply lost course dates.
        different = make_candidate(source, url, "Meisterkurs Klavier", "Meisterkurs Klavier 7.–14. März 2097",
                                   "2096", registration_text=text)
        self.assertFalse(is_already_published(different, published))
        self.assertIsNone(masterclass(fresh, date(2096, 1, 1), "2096"))
        self.assertEqual(preserve_review_state(fresh, {}, "2096")["review_status"], "pending_manual_review")
        for changed in [text.replace("31.", "30."), text.replace("13.", "14."), text+" Kurs abgesagt",
                        text+" Neuer Termin 7.–13. März 2098"]:
            self.assertFalse(is_already_published(candidate(changed), published))

    def test_application_windows_and_austrian_month_forms(self):
        from watch_official_catalog import signals
        for text, expected in [
            ("Finalrunde 06. Februar 2027 Anmeldeschluss: 17. Jänner 2027. "
             "Anmeldungsgebühr: € 105,- Eingang der Zahlung: 20. Jänner 2027", ["2027-01-17"]),
            ("Die Anmeldung ist geöffnet vom 01.10.2026 bis zum 16.01.2027.", ["2027-01-16"]),
            ("Anmeldung ab 2. Januar 2027. Kurs vom 10. bis zum 12. April 2027", []),
            ("Épreuve finale : le 4 février 2027 Date limite d'inscription : le 24 janvier 2027", ["2027-01-24"]),
            ("Inscriptions jusqu'au jeudi 14 janvier 2027", ["2027-01-14"]),
            ("Asia-Pacific Application Deadline 30 March 2027 Preliminary Results 15 April 2027 "
             "Other regions Application Deadline 15 May 2027 Preliminary Results 30 May 2027",
             ["2027-03-30","2027-05-15"]),
        ]:
            self.assertEqual(signals(text)["deadlines"], expected, text)
        self.assertEqual(signals("Anmeldegebühr beträgt € 30.-")["fees"], [30.0])

    def test_role_titles_and_status_notices(self):
        from watch_official_catalog import signals
        self.assertEqual(identify("Pianiste - chef·fe de chant"), ["opera_coaching"])
        self.assertEqual(identify("Concours international de chant-piano"), ["vocal","collaborative_piano"])
        self.assertEqual(identify("Artistes des Chœurs"), ["vocal"])
        for text in ("Wettbewerb wurde abgesagt", "Vorsingen fällt aus", "Auditions annulées", "Concours annulé"):
            self.assertTrue(signals(text)["cancelled"], text)
        for text in ("Anmeldefrist verlängert", "Inscriptions prolongées"):
            self.assertTrue(signals(text)["extension"], text)
        clause="No responsibility if such an event is cancelled."
        self.assertFalse(signals(clause)["cancelled"])
        self.assertTrue(signals(clause+" Competition is cancelled.")["cancelled"])

    def test_course_metadata_does_not_open_unrelated_sidebars(self):
        from extract_official_opportunity_pages import extract_html_page
        from watch_official_catalog import signals
        html = ('<main>Course <aside id="page-sidebar" class="o-sidebar-grid__sidebar">'
                'Application deadline 13 January 2027, 18:00 (UK time)</aside>'
                '<aside>Application deadline 18 January 2027</aside></main>')
        for host, result in [("www.ram.ac.uk",["2027-01-13"]),("example.org",[])]:
            page = extract_html_page(html, "https://"+host+"/courses/diploma")
            self.assertEqual(signals(page["text"])["deadlines"], result)
