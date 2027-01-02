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

    def test_long_programme_discounts_are_not_application_windows(self):
        from extract_official_opportunity_pages import page_text, MAX_TEXT
        url=self.item["source_url"]
        source=("<main>Scholarship application deadline · 14 February 2027. "
                "Discount deadline · 28 February 2027. "+("Piano faculty biography. "*2100)+
                "Programme dates · 11–18 July 2027. Registration deadline · 10 June 2027 "
                "(subject to availability)</main>").encode()
        response=(True,"ok",(source,200,"text/html",url,""))
        # Discovery still sees only a bounded excerpt. The monitor consumes the
        # remaining text in memory only for already verified, dated directions.
        page,_=page_text(source,"text/html",url)
        self.assertEqual(len(page["text"]),MAX_TEXT)
        first=watch.inspect_response(url,response,{},self.now)
        self.assertEqual(first["signals"]["deadlines"],["2027-02-14"])
        full=watch.inspect_response(url,response,first,self.now,dated_tracks=True)
        self.assertEqual(full["signals"]["deadlines"],["2027-02-14","2027-06-10"])
        self.assertNotIn("biography",json.dumps(full))
        self.assertEqual(watch.signals("Early bird deadline: 28 February 2027")["deadlines"],[])
        self.assertEqual(watch.signals("Scadenza dello sconto: 28 febbraio 2027")["deadlines"],[])
        self.assertEqual(watch.signals("Discount available. Apply by 10 June 2027")["deadlines"],["2027-06-10"])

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

    def test_contract_renewal_is_not_a_deadline_extension(self):
        sentence = "Il periodo di assunzione sarà sino al 30 settembre 2027, salvo proroghe."
        self.assertEqual(watch.signals("Domanda da trasmettere entro e non oltre le ore 23 . 59 del 31 gennaio 202 7")["deadlines"], ["2027-01-31"])
        self.assertFalse(watch.signals(sentence)["extension"])
        self.assertTrue(watch.signals(sentence + " Scadenza prorogata al 15 febbraio.")["extension"])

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

    def test_fee_transition_requires_exact_pinned_document_and_local_window(self):
        web = "https://school.example/competition"
        pdf = web + ".pdf"
        periods = [{"from":"2026-10-15", "through":"2026-12-31", "amount":100},
                   {"from":"2027-01-01", "through":"2027-01-31", "amount":150}]
        proof = dict(url=pdf, content_sha256="b"*64, page=2, fee_periods_eur=periods)
        record = dict(announcement_url=web, official_pdf_url=pdf, application_deadline_date="2027-01-31",
                      timezone="Europe/Rome", evidence=[proof], last_verified_at="2026-12-14T12:00:00+01:00")
        stamp = "2026-12-31T23:00:00+00:00"
        current = dict(url=web, last_success=stamp, previous_signals={"fees":[100]},
                       changed_at=stamp, signals={"fees":[150]}, digest="a"*64)
        rules = dict(url=pdf, last_success=stamp, signals={"deadlines":["2027-01-31"]}, digest="b"*64)
        self.assertEqual(watch.evaluate(record, [current, rules]), [])
        self.assertIn(watch.CHANGED, watch.evaluate(dict(record,evidence=[]), [current, rules]))
        early = "2026-12-31T22:59:59+00:00"
        for change in (dict(changed_at=early), dict(last_success=early), dict(signals={"fees":[200]}),
                       dict(signals={"fees":[150,50]}), dict(previous_signals={"fees":[80]}),
                       dict(signals={"fees":[]}), dict(changed_at="2027-01-01")):
            self.assertTrue(watch.HARD.intersection(watch.evaluate(record, [current|change, rules])), change)
        for checks in ([current], [rules], [current, dict(rules,digest="c"*64)], [current,dict(rules,error="blocked")],
                       [current, dict(rules,scan=True)], [current,current,rules], [dict(current,url=web+"/other"),rules]):
            self.assertIn(watch.REPLACED, watch.evaluate(record,checks))
        for change in (dict(page=None), dict(fee_periods_eur=[periods[0]]),
                       dict(fee_periods_eur=[periods[0],dict(periods[1], **{"from":"2026-12-31"})]),
                       dict(fee_periods_eur=[periods[0],dict(periods[1],through="2027-02-01")])):
            self.assertIn(watch.REPLACED,watch.evaluate(dict(record,evidence=[proof|change]),[current,rules]))
        self.assertIn(watch.CANCELLED,watch.evaluate(record,[dict(current,signals={"fees":[150],"cancelled":True}),rules]))
        self.assertIn(watch.MISMATCH,watch.evaluate(record,[current,dict(rules,signals={"deadlines":["2027-01-29"]})]))
        self.assertIn("报名费用与原文有出入",watch.evaluate(dict(record,fee_eur=100),[current,rules]))

    def test_publisher_spread_protects_reserved_and_rotating_work(self):
        def row(host, n, priority=False):
            return dict(url=f"https://{host}/{n}", source_domain=host, _selected_as_priority=priority)
        reserved = [row('A',0,True)]
        regular = [row('A',i) for i in range(1,67)]+[row('B',0)]
        pool = reserved+regular+[row(str(i%10), i) for i in range(100)]
        selected = queue.spread_publishers(regular,pool,reserved)
        self.assertEqual(len(selected),67)
        self.assertEqual(len({r['url'] for r in selected}),67)
        self.assertNotIn(reserved[0],selected)
        self.assertEqual([x for x in selected if not x["_selected_as_priority"]],regular[:7])
        self.assertEqual(len({r['source_domain'] for r in selected}),12)
        self.assertEqual(sum(r['source_domain']=='A' for r in selected),7)
        self.assertEqual(queue.spread_publishers(regular,regular,reserved),regular)
        self.assertFalse(any(x["_selected_as_priority"] for x in regular))
        protected = [row('A',i,True) for i in range(8)]
        anchor = queue.spread_publishers(regular, pool[68:], protected)
        self.assertEqual(anchor[0],regular[0])
        self.assertFalse(anchor[0]["_selected_as_priority"])

    def test_publisher_spread_never_starves_a_contiguous_backlog(self):
        from collections import Counter
        rows=[dict(url=f"{site}/{i}",source_domain=site,_selected_as_priority=False)
              for site,count in (("big",66),("small",3),("school",15),("third",30)) for i in range(count)]
        start=0
        observed=Counter()
        for _ in range(18):
            pool=rows[start:]+rows[:start]
            batch=queue.spread_publishers(pool[:18],pool,[])
            self.assertEqual(len({r["url"] for r in batch}),18)
            prefix=[r for r in batch if not r["_selected_as_priority"]]
            self.assertTrue(prefix)
            self.assertEqual(prefix,pool[:len(prefix)])
            start=(start+len(prefix))%len(rows)
            observed.update(r["url"] for r in batch)
        self.assertEqual(set(observed),{r["url"] for r in rows})

    def test_next_direction_drives_watch_and_unreadable_is_reversible(self):
        record = dict(self.item, tracks=[
            {"application_deadline_at":"2026-12-16T10:00:00+01:00"},
            {"application_deadline_date":"2026-12-18"},
            {"application_deadline_date":"2027-03-01"}])
        self.assertEqual(watch.days_until_application(record,self.now),2)
        self.assertTrue(watch.needs_confirmation(record,self.now,2,[],{}))
        self.assertFalse(watch.needs_confirmation(record,self.now,2,[{}],{}))
        self.assertFalse(watch.needs_confirmation(record,self.now,2,[],{"pdf":True}))
        self.assertFalse(watch.needs_confirmation(record,self.now,8,[],{}))
        recent=dict(record,last_verified_at=self.now.isoformat())
        self.assertFalse(watch.needs_confirmation(recent,self.now,2,[],{}))
        evening=datetime(2026,12,17,1,tzinfo=watch.ROME)
        self.assertEqual(watch.days_until_application(dict(self.item,timezone="America/New_York"),evening),4)

    def test_application_window_requires_same_reviewed_intake(self):
        phrase="11. Jänner 2027 – 17. Februar 2027 (Studienbeginn Wintersemester 2027/28)"
        row=dict(self.item,window_evidence=phrase)
        url=row["source_url"]
        def check(text):
            body=("<main>Opernkorrepetition – Anmeldezeitraum für die Zulassungsprüfung: "+text+"</main>").encode()
            return watch.inspect_response(url,(True,"ok",(body,200,"text/html; charset=UTF-8",url,"")),
                                          {},self.now,windows=[phrase])
        self.assertEqual(watch.evaluate(row,[check(phrase)]),[])
        self.assertIn(watch.REPLACED,watch.evaluate(row,[check(phrase.replace("17.","16."))]))
        self.assertIn(watch.REPLACED,watch.evaluate(row,[check(phrase.replace("2027/28","2028/29"))]))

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
    def test_scanned_notice_binds_date_only_review_to_discipline_and_bytes(self):
        pdf = "https://school.example/coach.pdf"
        def inspect(body):
            return watch.inspect_response(pdf, (True, "ok", (body, 200, "application/pdf", pdf, "")),
                                          {}, self.now, reviewed_scan=True)
        check = inspect(b"%PDF-reviewed")
        entry = dict(url=pdf, content_sha256=check["digest"], page=2, voice_types=[],
                     disciplines=["opera_coaching"], verified_deadline_date="2026-12-20")
        row = dict(self.item, official_pdf_url=pdf, voice_types=[], disciplines=entry["disciplines"], evidence=[entry])
        self.assertEqual(watch.evaluate(row, [check]), [])
        self.assertIn(watch.REPLACED, watch.evaluate(row, [inspect(b"%PDF-replaced")]))
        for different in (dict(row, disciplines=["piano"]), dict(row, application_deadline_date="2026-12-21")):
            self.assertIn(watch.REPLACED, watch.evaluate(different, [check]))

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
        pr, writer = workflow.split("\n  validate-pr:\n", 1)[1].split("\n  discover:\n", 1)
        writer = writer.split("\n  private-inbox:", 1)[0]
        self.assertIn("if: github.event_name != 'pull_request' && github.ref == 'refs/heads/main'", writer)
        self.assertIn("contents: write", writer)
        self.assertIn("contents: read", pr)
        self.assertNotIn(": write", pr)
        self.assertNotIn("git push", pr)
        self.assertIn("&discovery-tests", pr)
        self.assertIn("*discovery-tests", writer)
        self.assertEqual(writer.count("uses: actions/checkout@"), 1)
        self.assertEqual(pr.count("uses: actions/checkout@"), 1)
        self.assertIn("ref: refs/heads/main", writer)
        self.assertIn("if: github.event_name == 'pull_request'", pr)
        self.assertNotIn("ref:", pr)  # checkout uses the triggering merge SHA
        self.assertIn("persist-credentials: false", pr)


class OfficialRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 29, 15, tzinfo=watch.ROME)
        self.url = "https://school.example/admission/"
        self.old = dict(url=self.url, source_domain="school.example", fetch_status="fetch_error",
                        fetch_error="TimeoutError: read timed out", review_status="pending_source_verification",
                        publication_status="not_publishable", last_seen_at="2026-12-27T14:00:00+01:00")

    def test_base_href_handles_bari_without_cross_origin_or_email(self):
        from discover_official_source_endpoints import parse_rss_links
        from extract_official_opportunity_pages import navigation_links, extract_html_page
        root = "https://www.consba.it/"
        page = root + "it/6584/ammissioni"
        relative = ('<main><a href="it/3695/bandi-di-concorso">Bandi di concorso</a>'
                    '<a href="../it/ammissioni2026-2027">Ammissioni</a>'
                    '<a href="it/concorso-canto.pdf">Canto</a></main>')
        base = '<base href="' + root + '"><base href="https://other.example/">'
        self.assertEqual({x["url"] for x in navigation_links(base + relative, page)},
                         {root + "it/3695/bandi-di-concorso", root + "it/ammissioni2026-2027"})
        self.assertEqual(extract_html_page(base + relative, page)["pdf_links"], [root + "it/concorso-canto.pdf"])
        self.assertEqual(parse_rss_links(base + '<link rel="alternate" type="application/rss+xml" href="rss">',page),
                         [root + "rss"])
        for bad in ("//other.example/", "http://www.consba.it/", "https://user@www.consba.it/", "javascript:alert()"):
            self.assertEqual(queue.document_base(page, bad), page)

    def test_repair_budget_cooldown_and_sitemap_eviction(self):
        from extract_official_opportunity_pages import recovery_batch, next_retry
        def picks(row):
            return recovery_batch({self.url:row}, {}, {"school.example": {}}, self.now, 1)
        self.assertEqual(picks(self.old)[0]["url"], self.url)
        for error in ("HTTP 403", "HTTP 404", "HTTP 429", "too_large", "HTTP 200"):
            self.assertFalse(picks(dict(self.old, fetch_error=error)))
        for change in (dict(last_seen_at=self.now.isoformat()), dict(consecutive_failures=4),
                       dict(review_status="approved"), dict(source_domain="other.example"),
                       dict(retry_after=next_retry("90000",self.now))):
            self.assertFalse(picks(self.old | change))
        self.assertIsNone(next_retry("invalid", self.now))
        self.assertTrue(cooling(dict(self.old,retry_after=next_retry("Fri, 01 Jan 2027 00:00:00 GMT",self.now)), self.now))
        many = {self.url+str(i):dict(self.old, url=self.url+str(i)) for i in range(20)}
        self.assertEqual(len(recovery_batch(many, {}, {"school.example": {}}, self.now, 20)), 8)
        self.assertEqual(len(recovery_batch(many, {}, {"school.example": {}}, self.now, 3)), 3)

    def test_milan_article_after_main_and_false_successes(self):
        from extract_official_opportunity_pages import extract_html_page, readable_recovery
        raw = ('<link rel="canonical" href="/admission/"><title>Workshop</title>'
               '<main><h1>Workshop</h1></main><section class="entry-content-wrapper">'
               + 'Date, luogo e programma della selezione di canto. '*4 + '</section>')
        page = extract_html_page(raw, self.url)
        self.assertTrue(readable_recovery(self.old, page, self.url, "html"))
        for change in ({"text":"short"}, {"title":"Just a moment..."}, {"canonicals":[]},
                       {"canonicals":[self.url]*2}, {"canonicals":["https://school.example/"]}):
            self.assertFalse(readable_recovery(self.old, page | change, self.url, "html"))
        self.assertFalse(readable_recovery(self.old, page, "https://other.example/", "html"))
        other = self.url + "different-notice/"
        self.assertFalse(readable_recovery(self.old | dict(final_url=other),
                                           page | dict(canonicals=[other]), other, "html"))
        self.assertFalse(readable_recovery(self.old, page, self.url, "pdf_no_text"))

    def test_receipt_rejects_rewrites_missing_items_and_approval(self):
        from rea_weekly_check import verify_recovery
        url = self.url
        observation = dict(self.old, fetch_status="ok", content_sha256="b"*64, title="Audizioni",
                           extraction_status="html", final_url=url, content_excerpt="test " * 20,
                           last_seen_at=self.now.isoformat(),extracted_at=self.now.isoformat())
        observation.pop("fetch_error")
        def verify(rows):
            return verify_recovery({url:self.old}, rows, [observation], {url}, {url:(url,"b"*64)})
        self.assertEqual(len(verify([observation])["restored"]), 1)
        for change in (dict(content_sha256="f"*64), dict(content_excerpt="changed"),
                       dict(final_url="https://other.example/"), dict(review_status="verified"),
                       dict(publication_status="published"), dict(last_seen_at=self.old["last_seen_at"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify([observation | change])
        with self.assertRaises(ValueError):
            verify([observation, observation])
        with self.assertRaises(ValueError):
            verify_recovery({url:self.old},[observation],[],{url},{})
        with self.assertRaises(ValueError):
            verify_recovery({url:self.old},[observation],[observation],{url},{url:(url,"e"*64)})

    def test_incomplete_or_over_budget_reads_never_pass(self):
        from unittest.mock import MagicMock
        from io import BytesIO
        import extract_official_opportunity_pages as m
        for size, data, reason in [(5000001,b"<html>","too_large"), (450,b"body","incomplete_body")]:
            response = MagicMock(status=200, headers={"Content-Length":str(size)})
            response.__enter__.return_value = response
            response.read.side_effect = BytesIO(data).read
            with patch.object(m.urllib.request, "urlopen", return_value=response):
                result = m.fetch_page(self.url)
            self.assertEqual((result[0],result[-1]),(b"",reason))
            if reason == "too_large":
                response.read.assert_called_once_with(5)

    def test_only_one_known_authorized_redirect(self):
        from unittest.mock import Mock
        import extract_official_opportunity_pages as m
        req = m.urllib.request.Request(self.url)
        def follow(guard, url):
            return guard.redirect_request(req,None,301,"",{},url)
        robot = Mock()
        target = self.url+"new"
        guard = m.RecoveryRedirect(target,robot)
        self.assertIsNone(follow(guard, "https://school.example/"))
        robot.can_fetch.return_value = False
        self.assertIsNone(follow(guard, target))
        robot.can_fetch.return_value = True
        self.assertEqual(follow(guard, target).full_url, target)
        self.assertIsNone(follow(guard, target))
        for bad in ("http://school.example/new", "https://elsewhere.example/new"):
            self.assertIsNone(follow(m.RecoveryRedirect(bad,robot),bad))

    def test_integrated_retry_and_attachment_hold(self):
        import extract_official_opportunity_pages as m
        from rea_weekly_check import fetch_summary
        short = self.url + "rules"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = root / "links"
            ledger = root / "pages"
            ledger.write_text(json.dumps({"pages":[self.old,dict(self.old,url=short)]}))
            catalog.write_text(json.dumps({"sources":[{"domain":"school.example"}],
                                            "items":[{"url":self.url,"source_domain":"school.example"}]}))
            def observe(group):
                self.assertEqual({r["url"] for r in group}, {self.url,short})
                self.assertEqual(len(group),2)
                out = {}
                for row in group:
                    url = row["url"]
                    html = f'<title>Selection</title><link rel="canonical" href="{url}"><main>'
                    html += "Official application dates for vocal students. " * 3 if url == self.url else (
                        '<a href="/rules.pdf">Download</a></main><footer><a href="/policy.pdf">Policy</a></footer>')
                    out[url] = (True,"loaded",(html.encode(),200,"text/html",url,""))
                return out
            with patch.multiple(m,ROOT=root,ENDPOINTS=catalog,OUTPUT=ledger,fetch_domain=observe,
                                now_iso=lambda:self.now.isoformat(),OPPORTUNITY_SEED_FILE=root/"absent"):
                run = m.run_extraction(14,coverage_limit=1)
            latest = json.loads(ledger.read_text())
            self.assertEqual((run["pages_read"],run["recovery"]["scheduled"]),(1,2))
            self.assertEqual(fetch_summary(latest)["confirmed_recoveries"],1)
            self.assertEqual(fetch_summary(latest)["fetch_errors"],1)
            self.assertEqual(run["recovery"]["pending"],[dict(url=short,result="unconfirmed_content")])
            self.assertEqual([x["url"] for x in json.loads(catalog.read_text())["items"]],
                             [self.url,"https://school.example/rules.pdf"])

    def test_transfer_between_queues_never_counts_as_repaired(self):
        from rea_weekly_check import reconcile_failures, fetch_summary
        from extract_official_opportunity_pages import recovery_batch
        later = dict(self.old,fetch_status="robots_unavailable",robots_status="http_202")
        new = dict(self.old,url=self.url+"next",fetch_error="HTTP 404")
        result = reconcile_failures([self.old], [later,new])
        self.assertEqual(result,dict(before=1,added=1,read=0,after=2,waiting_for_policy=1,missing=0))
        rollup = fetch_summary({"pages":[later,new]})
        self.assertEqual((rollup["fetch_errors"],rollup["unresolved_reads"]), (1,2))
        self.assertEqual(reconcile_failures([later],[])["missing"],1)
        with self.assertRaises(ValueError):
            reconcile_failures([later],[dict(later,fetch_status="ok")])
        self.assertEqual(len(recovery_batch({self.url:later}, {}, {"school.example":{}}, self.now,1)),1)
        for status in ("blocked_by_robots","ok"):
            self.assertFalse(recovery_batch({self.url:dict(later,fetch_status=status)}, {},
                                            {"school.example":{}}, self.now,1))

    def test_recovery_only_uses_fresh_policy_and_never_resets_sweep(self):
        import extract_official_opportunity_pages as m
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = root / "links"
            ledger = root / "pages"
            attempt = dict(self.old,fetch_status="robots_unavailable",robots_status="http_202")
            snapshot = {"pages":[attempt],"next_page_index":5, "updated_at":self.old["last_seen_at"],
                        "runs":[{"pages_checked":228}]}
            ledger.write_text(json.dumps(snapshot))
            catalog.write_text(json.dumps({"sources":[{"domain":"school.example"}],"items":[]}))
            body = ('<link rel="canonical" href="/admission/"><title>Notice</title>'
                    '<main>'+"Official entry requirements and instructions. "*3+'</main>').encode()
            with patch.multiple(m,ROOT=root,ENDPOINTS=catalog,OUTPUT=ledger, OPPORTUNITY_SEED_FILE=root/"absent",
                                now_iso=lambda:self.now.isoformat()), patch.object(m,"get_robots") as policy, \
                    patch.object(m,"fetch_page") as page:
                policy.return_value = (None,"http_202")
                with self.assertRaises(RuntimeError):
                    m.run_extraction(recovery_only=True)
                page.assert_not_called()
                self.assertEqual(json.loads(ledger.read_text()),snapshot)
                import urllib.robotparser
                robot = urllib.robotparser.RobotFileParser()
                robot.parse(["User-agent: *","Allow: /"])
                policy.return_value = (robot,"loaded")
                page.return_value = (body,200,"text/html",self.url,"")
                run = m.run_extraction(recovery_only=True)
                self.assertEqual(run["failure_balance"]["read"],1)
                post = json.loads(ledger.read_text())
                for key in ("runs","updated_at","next_page_index"):
                    self.assertEqual(post[key], snapshot[key])
                self.assertEqual(post["pages"][0]["fetch_status"],"ok")
                self.assertNotIn("robots_status",post["pages"][0])
                self.assertEqual(m.run_extraction(recovery_only=True)["pages_checked"],0)
                self.assertEqual(page.call_count,1)

    def test_robots_challenge_is_not_an_empty_policy(self):
        from unittest.mock import MagicMock
        import extract_official_opportunity_pages as m
        for code, body, expected in ((202,b"later","http_202"),(200,b"<!doctype html>captcha","html_instead_of_robots"),
                                     (200,b"x"*500001,"oversize_robots")):
            response = MagicMock(status=code)
            response.__enter__.return_value = response
            response.read.return_value = body
            with patch.object(m.urllib.request,"urlopen",return_value=response):
                self.assertEqual(m.get_robots(self.url),(None,expected))

    def test_chorus_audition_does_not_require_a_named_voice_type(self):
        from extract_official_opportunity_pages import classify_page
        def kind(title, text=""):
            return classify_page(title, "", text, self.url)["classification"]
        self.assertEqual(kind("Selezione di coristi per la formazione del Coro", "Coro e orchestra"),
                         "potential_vocal_opportunity")
        self.assertEqual(kind("Domanda di Partecipazione alla Selezione del Coro di Voci Bianche"),
                         "potential_vocal_opportunity")
        self.assertEqual(kind("Audizioni coro di voci bianche", "I bambini che hanno presentato domanda sono convocati"),
                         "vocal_reference")
        self.assertEqual(kind("Graduatoria audizioni coro"), "vocal_reference")
        for other in ("Ammissione direzione di coro", "Bando di concorso per maestro del coro",
                      "Bando per pianoforte", "Concorso di composizione per coro"):
            self.assertNotEqual(kind(other),"potential_vocal_opportunity")

    def test_sidebar_markers_are_not_an_article_or_its_attachments(self):
        import extract_official_opportunity_pages as m
        url = "https://www.fondazioneguidodarezzo.com/chorus/"
        head = (f'<meta property="og:url" content="{url}"><meta property="og:type" content="article">'
                '<link rel="canonical" href="/chorus/"><title>Coro</title>')
        body = ('<div class="elementor-widget-theme-post-content"><p>Selezione coristi. '
                + "Documenti necessari per partecipare alla selezione. " * 3
                + '<a href="/domanda.pdf">Domanda</a></p></div>')
        teaser = '<article>Notizie di Natale <a href="/altro.pdf">Altro</a></article>'
        page = m.extract_html_page(head + body + teaser, url)
        self.assertTrue(page["article_scoped"])
        self.assertIn("Selezione coristi", page["text"])
        self.assertNotIn("Natale",page["text"])
        self.assertEqual(page["pdf_links"],["https://www.fondazioneguidodarezzo.com/domanda.pdf"])
        for markup in (head + teaser, head + body + body + teaser):
            missing = m.extract_html_page(markup, url)
            self.assertFalse(missing["article_scoped"])
            self.assertFalse(missing["text"])
            self.assertFalse(m.readable_recovery(dict(url=url), missing, url, "html"))
        self.assertIn("Natale",m.extract_html_page(teaser,url)["text"])

    def test_second_canonical_needs_independent_article_identity(self):
        import extract_official_opportunity_pages as m
        url = "https://www.turchini.it/singing/"
        old = dict(url=url, final_url=url, title="Canto", content_sha256="b"*64)
        raw = (f'<meta property="og:url" content="{url}"><meta property="og:type" content="article">'
               '<title>Canto</title>' + '<link rel="canonical" href="/singing/">'*2
               + '<div class="text-wrapper">' + "Audizioni di canto barocco. "*5 + '</div>')
        page = m.extract_html_page(raw,url)
        self.assertTrue(m.readable_recovery(old,page,url,"html"))
        for change in (dict(title="Other"),dict(content_sha256=""),dict(final_url=url+"next/")):
            self.assertFalse(m.readable_recovery(old|change,page,url,"html"))
        for changed in (raw.replace('og:url','og:foo'), raw.replace('text-wrapper','other'),
                        raw.replace('/singing/"','/other/"',1), raw+'<link rel="canonical" href="/">'):
            self.assertFalse(m.readable_recovery(old,m.extract_html_page(changed,url),url,"html"))

    def test_repeated_excerpt_budget_and_independent_receipt(self):
        from rea_weekly_check import repeated_excerpts, verify_recovery
        from extract_official_opportunity_pages import template_rechecks
        domain = "fondazioneguidodarezzo.com"
        urls = [f"https://www.{domain}/coro-{i}/" for i in range(12)]
        pages = {u:dict(url=u, final_url=u, title=f"Coro {i}", content_excerpt="Altre notizie "*10,
                        source_domain=domain, extraction_status="html", fetch_status="ok",
                        content_sha256="b"*64, last_seen_at=self.old["last_seen_at"],
                        publication_status="not_publishable", review_status="pending_source_verification")
                 for i,u in enumerate(urls)}
        def picks(budget, reserved=()):
            return template_rechecks(pages,pages,{domain:{}},self.now,reserved,budget)
        self.assertFalse(repeated_excerpts(list(pages.values())[:2]))
        self.assertEqual(repeated_excerpts(pages.values()),set(urls))
        self.assertEqual(len(picks(24)),8)
        self.assertEqual(len(picks(24,[{"source_domain":domain}]*7)),1)
        self.assertFalse(picks(1,[{"source_domain":domain}]))
        u=urls[0]
        for change in (dict(review_status="verified"),dict(monitor_only=True),dict(final_url=u+"another"),
                       dict(last_seen_at=self.now.isoformat()),dict(robots_status="http_403")):
            old=pages[u]
            pages[u]=old|change
            self.assertNotIn(u,{r["url"] for r in picks(24)})
            pages[u]=old
        result=pages[u]|dict(content_excerpt="Voci richieste "*10,article_scoped=True,content_sha256="c"*64,
                             last_seen_at=self.now.isoformat(),extracted_at=self.now.isoformat())
        def check(value, confirmed):
            return verify_recovery(pages,[value],[value],{u},{u:(u,"c"*64)},confirmed)
        self.assertEqual(check(result,{u})["restored"][0]["before"],"repeated_excerpt")
        for change in (dict(title="Another"),dict(article_scoped=False),
                       dict(content_excerpt=pages[u]["content_excerpt"])):
            with self.assertRaises(ValueError):
                check(result|change,{u})
        with self.assertRaises(ValueError):
            check(result,set())

    def test_poster_and_navigation_are_not_application_text(self):
        from extract_official_opportunity_pages import has_article_text
        other = "DOMANDA DI AMMISSIONE DAL 3/12/2026 AL 4/01/2027 " * 4
        self.assertFalse(has_article_text("Ammissioni", "Didattica Conservatorio Articolo precedente " + other))
        self.assertFalse(has_article_text("Virilvocale", "Virilvocale Link Utili Calendario " + other))
        self.assertFalse(has_article_text("X"*90,"X"*90 + " Next post " + other))
        self.assertTrue(has_article_text("Canto", "Canto " + other + " Articolo successivo"))

    def test_wait_screen_is_never_an_official_read(self):
        import extract_official_opportunity_pages as m
        from rea_weekly_check import fetch_summary
        title = "One moment, please... Loader"
        body = "One moment, please... Please wait while your request is being verified..."
        row = dict(self.old,fetch_status="ok",title=title,content_excerpt=body,extraction_status="html")
        row.pop("fetch_error")
        real = dict(row,url=self.url+"next",title="Bando",content_excerpt="The opera One Moment opens in June.")
        self.assertEqual(m.quarantine_challenges([row,real]),1)
        self.assertEqual(m.quarantine_challenges([row,real]),0)
        self.assertEqual(row["fetch_status"],"access_challenge")
        self.assertTrue(cooling(row,self.now))
        self.assertEqual(real["fetch_status"],"ok")
        self.assertEqual(fetch_summary({"pages":[row,real]})["pending_challenges"],1)
        mixed = dict(row,fetch_error="HTTP 202")
        self.assertEqual(fetch_summary({"pages":[mixed]})["unresolved_including_challenges"],1)
        html = ("<title>"+title+"</title><main>"+body+"</main>").encode()
        response = (True,"loaded",(html,200,"text/html",self.url,""))
        self.assertIn("error",watch.inspect_response(self.url,response,{},self.now))

    def test_login_form_is_held_without_blocking_public_instructions(self):
        import extract_official_opportunity_pages as m
        title, body = "Login - Teatro", "AREA RISERVATA Effettua il login o richiedi gli accessi"
        self.assertTrue(m.login_form(title,body,self.url+"login/?redirect_to=foo"))
        self.assertTrue(m.login_form("Accedi - Istituto","Nome utente Password",self.url+"accedi/"))
        self.assertFalse(m.login_form("Accedi per iscriversi","Nessuna password richiesta",self.url))
        self.assertFalse(m.login_form("Come iscriversi",body,self.url+"login/"))
        row = dict(self.old,title=title,content_excerpt=body,fetch_status="ok",extraction_status="html",
                   final_url=self.url+"login/")
        verified = dict(row,review_status="verified")
        self.assertEqual(m.quarantine_challenges([row,verified]),1)
        self.assertEqual(verified["fetch_status"],"ok")
        row["last_seen_at"] = self.now.isoformat()
        self.assertTrue(m.cooling(row,self.now+timedelta(days=30)))
        self.assertFalse(m.cooling(row,self.now+timedelta(days=61)))
        fresh = dict(row,title="",content_excerpt="",challenge_kind="login")
        self.assertTrue(m.cooling(fresh,self.now+timedelta(days=30)))
        self.assertNotIn("challenge_kind",m.merge_page_reviews([fresh],[dict(self.old,fetch_status="ok",extracted_at=self.now.isoformat())])[0])

    def test_neighboring_deadline_cannot_resurrect_a_missing_notice(self):
        import extract_official_opportunity_pages as m
        raw = "Avvisi Articolo precedente Altro bando. Termine iscrizioni: 22 marzo 2027."
        row = dict(self.old,title="Bando",content_excerpt=raw,fetch_status="ok",extraction_status="html")
        self.assertEqual(m.quarantine_challenges([row]),1)
        self.assertEqual((row["fetch_error"],row["classification"]),("missing_article","not_reviewed"))
        self.assertTrue(m.adjacent_posts_only("Notice","EE Related Posts"))
        self.assertFalse(m.adjacent_posts_only("Notice","Short factual page"))
        self.assertFalse(m.adjacent_posts_only("Notice","Useful text. "*10 + raw))
        self.assertIn("error",watch.inspect_response(self.url,(True,"ok",
                      (("<main>"+raw+"</main>").encode(),200,"text/html",self.url,"")),{},self.now))

    def test_title_and_image_only_or_scanned_response_cannot_close_a_failure(self):
        import extract_official_opportunity_pages as m
        from rea_weekly_check import verify_readable_batch, reconcile_failures, fetch_summary
        page = m.extract_html_page('<title>Master Class</title><div class="entry-content">  </div>'
                                   '<footer><img src="logo.png">Previous course</footer>',self.url)
        self.assertEqual(page["text"],"")
        row = dict(self.old,title=page["title"],fetch_status="ok",content_excerpt=page["text"],
                   extraction_status="html",content_sha256="b"*64,last_seen_at=self.now.isoformat())
        row.pop("fetch_error")
        with self.assertRaises(ValueError):
            reconcile_failures([self.old],[row])
        scan = dict(row,url=self.url+"scan.pdf",extraction_status="pdf_no_text_requires_ocr")
        reviewed = dict(row,review_status="verified")
        m.hold_empty_text([row,scan,reviewed])
        self.assertEqual(reviewed["fetch_status"],"ok")
        verify_readable_batch([row,scan])
        self.assertEqual(fetch_summary({"pages":[row,scan]})["text_pending"],2)
        self.assertTrue(m.cooling(scan,self.now+timedelta(hours=47)))
        self.assertFalse(m.cooling(scan,self.now+timedelta(hours=49)))
        with self.assertRaises(ValueError):
            verify_readable_batch([dict(row,classification="potential_vocal_opportunity")])

    def test_empty_directory_keeps_links_but_does_not_count_as_read(self):
        import extract_official_opportunity_pages as m
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog,ledger = root/"sources",root/"pages"
            urls = [self.url+"masterclass",self.url+"bando"]
            catalog.write_text(json.dumps({"items":[dict(url=u,source_domain="school.example") for u in urls]}))
            def observe(group):
                return {u:(True,"loaded",(body,200,"text/html",u,"")) for u,body in zip(urls,[
                    b'<main><a href="/news.pdf"><img src="banner.png"></a></main>',
                    b'<main>Public application details for the music course.</main>'])}
            with patch.multiple(m,ROOT=root,ENDPOINTS=catalog,OUTPUT=ledger,fetch_domain=observe,
                                now_iso=lambda:self.now.isoformat(),OPPORTUNITY_SEED_FILE=root/"absent"):
                run = m.run_extraction(14)
            self.assertEqual((run["pages_read"],run["text_pending"],run["pdf_links_discovered"]),(1,1,1))
            records = {r["url"]:r for r in json.loads(ledger.read_text())["pages"]}
            self.assertEqual(records[urls[0]]["fetch_status"],"text_pending")

    def test_policy_retries_use_spare_slots_and_never_relax_denials(self):
        from unittest.mock import Mock
        import extract_official_opportunity_pages as m
        from rea_weekly_check import fetch_summary, verify_recovery
        old = dict(self.old,fetch_status="robots_unavailable",robots_status="html_instead_of_robots",
                   final_url=self.url,content_sha256="a"*64,content_excerpt="Opera auditions. "*8,
                   title="Audizioni canto",extraction_status="html")
        old.pop("fetch_error")
        domains = ["school.example"]*4 + ["second.example"]*5
        rows = [dict(old,url=f"https://{host}/audizioni-{i}/",source_domain=host,
                     final_url=f"https://{host}/audizioni-{i}/") for i,host in enumerate(domains)]
        candidates = {r["url"]:r for r in rows}
        self.assertEqual(len(m.policy_rechecks(candidates,rows,self.now,[],24)),4)
        taken = [dict(source_domain="school.example")]*8
        self.assertEqual(len(m.policy_rechecks(candidates,rows,self.now,taken,9)),1)
        self.assertFalse(m.policy_rechecks(candidates,rows,self.now,taken,8))
        for change in (dict(robots_status="http_403"),dict(fetch_status="blocked_by_robots"),
                       dict(fetch_error="HTTP 404"),dict(challenge_pending=True),dict(content_excerpt=""),
                       dict(last_seen_at=self.now.isoformat()),dict(review_status="verified"),
                       dict(final_url="https://other.example/"),dict(consecutive_failures=4)):
            with self.subTest(change=change):
                self.assertFalse(m.policy_rechecks({self.url:old|change},[old],self.now,[],6))
        stats = fetch_summary({"pages":[old]})
        self.assertEqual((stats["unresolved_reads"],stats["unresolved_including_policy_outages"]),(0,1))
        new = dict(old,fetch_status="ok",last_seen_at=self.now.isoformat(),extracted_at=self.now.isoformat())
        new.pop("robots_status")
        args = ({self.url:old},[new],[new],{self.url},{self.url:(self.url,"a"*64)})
        with self.assertRaises(ValueError):
            verify_recovery(*args)
        self.assertEqual(verify_recovery(*args,{self.url})["restored"][0]["before"],"robots_unavailable")
        with patch.object(m,"get_robots",return_value=(Mock(),"missing_assume_allowed")), \
                patch.object(m,"fetch_page") as fetch:
            self.assertIsNone(m.fetch_domain([dict(old,_policy_retry=True)])[self.url][2])
            fetch.assert_not_called()

    def test_return_paths_require_an_exact_unique_recent_directory(self):
        from rea_weekly_check import repair_candidates
        url = "https://school.example/it/123/it/ammissioni-2027"
        good = "https://school.example/it/ammissioni-2027"
        bad = dict(self.old,url=url,fetch_error="HTTP 404")
        target = dict(url=good,source_domain="school.example",final_url=good,fetch_status="ok",
                      extraction_status="html",content_sha256="b"*64,content_excerpt="Ammissioni. "*10,
                      last_seen_at=self.now.isoformat(),monitor_only=True,classification="directory_only")
        self.assertEqual(repair_candidates([bad,target],self.now)[url]["directory"],good)
        parent = dict(target,related_announcement_links=[dict(url=url)],monitor_only=False)
        self.assertEqual(repair_candidates([bad,parent],self.now)[url],dict(referrers=[good],directory=None))
        self.assertEqual(bad["fetch_status"],"fetch_error")
        for change in (dict(challenge_pending=True),dict(content_excerpt=""),
                       dict(last_seen_at=(self.now-timedelta(days=8)).isoformat()),
                       dict(classification="potential_vocal_opportunity"),
                       dict(final_url="https://elsewhere.example/it/ammissioni-2027")):
            self.assertFalse(repair_candidates([bad,target|change],self.now))
        for path in (url.replace("2027","2026"),url.replace("123","lettere"),
                     url+"?section=1",url.replace("school.example","other.example")):
            self.assertFalse(repair_candidates([dict(bad,url=path),target],self.now))

    def test_dated_article_suggestions_never_close_or_redirect_failures(self):
        from rea_weekly_check import repair_candidates, open_failures
        url = "https://school.example/2025/02/17/80-concorso-di-canto/"
        current = "https://school.example/80-concorso-di-canto/"
        failed = dict(self.old, url=url, fetch_error="HTTP 404")
        article = dict(url=current, source_domain="school.example", final_url=current, title="Concorso",
                       fetch_status="ok", extraction_status="html", content_excerpt="Concorso di canto. "*7,
                       content_sha256="b"*64, last_seen_at=self.now.isoformat())
        result = repair_candidates([failed, article], self.now)[url]
        self.assertEqual(result["dated_article_candidate"], current)
        self.assertEqual(result["expected_publication_day"], "2025-02-17")
        self.assertIsNone(result["directory"])
        self.assertEqual(open_failures([failed, article]), {url})
        for path in (url.replace("2025", "2030"), url.replace("17/", "30/"), url+"?page=2",
                     url.replace("80-", "81-"), url.replace("school.", "other."), url.rstrip("/")+".pdf"):
            self.assertFalse(repair_candidates([dict(failed,url=path),article], self.now))
        for change in (dict(stale=True),dict(title=""),dict(monitor_only=True),dict(review_status="rejected"),
                       dict(last_seen_at=(self.now-timedelta(days=8)).isoformat()),dict(final_url=url)):
            self.assertFalse(repair_candidates([failed, article|change], self.now))

    def test_featured_poster_is_only_a_same_article_hint(self):
        from extract_official_opportunity_pages import poster_preview
        site = "https://conservatorio.net"
        page = site + "/masterclass-2027/"
        stem = site + "/wp-content/uploads/2027/01/Locandina"
        raw = (f'<link rel="canonical" href="{page}"><main><article><div class="post-formats-wrapper">'
               f'<img class="wp-post-image" width="1600" height="2400" src="{stem}.jpg" '
               f'srcset="{stem}-400x600.jpg 400w, {stem}-800x1200.jpg 800w, {stem}-1200x1800.jpg 1200w">'
               '</div><img class="avatar" src="avatar.jpg"></article></main>')
        found = poster_preview(raw.encode(),page)
        self.assertEqual((found["url"],found["width"],found["height"]),(stem+"-800x1200.jpg",800,1200))
        for bad in (raw.replace('canonical','alternate'),raw.replace('wp-post-image','avatar'),
                    raw.replace('article','aside'),raw+raw,raw.replace('srcset','data-unused'),
                    raw.replace('srcset="https://','srcset="https://elsewhere.example/').replace('800w','810w'),
                    raw.replace('width="1600"','width="16000"'),raw.replace('/uploads/','/../'),
                    raw.replace('Locandina','another?key=Locandina')):
            self.assertIsNone(poster_preview(bad.encode(),page))
        self.assertIsNone(poster_preview(raw.encode(),page+'other/'))
        self.assertIsNone(poster_preview(raw.encode(),page.replace('conservatorio.net','elsewhere.example')))

    def test_concert_report_is_distinct_from_open_competition(self):
        from extract_official_opportunity_pages import classify_page
        report = "La rassegna si conclude con il Concerto finale del Concorso di canto barocco."
        self.assertEqual(classify_page("Canto", "", report, self.url)["classification"],"vocal_reference")
        call = report + " Bando e regolamento. Possono iscriversi i cantanti."
        self.assertEqual(classify_page("Canto", "", call, self.url)["classification"],"potential_vocal_opportunity")

    def document_case(self):
        url = self.url + "Bando-selezione-canto.pdf"
        parent = dict(self.old, fetch_status="ok", final_url=self.url, extraction_status="html",
                      content_sha256="b"*64, content_excerpt="Official Conservatory department. "*4, pdf_links=[url])
        parent.pop("fetch_error")
        return url, parent, dict(self.old, url=url, fetch_error="HTTP 200")

    @patch("shutil.which", return_value="/usr/bin/pdftotext")
    @patch("importlib.util.find_spec", return_value=True)
    def test_document_recovery_only_uses_spare_slots_and_explicit_links(self, parser, poppler):
        from extract_official_opportunity_pages import document_rechecks
        url, parent, old = self.document_case()
        def select(link=parent, failure=old, reserved=(), budget=2, sources=("school.example",)):
            return document_rechecks({link["url"]:link, failure["url"]:failure}, sources, self.now, reserved, budget)
        self.assertEqual([x["url"] for x in select()], [url])
        self.assertTrue(select(failure=dict(old,fetch_error="unconfirmed_document"))[0]["_document_retry"])
        self.assertFalse(select(budget=0))
        self.assertFalse(select(reserved=[old]))
        self.assertFalse(select(sources=()))
        for change in (dict(fetch_error="HTTP 403"), dict(fetch_error="HTTP 404"), dict(fetch_error="too_large"),
                       dict(consecutive_failures=4), dict(last_seen_at=self.now.isoformat()), dict(monitor_only=True),
                       dict(review_status="rejected"), dict(challenge_pending=True), dict(robots_status="http_202"),
                       dict(stale=True), dict(cached=True)):
            self.assertFalse(select(failure=dict(old, **change)), change)
        for change in (dict(pdf_links=[]), dict(content_sha256=""), dict(stale=True), dict(fetch_status="fetch_error"),
                       dict(final_url=self.url+"next/"), dict(extraction_status="pdf_text")):
            self.assertFalse(select(link=dict(parent, **change)), change)
        for other in (url+"?id=1", url.replace("school.", "other."), url.replace("admission", "%2e%2e"),
                      url.replace("Bando-selezione-canto", "list"), url.replace("https:", "http:")):
            self.assertFalse(select(dict(parent, pdf_links=[other]), dict(old, url=other)), other)
        parser.return_value = None
        self.assertFalse(select())
        parser.return_value, poppler.return_value = True, None
        self.assertFalse(select())

    @patch("subprocess.run")
    def test_document_needs_independent_first_page_and_filename(self, process):
        import subprocess
        from rea_weekly_check import confirm_document
        url, _, _ = self.document_case()
        body = b"%PDF-1.6\nnotice\n%%EOF\n"
        excerpt = "Bando selezione canto " + " ".join("term%d" % i for i in range(23))
        process.return_value.stdout = excerpt.encode() + b"\f"
        self.assertTrue(confirm_document(body, url, excerpt))
        self.assertEqual(process.call_args.kwargs["input"], body)
        self.assertFalse(confirm_document(body, url.replace("canto", "flauto"), excerpt))
        self.assertFalse(confirm_document(body, url, "Bando selezione canto"))
        self.assertFalse(confirm_document(body, url, excerpt.replace("term", "different")))
        self.assertFalse(confirm_document(body[:-7], url, excerpt))
        self.assertFalse(confirm_document(b"<html>%%EOF", url, excerpt))
        process.return_value.stdout = excerpt.encode() + b"\fSecond\f\f"
        self.assertEqual(confirm_document(body, url, excerpt), dict(checked=3, more=False, without_text=[3]))
        self.assertEqual(confirm_document(body, url, excerpt, 2), dict(checked=2, more=True, without_text=[]))
        process.return_value.stdout = excerpt.encode()
        self.assertFalse(confirm_document(body, url, excerpt))
        process.side_effect = subprocess.TimeoutExpired("pdftotext", 12)
        self.assertFalse(confirm_document(body, url, excerpt))

    def test_document_receipt_cannot_be_substituted_or_publish_a_candidate(self):
        from rea_weekly_check import verify_recovery
        url, parent, old = self.document_case()
        new = dict(old, extraction_status="pdf_text", fetch_status="ok", content_sha256="a"*64, final_url=url,
                   content_excerpt="An official competition announcement. "*4, content_type="application/pdf",
                   extracted_at=self.now.isoformat(), last_seen_at=self.now.isoformat())
        new.pop("fetch_error")
        prior = {url:old, self.url:parent}
        new["pdf_text_check"] = dict(checked=2, more=False, without_text=[2])
        evidence = {url:(new["content_sha256"], new["content_excerpt"], new["pdf_text_check"])}
        def verify(row=new, observed=new, documents=evidence, policy=(url,), before=prior):
            return verify_recovery(before, [row,parent], [observed], {url},
                                   {url:(url,new["content_sha256"])}, policy, documents)
        self.assertEqual(len(verify()["restored"]), 1)
        for case in (dict(documents={}), dict(documents={url:("c"*64,new["content_excerpt"])}),
                     dict(policy=()), dict(row=dict(new,pdf_text_check={})), dict(before={url:old}), dict(row=dict(new,content_type="text/html")),
                     dict(observed=dict(new,title="Notice",extraction_status="html")),
                     dict(row=dict(new,review_status="approved")), dict(row=dict(new,publication_status="published"))):
            with self.assertRaises(ValueError):
                verify(**case)

    def test_document_recovery_keeps_failed_checks_out_of_the_ledger(self):
        import extract_official_opportunity_pages as m
        import urllib.robotparser
        url, parent, old = self.document_case()
        robot = urllib.robotparser.RobotFileParser()
        robot.parse(["User-agent: *","Allow: /"])
        body = b"%PDF-1.6\nnotice\n%%EOF"
        text = "Bando per reclutamento docenti, verbale del 15/09/2026. " + "Administrative record. "*20
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog, ledger = root/"links", root/"pages"
            snapshot = {"pages":[parent,old], "next_page_index":7, "runs":[]}
            ledger.write_text(json.dumps(snapshot))
            catalog.write_text(json.dumps({"sources":[{"domain":"school.example"}],"items":[]}))
            with patch.multiple(m, ROOT=root, ENDPOINTS=catalog, OUTPUT=ledger, OPPORTUNITY_SEED_FILE=root/"absent",
                                now_iso=lambda:self.now.isoformat()), patch.object(m,"get_robots") as policy, \
                    patch.object(m,"fetch_page") as fetch, patch.object(m,"extract_pdf") as parse, \
                    patch.object(m,"confirm_document") as agree, patch("time.sleep"), \
                    patch("shutil.which",return_value="pdftotext"), patch("importlib.util.find_spec",return_value=True):
                policy.return_value = (robot,"fallback")
                with self.assertRaises(RuntimeError):
                    m.run_extraction(recovery_only=True)
                fetch.assert_not_called()
                policy.return_value = (robot,"loaded")
                parse.return_value = (text, "pdf_text")
                for mime, data, final, match in (("text/html",body,url,True), ("application/pdf",body[:-6],url,True),
                        ("application/pdf",body,url+"-other",True), ("application/pdf",body,url,False)):
                    fetch.return_value = (data,200,mime,final,"")
                    agree.return_value = match
                    with self.assertRaises(RuntimeError):
                        m.run_extraction(recovery_only=True)
                    self.assertEqual(json.loads(ledger.read_text()), snapshot)
                agree.return_value = dict(checked=2, more=False, without_text=[2])
                self.assertEqual(m.run_extraction(recovery_only=True)["failure_balance"]["read"], 1)
                parse.assert_called_with(body, allow_ocr=False)
                doc = json.loads(ledger.read_text())
                self.assertEqual(doc["next_page_index"], 7)
                self.assertEqual(doc["pages"][0], parent)
                result = doc["pages"][1]
                self.assertEqual(result["classification"], "excluded_faculty_admin")
                self.assertTrue(result["date_mentions"])
                from rea_weekly_check import fetch_summary
                self.assertEqual(fetch_summary(doc)["document_rechecks_needing_page_review"], 1)
                changed = dict(result, content_sha256="b"*64)
                changed.pop("pdf_text_check")
                self.assertNotIn("pdf_text_check", merge_page_reviews([result], [changed])[0])
                self.assertTrue(all(d["date"] == d["evidence"] for d in result["date_mentions"]))
                self.assertEqual(result["publication_status"], "not_publishable")

    def test_mixed_voice_category_and_closed_competition_notices(self):
        from extract_official_opportunity_pages import classify_page
        def classify(text):
            return classify_page("", "", text, self.url)["classification"]
        self.assertEqual(classify("Premio nazionale GRUPPI, SOLISTI E VOCI BANDO orchestra, pianoforte"),
                         "potential_vocal_opportunity")
        self.assertEqual(classify("Premio nazionale GRUPPI, SOLISTI E ORCHESTRA BANDO pianoforte"),
                         "excluded_instrumental_only")
        self.assertEqual(classify("Canto. Premio. Candidati ammessi alla seconda prova in presenza"), "vocal_reference")
        press = "Concorso cantanti COMUNICATO STAMPA Con la scadenza del termine per le iscrizioni, si è conclusa la fase."
        self.assertEqual(classify(press), "vocal_reference")
        self.assertEqual(classify(press+" Riapertura delle iscrizioni."), "potential_vocal_opportunity")
        self.assertEqual(classify("Bando docenti GRUPPI, SOLISTI E VOCI BANDO"), "excluded_faculty_admin")


class FixedReferenceTests(unittest.TestCase):
    def setUp(self):
        from hashlib import sha256
        self.since = datetime.fromisoformat("2026-12-29T04:43:22+01:00")
        self.now = self.since + timedelta(days=2)
        url = "https://www.example.org/notice/"
        self.keys = {sha256(url.encode()).hexdigest()}
        self.ok = dict(url=url, final_url=url, fetch_status="ok", content_sha256="a"*64,
                       content_excerpt="Bando di audizione", last_seen_at=self.now.isoformat())

    def check(self, rows):
        from rea_weekly_check import follow_failures
        return follow_failures(rows, self.keys, self.since, self.now)

    def test_reference_is_frozen_and_new_urls_do_not_close_old_incidents(self):
        from rea_weekly_check import fixed_reference
        self.assertEqual(len(fixed_reference()), 125)
        result = self.check([dict(self.ok, url="https://www.example.org/new/")])
        self.assertEqual((result["remaining"], result["outcomes"]["missing"]), (1, 1))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check([self.ok, self.ok])

    def test_milan_style_redirect_is_not_recovery_of_original_announcement(self):
        for target in ("https://www.example.org/other/", "https://www.example.org/notice/?id=4",
                       "https://www.example.org.evil/notice/", "http://www.example.org/notice/",
                       "https://www.example.org@elsewhere.org/notice/", None):
            with self.subTest(target=target):
                result = self.check([dict(self.ok, final_url=target)])
                self.assertEqual(result["outcomes"]["destination_review"], 1)
                self.assertEqual(result["remaining"], 1)
        for target in (self.ok["url"], "https://example.org/notice/"):
            self.assertEqual(self.check([dict(self.ok, final_url=target)])["remaining"], 0)

    def test_stale_future_empty_blocked_and_cached_evidence_does_not_count(self):
        for change in (dict(last_seen_at=self.since.isoformat()), dict(last_seen_at=None),
                       dict(last_seen_at=(self.now+timedelta(days=1)).isoformat()),
                       dict(title="One moment, please..."), dict(challenge_pending=True),
                       dict(fetch_error="HTTP 404"), dict(content_excerpt=" "),
                       dict(content_sha256="wrong"), dict(fetch_status="robots_unavailable"),
                       dict(fetch_status="blocked_by_robots"), dict(fetch_status="text_pending"),
                       dict(fetch_status="access_challenge"), dict(fetch_status="fetch_error"),
                       dict(stale=True), dict(cached=True)):
            with self.subTest(change=change):
                self.assertEqual(self.check([self.ok | change])["remaining"], 1)


class AutonomousRepairTests(unittest.TestCase):
    def setUp(self):
        from hashlib import sha256
        self.now = datetime(2027,1,2,12,tzinfo=watch.ROME)
        self.stamp = self.now.isoformat()
        self.site = "https://school.example"
        self.bad = self.site+"/2026/08/02/vocal-workshop/"
        self.target = self.site+"/vocal-workshop/"
        self.earlier = (self.now-timedelta(days=2)).isoformat()
        self.previous = {}
        self.body = (f'<link rel="canonical" href="{self.target}"><title>Singing</title>'
                     '<meta property="article:published_time" content="2026-08-02T18:43:01+02:00">'
                     '<main>' + "Singing workshop at the music school for festival participants. "*3 + '</main>')
        self.sha = lambda b: sha256(b).hexdigest()
        self.previous[self.bad] = self.row(self.bad, fetch_status="fetch_error", fetch_error="HTTP 404")
        self.previous[self.target] = self.row(self.target)

    def row(self, url, **changes):
        return dict(url=url, final_url=url, title="Singing", extraction_status="html",
                    content_excerpt="Previously recorded official text. "*5, fetch_status="ok",
                    last_seen_at=self.earlier, extracted_at=self.earlier,
                    source_domain="school.example", review_status="pending_source_verification",
                    publication_status="not_publishable", content_sha256="b"*64) | changes

    def confirm(self, body, **change):
        from rea_weekly_check import verify_routes
        raw=body.encode()
        fresh=dict(self.previous[self.target], content_sha256=self.sha(raw),
                   extracted_at=self.stamp, last_seen_at=self.stamp) | change
        return verify_routes(self.previous, [fresh,self.previous[self.bad]],
                             {self.bad:(self.target,None)}, {self.target:raw}, self.now, {})

    def test_article_route_rejects_mismatched_metadata_or_evidence(self):
        live, log = self.confirm(self.body)
        self.assertEqual((log["active"], log["confirmed"]), (1,1))
        self.assertEqual(live[self.bad]["publication_day"], "2026-08-02")
        for bad in (self.body.replace("08-02","08-03"), self.body.replace("published_time","modified_time"),
                    self.body.replace("canonical","alternate"),self.body+self.body,
                    self.body.replace("school.example","other.example"),
                    self.body+'<meta property="og:url" content="https://elsewhere.example/">',
                    self.body+'<time class="published" datetime="2026-08-03">'):
            self.assertFalse(self.confirm(bad)[0])
        for bad in (dict(title="Other"),dict(fetch_status="access_challenge"),dict(stale=True),
                    dict(content_sha256="c"*64),dict(robots_status="http_403"),dict(extracted_at=self.earlier),
                    dict(publication_status="published"), dict(final_url=self.site+"/other/")):
            self.assertFalse(self.confirm(self.body, **bad)[0])

    def test_route_withdrawal_and_read_budget(self):
        from rea_weekly_check import active_routes, repair_candidates, verify_routes
        live, _ = self.confirm(self.body)
        fresh=dict(self.previous[self.target],content_sha256=self.sha(self.body.encode()),
                   last_seen_at=self.stamp,extracted_at=self.stamp)
        rows=self.previous|{self.target:fresh}
        hints=repair_candidates(rows.values(),self.now)
        source={"school.example":{}}
        def picks(budget, attempts, reserved=()):
            return queue.plan_route_checks(rows,hints,source,self.now,reserved,budget,live,attempts)[0]
        self.assertEqual(len(picks(1, {})),1)
        self.assertFalse(picks(1,{self.bad:self.stamp}))
        self.assertFalse(picks(1,{},[fresh]))
        self.assertEqual(active_routes(rows,hints,live,self.now),live)
        self.assertFalse(active_routes(rows,hints,live,self.now+timedelta(days=7)))
        for url,change in ((self.target,dict(content_sha256="9"*64)),(self.target,dict(fetch_status="robots_unavailable")),
                           (self.bad,dict(fetch_status="ok")),(self.target,dict(cached=True))):
            current=rows|{url:rows[url]|change}
            valid,log=verify_routes(rows,list(current.values()),{},{},self.now,live)
            self.assertFalse(valid)
            self.assertEqual(log["withdrawn"],[self.bad])

    def test_directory_requires_publisher_base_parent_and_readable_destination(self):
        from rea_weekly_check import repair_candidates, verify_routes
        old=self.site+"/it/5/it/20/bandi-di-concorso"
        new=self.site+"/it/20/bandi-di-concorso"
        ref=self.site+"/it/5/admissions"
        broken=self.row(old,fetch_status="fetch_error",fetch_error="HTTP 404")
        parent=self.row(ref, monitor_only=True, classification="directory_only",
                        related_announcement_links=[dict(url=old)])
        directory=self.row(new,monitor_only=True, classification="directory_only")
        prior={p["url"]:p for p in (broken,parent,directory)}
        hints=repair_candidates(prior.values(),self.now)
        sources={"school.example":{}}
        def plan(budget):
            return queue.plan_route_checks(prior,hints,sources,self.now,[],budget,{}, {})
        self.assertFalse(plan(1)[0])
        selected,checks=plan(2)
        self.assertEqual({p['url']for p in selected},{new,ref})
        self.assertNotIn(old,[p['url'] for p in selected])
        base='<base href="https://school.example/"><a href="it/20/bandi-di-concorso">Open</a>'
        def try_route(raw):
            responses={ref:raw.encode(),new:b"<title>Singing</title>"}
            current=[broken]+[dict(prior[u],content_sha256=self.sha(b),last_seen_at=self.stamp,
                                   extracted_at=self.stamp)for u,b in responses.items()]
            return verify_routes(prior,current,checks,responses,self.now,{})[0]
        self.assertEqual(try_route(base)[old]['target'],new)
        for raw in (base+base,base.replace("example","example.org"),base.replace("20","21"),
                    base.replace("<base","<span"),base.replace('href="it','href="/it')):
            self.assertFalse(try_route(raw))

    def test_real_extractor_keeps_404_and_reverts_after_a_failed_policy(self):
        import extract_official_opportunity_pages as m
        class Allow:
            def can_fetch(self,agent,url): return True
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            catalog,ledger=root/"endpoints",root/"reviews"
            pages=list(self.previous.values())
            catalog.write_text(json.dumps(dict(sources=[dict(domain="school.example")],items=pages)))
            ledger.write_text(json.dumps(dict(pages=pages)))
            def observe(group):
                self.assertEqual([x["url"]for x in group],[self.target])
                return {self.target:(Allow(),"loaded",(self.body.encode(),200,"text/html",self.target,""))}
            with patch.multiple(m,ROOT=root,ENDPOINTS=catalog,OUTPUT=ledger,fetch_domain=observe,
                                now_iso=lambda:self.stamp,OPPORTUNITY_SEED_FILE=root/"absent"):
                run=m.run_extraction(14,recovery_only=True)
                self.assertEqual(run['route_repair']['confirmed'],1)
                self.assertEqual(run['failure_balance']['after'],1)
                self.assertFalse(run['recovery']['restored'])
                result=json.loads(ledger.read_text())
                self.assertEqual(result["pages"][0],self.previous[self.bad])
                self.assertEqual(result['verified_routes'][self.bad]['target'],self.target)
                self.assertEqual(m.run_extraction(14,recovery_only=True)["skipped_reason"],"no_due_rechecks")
                self.stamp=(self.now+timedelta(days=5)).isoformat()
                def failed(group):return {self.target:(None,"http_403",None)}
                saved=ledger.read_bytes()
                with patch.object(m,"fetch_domain",side_effect=failed), self.assertRaises(RuntimeError):
                    m.run_extraction(14,recovery_only=True)
                self.assertEqual(ledger.read_bytes(),saved)

    def test_home_timeout_requires_previous_identity_and_current_permission(self):
        import extract_official_opportunity_pages as m
        from rea_weekly_check import verify_recovery
        url=self.site+"/"
        old=self.row(url,monitor_only=True,fetch_status="fetch_error",fetch_error="TimeoutError: read")
        sources={"school.example":dict(official_website=url)}
        def picks(row):return m.recovery_batch({url:row},{},sources,self.now,2)
        self.assertTrue(picks(old)[0]['_home_retry'])
        for bad in (dict(fetch_error="HTTP 404"),dict(monitor_only=False),dict(final_url=url+"new"),
                    dict(last_seen_at=self.stamp),dict(content_sha256="")):
            self.assertFalse(picks(old|bad))
        fresh=self.row(url,monitor_only=True,classification="directory_only",
                       last_seen_at=self.stamp,extracted_at=self.stamp)
        def confirm(page,allowed):
            return verify_recovery({url:old},[page],[page],{url},{url:(url,"b"*64)},allowed)
        self.assertEqual(len(confirm(fresh,{url})["restored"]),1)
        for bad,allowed in (({},set()),(dict(title="Other"),{url}),(dict(monitor_only=False),{url})):
            with self.assertRaises(ValueError):
                confirm(fresh|bad,allowed)

    def test_scoped_recovery_excludes_shared_sidebar_and_sibling_links(self):
        import extract_official_opportunity_pages as m
        for domain in ("agisweb.it", "accademiabizantina.it"):
            url=f"https://www.{domain}/announcement/"
            unit='<div class="elementor-widget-theme-post-content"><p>Open call for a choir and a conductor.</p></div>'
            head=(f'<title>Open call</title><link rel="canonical" href="{url}">'
                  f'<meta property="og:url" content="{url}"><meta property="og:type" content="article">')
            sidebar='<article>Other competition. Registration closes in 2027. <a href="/rules.pdf">PDF</a></article>'
            def read(text):return m.extract_html_page(head+sidebar+text,url)
            self.assertEqual(read(unit)["text"],"Open call for a choir and a conductor.")
            self.assertTrue(read(unit)["article_scoped"])
            self.assertEqual(read(unit)["pdf_links"],[])
            for value in ("", unit+unit):
                self.assertFalse(read(value)["article_scoped"])
                self.assertFalse(read(value)["text"])
