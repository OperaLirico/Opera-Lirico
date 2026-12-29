import unittest
from datetime import date

from analytics_watchdog import assess_traffic_freshness


class AnalyticsWatchdogFreshnessTests(unittest.TestCase):
    def test_zero_last_48h_with_recent_data_is_warning_not_outage(self):
        problems, notes = assess_traffic_freshness(
            pageviews_7d=98,
            pageviews_last_48h=0,
            latest_date=date(2026, 11, 21),
            today=date(2026, 11, 23),
        )
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)
        self.assertIn("72 小时容忍窗口", notes[0])

    def test_stale_data_with_meaningful_weekly_traffic_is_warning_not_outage(self):
        problems, notes = assess_traffic_freshness(
            pageviews_7d=56,
            pageviews_last_48h=0,
            latest_date=date(2026, 12, 3),
            today=date(2026, 12, 6),
        )
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)
        self.assertIn("最近 7 天仍有 56 次浏览", notes[0])

    def test_stale_data_with_low_traffic_is_warning_not_outage(self):
        problems, notes = assess_traffic_freshness(
            pageviews_7d=8,
            pageviews_last_48h=0,
            latest_date=date(2026, 12, 2),
            today=date(2026, 12, 6),
        )
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)

    def test_stale_data_with_moderate_traffic_is_warning_not_outage(self):
        problems, notes = assess_traffic_freshness(
            pageviews_7d=18,
            pageviews_last_48h=0,
            latest_date=date(2026, 11, 25),
            today=date(2026, 11, 29),
        )
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)
        self.assertIn("流量样本不足", notes[0])

    def test_recent_pageviews_do_not_create_a_warning(self):
        problems, notes = assess_traffic_freshness(
            pageviews_7d=98,
            pageviews_last_48h=12,
            latest_date=date(2026, 11, 23),
            today=date(2026, 11, 23),
        )
        self.assertEqual(problems, [])
        self.assertEqual(notes, [])

    def test_small_traffic_does_not_trigger_high_volume_zero_window_rule(self):
        problems, notes = assess_traffic_freshness(
            pageviews_7d=8,
            pageviews_last_48h=0,
            latest_date=date(2026, 11, 20),
            today=date(2026, 11, 23),
        )
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)




class AnalyticsPrecisionTests(unittest.TestCase):
    def test_not_just_yesterday_and_today(self):
        from datetime import datetime
        from analytics_watchdog import analytics_window
        self.assertEqual(analytics_window(datetime.fromisoformat('2026-12-19T01:54:07+01:00')),
                         ('2026-12-17T00:54:07Z','2026-12-19T00:54:07Z'))

    def test_empty_and_unavailable_are_different(self):
        from analytics_watchdog import rolling_pageviews
        self.assertEqual(rolling_pageviews({"rolling":[]}),0)
        self.assertEqual(rolling_pageviews({"rolling":[{"count":21}]}),21)
        for malformed in ({},{"rolling":None},{"rolling":[{}]},{"rolling":[{"count":-1}]}):
            with self.assertRaises(ValueError):
                rolling_pageviews(malformed)

    def test_live_script_is_checked_without_sending_events(self):
        import analytics_watchdog as w
        from unittest.mock import patch, MagicMock
        page = (w.PUBLIC_HOME, w.BEACON)
        accesses = []
        def response(req, timeout):
            self.assertEqual(req.get_method(), "GET")
            accesses.append(req.full_url)
            result = MagicMock()
            result.__enter__.return_value.read.return_value = (open_index if req.full_url == page[0] else b'x'*501)
            return result
        from pathlib import Path
        open_index = (Path(__file__).resolve().parents[1] / "index.html").read_bytes()
        with patch.object(w.urllib.request, 'urlopen', side_effect=response):
            w.check_instrumentation()
            self.assertEqual(tuple(accesses),page)
            open_index = b'<html></html>'
            with self.assertRaises(ValueError):
                w.check_instrumentation()

    def test_watchdog_uses_timestamp_aggregate_and_checks_full_run(self):
        import analytics_watchdog as w
        from contextlib import redirect_stdout
        import io,json
        from unittest.mock import patch
        account = {"rumPageloadEventsAdaptiveGroups":[
            {"dimensions":{"date":"2026-12-17"},"count":20,"sum":{"visits":8}}],
            "rolling":[{"count":12}]}
        buf = io.StringIO()
        with patch.object(w,"TOKEN","fake"), patch.object(w,"ACCOUNT","account"), \
             patch.object(w,"post_json",return_value={"data":{"viewer":{"accounts":[account]}}}) as api, \
             patch.object(w,"get_json",return_value={"ok":True}), patch.object(w,"check_instrumentation"), \
             redirect_stdout(buf), patch.dict(w.os.environ, {"GITHUB_STEP_SUMMARY":""}):
            self.assertEqual(w.main(now=w.datetime(2026,12,17,18,tzinfo=w.timezone.utc)),0)
        query = api.call_args.args[1]["query"]
        self.assertIn("datetime_geq",query)
        self.assertIn("datetime_lt",query)
        output = json.JSONDecoder().raw_decode(buf.getvalue())[0]
        self.assertEqual(output["pageviews_last_48h"],12)
        self.assertEqual(output["state"],"正常")


if __name__ == "__main__":
    unittest.main()


class WindowRecoveryTests(unittest.TestCase):
    """2026-12-29 run 52445378695 returned no daily rows alongside 477 recent loads."""

    @staticmethod
    def reply(rows, recent=477):
        return {"data": {"viewer": {"accounts": [
            {"rolling": [{"count": recent}], "rumPageloadEventsAdaptiveGroups": rows}
        ]}}}

    @staticmethod
    def day(date="2026-12-29", count=502):
        return {"count": count, "sum": {"visits": 18}, "dimensions": {"date": date}}

    def check_run(self, *answers):
        import analytics_watchdog as w
        from contextlib import redirect_stdout
        import io, json
        from unittest.mock import patch
        out = io.StringIO()
        with patch.object(w,"TOKEN","fake"), patch.object(w,"ACCOUNT","account"), \
             patch.object(w,"post_json",side_effect=answers) as api, patch("time.sleep") as pause, \
             patch.object(w,"get_json",return_value={"ok":True}), patch.object(w,"check_instrumentation"), \
             redirect_stdout(out), patch.dict(w.os.environ, {"GITHUB_STEP_SUMMARY":""}):
            code = w.main(now=w.datetime(2026,12,29,4,1,tzinfo=w.timezone.utc))
        report = json.JSONDecoder().raw_decode(out.getvalue())[0]
        self.assertNotIn("PRIVATE", out.getvalue())
        self.assertEqual(api.call_count, len(answers))
        self.assertEqual(pause.call_count, len(answers)-1)
        self.assertEqual(len(report["queries"]), api.call_count)
        return code, report, [call.args[1]["query"] for call in api.call_args_list]

    def test_disagreeing_windows_use_one_independent_utc_filter(self):
        code, result, queries = self.check_run(self.reply([]), self.reply([self.day()]))
        self.assertEqual((code,result["state"],result["read_trace"]), (0,"需观察",["EvidenceGap"]))
        self.assertEqual((result["pageviews_7d"],result["pageviews_last_48h"]), (502,477))
        self.assertIn('date_geq: "2026-12-23"', queries[0])
        self.assertIn('datetime_geq: "2026-12-23T00:00:00Z"', queries[1])
        self.assertIn('datetime_lt: "2026-12-29T04:01:00Z"', queries[1])
        self.assertEqual(queries[0].split('rolling:')[1],queries[1].split('rolling:')[1])

    def test_incomplete_or_incompatible_recheck_does_not_clear_alert(self):
        for other in (self.reply([]), self.reply([self.day()],0),
                      self.reply([self.day(count=1)]), self.reply([self.day("2026-12-23")]),
                      self.reply([self.day("2026-12-22")]), self.reply([self.day(count=True)])):
            code, result, _ = self.check_run(self.reply([]), other)
            self.assertEqual(code,1)
            self.assertIsNone(result["pageviews_7d"])
            self.assertEqual(result["state"],"异常")

    def test_auth_invalid_structure_and_real_empty_are_not_replayed(self):
        from urllib.error import HTTPError
        for item in (self.reply([],0),self.reply([self.day(),self.day()]),
                     {"data":None}, {"errors":["PRIVATE"]}, self.reply([self.day("PRIVATE")]),
                     HTTPError("https://example.org",403,"PRIVATE",{},None),
                     HTTPError("https://example.org",503,"PRIVATE",{"Retry-After":"60"},None)):
            self.assertEqual(self.check_run(item)[0],1)

    def test_transport_failure_replays_same_read_and_budget_cannot_reset(self):
        code, result, queries = self.check_run(TimeoutError(), self.reply([self.day()]))
        self.assertEqual((code,result["queries"]), (0,["date","date"]))
        self.assertEqual(queries[0], queries[1])
        self.assertEqual(self.check_run(TimeoutError(), self.reply([]))[0],1)
