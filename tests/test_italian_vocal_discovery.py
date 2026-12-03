import unittest
from datetime import date
from discover_italian_vocal_web import (REGIONS, classify, load_institution_seeds, merge_leads, parse_feed, resolve_region, select_institution_batch, freshness_status, load_music_network_seeds, music_network_query, select_music_network_batch, with_recency, extract_event_dates, event_date_status)


class ItalianVocalDiscoveryTests(unittest.TestCase):
    def test_three_rotating_batches_cover_all_twenty_regions(self):
        from discover_italian_vocal_web import select_region_batch
        first = select_region_batch(0, 7)
        second = select_region_batch(7, 7)
        third = select_region_batch(14, 7)
        self.assertEqual(len(first), 7)
        self.assertEqual(len(second), 7)
        self.assertEqual(len(third), 6)
        self.assertEqual(len(set(first + second + third)), 20)

    def test_region_batch_wraps_after_last_region_without_overlap(self):
        from discover_italian_vocal_web import select_region_batch
        tail = select_region_batch(18, 7)
        self.assertEqual(tail, ["Valle d'Aosta", "Veneto"])
        self.assertEqual(select_region_batch(0, 7)[0], "Abruzzo")

    def test_official_mur_seed_inventory_has_72_institutions_in_all_regions(self):
        seeds = load_institution_seeds()
        self.assertEqual(len(seeds), 72)
        self.assertEqual({row["region"] for row in seeds}, set(REGIONS))
        self.assertTrue(all(row["official_website"].startswith("https://") for row in seeds))

    def test_institution_batches_rotate_without_losing_seeds(self):
        first = select_institution_batch(0, 4)
        second = select_institution_batch(4, 4)
        self.assertEqual(len(first), 4)
        self.assertEqual(len(second), 4)
        self.assertEqual(len({row["name"] for row in first + second}), 8)
        tail = select_institution_batch(70, 4)
        self.assertEqual(len(tail), 2)
        self.assertEqual(select_institution_batch(0, 4)[0]["name"], first[0]["name"])

    def test_music_network_seed_directory_has_curated_opera_and_music_organizations(self):
        organizations = load_music_network_seeds()
        self.assertGreaterEqual(len(organizations), 250)
        self.assertTrue(all(row["name"] and row["region"] for row in organizations))
        self.assertTrue({row["region"] for row in organizations}.issubset(set(REGIONS)))

    def test_music_network_batches_rotate_without_overlap(self):
        organizations = load_music_network_seeds()
        first = select_music_network_batch(0, 4)
        second = select_music_network_batch(4, 4)
        self.assertEqual(len(first), 4)
        self.assertEqual(len(second), 4)
        self.assertEqual(len({row["name"] for row in first + second}), 8)
        tail = select_music_network_batch(len(organizations) - 2, 4)
        self.assertEqual(len(tail), 2)

    def test_inventory_covers_all_twenty_regions(self):
        self.assertEqual(len(REGIONS), 20)
        self.assertIn("Umbria", REGIONS)
        self.assertIn("Sicilia", REGIONS)
        self.assertIn("Valle d'Aosta", REGIONS)

    def test_region_is_inferred_from_event_not_search_query(self):
        self.assertEqual(resolve_region("Masterclass a Chieti", "")[0], "Abruzzo")
        self.assertEqual(resolve_region("Concorso lirico nelle Marche", "")[0], "Marche")
        self.assertEqual(resolve_region("Masterclass online", "")[0], "unverified")

    def test_multiple_city_matches_remain_unverified(self):
        region, confidence = resolve_region("Masterclass tra Venezia e Perugia", "")
        self.assertEqual(region, "unverified")
        self.assertEqual(confidence, "multiple_region_matches")

    def test_parse_feed_keeps_social_media_as_unverified_lead(self):
        xml = """<?xml version="1.0"?>
        <rss><channel><item>
          <title>Masterclass di canto lirico a Perugia</title>
          <link>https://news.google.com/rss/articles/example</link>
          <description>Corso con soprano e tenore.</description>
          <source url="https://www.instagram.com/koca_perugia/">Instagram</source>
          <pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>
        </item></channel></rss>"""
        rows = parse_feed(xml, "Umbria", "region:Umbria", "2026-12-03T10:00:00+01:00")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["category"], "masterclass")
        self.assertEqual(rows[0]["publisher_type"], "social_media")
        self.assertEqual(rows[0]["region"], "Umbria")
        self.assertEqual(rows[0]["query_region"], "Umbria")
        self.assertEqual(rows[0]["review_status"], "pending_source_verification")
        self.assertEqual(rows[0]["publication_status"], "not_publishable")

    def test_institution_course_catalogue_page_is_not_mislabelled_as_an_opportunity(self):
        xml = """<rss><channel><item>
          <title>Canto Jazz - Conservatorio Alfredo Casella</title>
          <link>https://consaq.it/canto-jazz</link>
          <description>Descrizione del corso di canto jazz.</description>
          <source url="https://www.consaq.it/">Conservatorio Casella</source>
        </item></channel></rss>"""
        rows = parse_feed(xml, "Abruzzo", "institution:Conservatorio Casella", "now")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["category"], "institutional_vocal_reference")

    def test_conservatory_staff_rankings_are_not_singer_opportunities(self):
        xml = """<rss><channel><item>
          <title>Graduatoria d'istituto provvisoria AFAM020 Canto</title>
          <link>https://conservatorio.example/graduatoria</link>
          <description>Graduatoria per personale docente.</description>
          <source url="https://conservatorio.example/">Conservatorio</source>
        </item></channel></rss>"""
        rows = parse_feed(xml, "Calabria", "institution:Conservatorio", "now")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["category"], "institutional_vocal_reference")

    def test_event_date_extraction_and_past_future_status(self):
        dates = extract_event_dates("Audizioni il 29 novembre 2026; masterclass 14 e 15 dicembre 2026")
        self.assertEqual(dates, ["2026-11-29", "2026-12-14", "2026-12-15"])
        self.assertEqual(event_date_status(["2026-11-29"], today=date(2026, 12, 3)), "past_dates_only")
        self.assertEqual(event_date_status(["2026-12-14"], today=date(2026, 12, 3)), "contains_future_date")
        self.assertEqual(extract_event_dates("Concorso il 25/01/2027"), ["2027-01-25"])
        self.assertEqual(event_date_status([], today=date(2026, 12, 3)), "unknown")

    def test_search_queries_are_limited_to_a_rolling_365_day_window(self):
        self.assertEqual(
            with_recency('"masterclass canto" Italia', today=date(2026, 12, 3)),
            '"masterclass canto" Italia after:2025-12-03',
        )

    def test_source_date_is_marked_stale_or_recent(self):
        self.assertEqual(freshness_status("Tue, 01 Dec 2026 10:00:00 GMT"), "recent")
        self.assertEqual(freshness_status("Tue, 01 Dec 2020 10:00:00 GMT"), "stale")
        self.assertEqual(freshness_status(""), "unknown")

    def test_vocal_biography_without_an_opportunity_signal_is_excluded(self):
        xml = """<rss><channel><item>
          <title>Cantanti lirici nuoresi: il tenore racconta la sua carriera</title>
          <link>https://news.example/tenore-profile</link>
          <description>Profilo di un cantante lirico e della sua carriera artistica.</description>
          <source url="https://news.example/">News</source>
        </item></channel></rss>"""
        self.assertEqual(parse_feed(xml, "Sardegna", "region:Sardegna", "now"), [])

    def test_teacher_recruitment_notice_is_not_a_singer_audition(self):
        xml = """<rss><channel><item>
          <title>Concorso pubblico per docente AFAM032 Canto pop</title>
          <link>https://conservatorio.example/docente-canto</link>
          <description>Reclutamento per un posto di personale docente.</description>
          <source url="https://conservatorio.example/">Conservatorio</source>
        </item></channel></rss>"""
        rows = parse_feed(xml, "Campania", "institution:Conservatorio", "now")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["category"], "institutional_vocal_reference")

    def test_music_network_query_checks_official_domain_when_available(self):
        query = music_network_query({
            "name": "Opera Theatre Example",
            "official_website": "https://www.example-opera.it/",
        })
        self.assertIn('site:example-opera.it', query)
        self.assertIn('"Opera Theatre Example"', query)
        self.assertIn("masterclass", query)

    def test_network_query_keeps_a_real_vocal_workshop(self):
        xml = """<rss><channel><item>
          <title>Workshop di canto lirico per giovani cantanti</title>
          <link>https://academy.example/workshop-canto</link>
          <description>Workshop di canto lirico con iscrizioni aperte.</description>
          <source url="https://academy.example/">Academy</source>
        </item></channel></rss>"""
        rows = parse_feed(xml, "Toscana", "music_network:Accademia", "now")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["category"], "masterclass")

    def test_parse_feed_rejects_reality_tv_auditions_even_if_voice_terms_appear(self):
        xml = """<rss><channel><item>
          <title>Audizioni X Factor: il soprano ospite canta una romanza</title>
          <link>https://news.google.com/rss/articles/tv-noise</link>
          <description>Audizioni televisive e contenuti di intrattenimento.</description>
          <source url="https://www.instagram.com/">Instagram</source>
        </item></channel></rss>"""
        self.assertEqual(parse_feed(xml, "Italia", "social:test", "now"), [])

    def test_parse_feed_rejects_generic_auditions_without_vocal_opportunity_context(self):
        xml = """<rss><channel><item>
          <title>Audizioni al Congresso: dichiarazioni dell'amministratore</title>
          <link>https://news.google.com/rss/articles/non-vocal</link>
          <description>Discussione e audizione pubblica.</description>
          <source url="https://example.org">Example</source>
        </item></channel></rss>"""
        self.assertEqual(parse_feed(xml, "Italia", "test", "now"), [])

    def test_parse_feed_ignores_non_vocal_noise(self):
        xml = """<rss><channel><item>
          <title>Masterclass di violino</title>
          <link>https://example.org/violin</link>
          <description>Corso per violinisti.</description>
          <source url="https://example.org">Example</source>
        </item></channel></rss>"""
        self.assertEqual(parse_feed(xml, "Lazio", "test", "now"), [])

    def test_merge_preserves_manual_review_state_and_query_regions(self):
        old = [{
            "article_url": "https://example.org/event",
            "review_status": "verified",
            "publication_status": "published",
            "review_notes": "Checked against organizer",
            "discovered_at": "old",
            "query_region": "Veneto",
            "query_regions": ["Veneto"],
            "region": "unverified",
            "discovery_query": "region:Veneto",
        }]
        fresh = [{
            "article_url": "https://example.org/event",
            "review_status": "pending_source_verification",
            "publication_status": "not_publishable",
            "discovered_at": "new",
            "query_region": "Marche",
            "query_regions": ["Marche"],
            "region": "Marche",
            "region_confidence": "title_or_description_match",
            "discovery_query": "region:Marche",
        }]
        merged, added = merge_leads(old, fresh)
        self.assertEqual(added, 0)
        self.assertEqual(merged[0]["review_status"], "verified")
        self.assertEqual(merged[0]["publication_status"], "published")
        self.assertEqual(merged[0]["discovery_queries"], ["region:Marche", "region:Veneto"])
        self.assertEqual(merged[0]["review_notes"], "Checked against organizer")
        self.assertEqual(merged[0]["query_regions"], ["Marche", "Veneto"])
        self.assertEqual(merged[0]["region"], "Marche")

    def test_classifies_auditions_separately(self):
        category, _ = classify("Audizioni per cantanti lirici", "", "https://theatre.example")
        self.assertEqual(category, "audition_or_competition")


if __name__ == "__main__":
    unittest.main()
