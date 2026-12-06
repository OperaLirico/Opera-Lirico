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
        self.assertEqual(len(notes), 2)
        self.assertTrue(any("最近 7 天仍有 56 次浏览" in item for item in notes))

    def test_stale_data_with_low_traffic_is_warning_not_outage(self):
        problems, notes = assess_traffic_freshness(
            pageviews_7d=8,
            pageviews_last_48h=0,
            latest_date=date(2026, 12, 2),
            today=date(2026, 12, 6),
        )
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 2)

    def test_stale_data_with_moderate_traffic_is_warning_not_outage(self):
        problems, notes = assess_traffic_freshness(
            pageviews_7d=18,
            pageviews_last_48h=0,
            latest_date=date(2026, 11, 25),
            today=date(2026, 11, 29),
        )
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)
        self.assertIn("流量不足以单独证明埋点中断", notes[0])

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
        self.assertEqual(notes, [])


if __name__ == "__main__":
    unittest.main()
