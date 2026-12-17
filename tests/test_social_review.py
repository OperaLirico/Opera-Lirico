import json
from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from discover_italian_vocal_web import parse_feed
import social_inbox as inbox
import social_review as review
from social_sources import accounts, priority_domains, searches

NOW = datetime(2026, 12, 17, 12, tzinfo=review.ROME)
URL = "https://studio.example/bando-2027"
TEXT = ("Operastudio Molise · Falstaff 2027, mezzosoprano, tenore. "
        "Chiusura iscrizioni 28 febbraio 2027. Quota di iscrizione su OperaHub (non rimborsabile) 30 €. "
        "Residenza 27 agosto – 13 settembre 2027. Recite 11 e 12 settembre 2027.")


class SocialReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        row = dict(id="x", source_name="Operastudio Molise", title="Bando 2027 Falstaff",
                   publication_status="published", review_status="verified", publisher_status="official",
                   source_url=URL, fee_eur=30, application_deadline_date="2027-02-28")
        (self.directory / "opportunities.json").write_text(json.dumps({"items":[row]}))
        self.watch = {"records":[{"id":"x","hold":False}], "checks":{URL:{
            "last_success": NOW.isoformat(), "signals":{"deadlines":["2027-02-28"]}}}}

    def check_text(self, text):
        result = review.inspect(text, review.catalog(self.directory, self.watch, NOW), NOW.date())
        self.assertEqual(result["publication_status"], "not_publishable")
        return result

    def test_deadlines_are_not_residencies_or_performances(self):
        result = self.check_text(TEXT)
        self.assertEqual(result["status"], "matched")
        self.assertEqual(result["deadlines"], ["2027-02-28"])
        self.assertEqual(result["dates"], ["2027-08-27","2027-09-11","2027-09-12","2027-09-13"])
        self.assertEqual(result["fees"], [30])
        self.assertEqual(result["voices"], ["女中音","男高音"])

    def test_conflict_cancellation_ambiguity_and_missing_evidence(self):
        for text, status in [
            (TEXT.replace("30 €","40 €"), "conflict"),
            (TEXT.replace("28 febbraio","27 febbraio"), "conflict"),
            (TEXT + " Scadenza 2 marzo 2027.", "ambiguous"),
            (TEXT + " Proroga", "change"),
            (TEXT + " Audizioni annullate", "change"),
            (TEXT.replace("Chiusura iscrizioni","Concerto"), "incomplete"),
            ("Concerto finale della masterclass", "past"),
            (TEXT.replace("2027","2026"), "past"),
            ("", "link_only"),
            ("Masterclass canto lirico, 2027", "unmatched")]:
            with self.subTest(status=status):
                self.assertEqual(self.check_text(text)["status"], status)
        self.watch["records"][0]["hold"] = True
        self.assertEqual(self.check_text(TEXT)["status"],"conflict")

    def test_stale_scans_or_inaccessible_proof_never_confirm(self):
        for extra in ({"scan":True}, {"error":"403"}, {"last_success":"2026-10-10T12:00:00+02:00"},
                      {"signals":{"deadlines":["2027-02-27"]}}):
            with patch.dict(self.watch["checks"][URL],extra):
                self.assertEqual(self.check_text(TEXT)["status"],"incomplete")

    def test_match_residency_without_claiming_the_post_gave_a_deadline(self):
        path = self.directory / "opportunities.json"
        doc = json.loads(path.read_text())
        doc["items"][0]["evidence"] = [{"url": URL, "excerpt": "Residenza 27 agosto – 13 settembre 2027"}]
        path.write_text(json.dumps(doc))
        post = "Audizioni aperte Falstaff Operastudio Molise 27 Agosto – 13 Settembre 2027"
        result = self.check_text(post)
        self.assertEqual(result["status"], "session")
        self.assertEqual(result["official_deadline"], "2027-02-28")
        self.assertEqual(result["deadlines"], [])
        self.assertEqual(self.check_text(post.replace("13 Settembre","14 Settembre"))["status"], "incomplete")
        self.assertEqual(self.check_text(post.replace("2027","2028"))["status"], "incomplete")
        self.watch["checks"][URL]["error"] = "403"
        self.assertNotIn("official_deadline", self.check_text(post))

    def test_generic_musical_terms_and_profiles_do_not_match_a_different_school(self):
        path = self.directory / "opportunities.json"
        doc = json.loads(path.read_text())
        doc["items"][0].update(source_name="Accademia Lirica di Osimo",title="Master Class Programme")
        path.write_text(json.dumps(doc))
        for post in ("Accademia Lirica di Recanati presenta Master Class di canto",
                     "Bando Accademia Lirica di Roma bit.ly/accademialiricaproroga"):
            self.assertEqual(self.check_text(post)["status"], "unmatched")
        for post in ("Ha partecipato a masterclass di perfezionamento vocale", "Audizioni al Congresso"):
            self.assertEqual(self.check_text(post)["status"], "reference")
        self.assertEqual(self.check_text("Bando scaduto! Atelier Opera")["status"],"past")

    def test_account_rotation_excludes_shared_logins_and_theme(self):
        profiles = accounts([{"name":"Studio", "social_profiles":[
            "https://www.facebook.com/profile.php?id=1234", "https://instagram.com/a.b/",
            "https://instagram.com/c_d/", "https://instagram.com/p/xxx", "https://instagram.com/common/",
            "https://instagram.com/qodeinteractive/", "https://facebook.com.invalid/b/"]},
            {"name":"Other", "social_profiles":["https://instagram.com/common"]}])
        self.assertEqual({p["handle"] for p in profiles},{"1234","a.b","c_d"})
        queries = [searches(profiles,i,batch=1) for i in range(2)]
        self.assertNotEqual(queries[0][2],queries[1][2])
        self.assertTrue(all('site:' in q for group in queries for _,q,_ in group))

    def test_feed_labels_and_same_title_different_years(self):
        leads = []
        for site,year in (("Facebook",2028),("Instagram",2028),("Facebook",2029),("example",2030)):
            xml = f"""<rss><channel><item><title>𝐀𝐮𝐝𝐢𝐳𝐢𝐨𝐧𝐢 canto lirico Operastudio Molise {year} - {site}</title>
                 <source url="https://www.{site}.com">{site}</source>
                 <link>https://news.google.com/articles/{site}{year}</link></item></channel></rss>"""
            leads.extend(parse_feed(xml, "Italia", "social:test", NOW.isoformat()))
        self.assertEqual(len(leads),3)
        self.assertTrue(all(x["publication_status"]=="not_publishable" for x in leads))
        report = review.report({"items":leads},self.directory,self.watch)
        self.assertEqual(report["duplicates"],1)
        self.assertEqual(len(report["items"]),2)
        sources = [{"domain":"studio.example","source_names":["Operastudio Molise"]}]
        self.assertEqual(priority_domains([{**leads[0],"freshness_status":"recent"}],sources),{"studio.example"})

    def test_private_posters_resolve_in_memory_only(self):
        changes = []
        def server(path, method="GET", body=None):
            if method == "PATCH":
                changes.append(body)
            elif "?" in path:
                return dict(items=[dict(id="f"*64,text="",has_poster=True)])
            else:
                return dict(poster="encoded image")
        with patch.object(inbox,"recognize",return_value=TEXT):
            records = review.catalog(self.directory,self.watch,NOW)
            self.assertEqual(inbox.process(server,records,NOW.date()),(1,1,0))
        self.assertEqual(changes[0]["analysis"]["status"],"matched")
        self.assertEqual(changes[0]["ocr"],TEXT)
        with self.assertRaises(ValueError):
            inbox.recognize("aW52YWxpZA==")
