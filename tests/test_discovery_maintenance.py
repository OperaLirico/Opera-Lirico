import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import discovery_queue as queue
import watch_official_catalog as watch
from extract_official_opportunity_pages import cooling, merge_page_reviews


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,16,12,tzinfo=watch.ROME)
        self.item = dict(id="sample", title="Audizioni canto", review_status="verified",
                         publication_status="published",publisher_status="official",
                         source_url="https://school.example/audizioni-canto",
                         application_deadline_date="2026-12-20",fee_eur=40)

    def test_partition_keeps_mixed_voice_and_fresh_pages(self):
        rows = [{"url":"https://a.it/"+path} for path in
                ("canto-e-pianoforte","masterclass-violino","graduatoria","canto-2021",
                 "bando?utm_source=a","bando","ammissioni-2021")]
        rows[-1]["sitemap_lastmod"]="2026-12-01"
        active, audit, counts = queue.partition(rows,[],2026)
        self.assertEqual(len(active),3)
        self.assertEqual(len(audit),3)
        self.assertEqual(counts["duplicate"],1)
        self.assertIn(rows[0],active)
        self.assertIn(rows[-1],active)

    def test_bilingual_review_signals(self):
        for phrase in ("Deadline: April 20th, 2027", "Video submission by 20 April 2027",
                       "Termine iscrizioni: 20 aprile 2027","Apply by 20 April, 2027"):
            self.assertEqual(watch.signals(phrase)["deadlines"],["2027-04-20"])
        self.assertEqual(watch.signals("Results notified by 20 April 2027")["deadlines"],[])

    def test_partial_read_is_not_a_cancellation(self):
        self.assertEqual(watch.evaluate(self.item,[{"error":"HTTP 404"}]),[watch.ERROR])

    def test_cancellation_and_fee_alerts(self):
        signals=watch.signals("Audizione annullata. Quota di iscrizione Euro 75,00.")
        issues=watch.evaluate(self.item,[dict(signals=signals)])
        self.assertIn(watch.CANCELLED,issues)
        self.assertIn("报名费用与原文有出入",issues)

    def test_disagreeing_sources_and_ocr(self):
        first = {"signals":{"deadlines":["2026-12-20"]}}
        other = {"signals":{"deadlines":["2026-12-26"]}}
        self.assertIn(watch.CONFLICT,watch.evaluate(self.item,[first,other]))
        issues=watch.evaluate(self.item,[first,dict(other,scan=True)])
        self.assertIn(watch.SCAN,issues)
        self.assertNotIn(watch.MISMATCH,issues)

    def test_extension_cue(self):
        signals=watch.signals("Scadenza prorogata al 28 dicembre 2026")
        self.assertIn(watch.EXTENDED,watch.evaluate(self.item,[dict(signals=signals)]))

    def test_failure_retains_last_known_facts_and_recovers(self):
        url=self.item["source_url"]
        facts=dict(signals={"fees":[40]},last_success="2026-12-10")
        result=watch.inspect_response(url,(None,"http_403",None),facts,self.now)
        self.assertEqual(result["last_success"],facts["last_success"])
        self.assertEqual(result["signals"],facts["signals"])
        self.assertTrue(result["error"])
        body=b"<main>Application fee EUR 55. "+b"Official notice for singers. "*6+b"</main>"
        updated=watch.inspect_response(url,(True,"ok",(body,200,"text/html",url,"")),result,self.now)
        self.assertNotIn("error",updated)
        self.assertIn(watch.CHANGED,watch.evaluate(self.item,[updated]))

    def test_near_deadlines_rechecked_without_hammering_hosts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            later=dict(self.item,id="later",source_url="https://school.example/later",application_deadline_date="2027-02-01")
            old=dict(self.item,id="old",application_deadline_date="2026-12-01")
            (root/"opportunities.json").write_text(json.dumps({"items":[self.item,later,old]}))
            (root/"masterclasses.json").write_text('{"items":[]}')
            def fetch(rows):
                return {x["url"]:(True,"ok",(b"Official public audition details. "*4,200,"text/html",x["url"],"")) for x in rows}
            with patch.object(watch,"fetch_domain",side_effect=fetch):
                r=watch.run(root,self.now)
                self.assertEqual((len(r["records"]),r["requests"]),(2,2))
                self.assertEqual(watch.run(root,self.now+timedelta(hours=1))["requests"],0)
                self.assertEqual(watch.run(root,self.now+timedelta(hours=8))["requests"],1)

    def test_permanent_error_backoff_and_recovery(self):
        now=self.now
        error=dict(url="u",fetch_status="fetch_error",fetch_error="HTTP 404",
                   extracted_at=now.isoformat(),last_seen_at=now.isoformat())
        rows=merge_page_reviews([], [error])
        self.assertFalse(cooling(rows[0],now+timedelta(hours=73)))
        rows=merge_page_reviews(rows,[error])
        self.assertTrue(cooling(rows[0],now+timedelta(hours=73)))
        self.assertNotIn("consecutive_failures",merge_page_reviews(rows,[dict(error,fetch_status="ok")])[0])
    def test_scanned_table_verification_is_bound_to_file_voice_and_deadline(self):
        pdf = "https://school.example/choir.pdf"
        entry = dict(url=pdf, content_sha256="hash", verified_deadline_at="2027-01-28T23:59:00+01:00",
                     page=2, voice_types=["tenor"])
        item = dict(self.item, official_pdf_url=pdf, voice_types=["tenor"], evidence=[entry],
                    application_deadline_at=entry["verified_deadline_at"])
        check = dict(url=pdf, scan=True, digest="hash", signals={"deadlines":["2027-01-19"]})
        self.assertEqual(watch.evaluate(item,[check]), [])
        self.assertEqual(watch.verified_deadline(item,check)["date"], "2027-01-28")
        for changed in [dict(item, voice_types=["soprano"]), dict(item, application_deadline_at="2027-01-19")]:
            self.assertIn(watch.REPLACED, watch.evaluate(changed,[check]))
        self.assertIn(watch.REPLACED,watch.evaluate(item,[dict(check,digest="new")]))
        self.assertIn(watch.REPLACED,watch.HARD)
        self.assertIn(watch.ERROR,watch.evaluate(item,[dict(check,error="HTTP 404")]))
        self.assertIn(watch.SCAN,watch.evaluate(item,[dict(check,url=pdf+"?v=2")]))
        self.assertIn(watch.CANCELLED,watch.evaluate(item,[check,{"signals":{"cancelled":True}}]))

    def test_workflow_uses_fresh_main_for_writes_and_event_revision_for_prs(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/italy-vocal-discovery.yml").read_text()
        job = workflow.split("\n  discover:\n", 1)[1].split("\n  private-inbox:", 1)[0]
        self.assertIn("    if: github.event_name == 'pull_request' || github.ref == 'refs/heads/main'\n", job)
        checkouts = [s for s in job.split("\n      - name: ") if "uses: actions/checkout@" in s]
        self.assertEqual(len(checkouts), 2)
        writer, pr = checkouts
        self.assertIn("if: github.event_name != 'pull_request'", writer)
        self.assertIn("ref: refs/heads/main", writer)
        self.assertIn("if: github.event_name == 'pull_request'", pr)
        self.assertNotIn("ref:", pr)  # checkout uses the triggering merge SHA
        self.assertIn("persist-credentials: false", pr)
