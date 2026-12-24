import datetime as dt
import html
import tempfile
import unittest
from pathlib import Path

from weekly_digest import build_digest, build_personalized_digest, eligible_items, parse_deadline


class WeeklyDigestTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime.fromisoformat("2026-11-10T12:00:00+01:00")

    def item(self, **updates):
        value = {
            "checked_at": "2026-01-01T10:00:00Z",
            "evidence": [{"url": "https://example.org/call", "excerpt": "Official call",
                          "checked_at": "2026-01-01T10:00:00Z"}],
            "id": "sample", "title": "Sample <Call>", "opportunity_type": "vocal_competition",
            "source_name": "Official Org", "source_url": "https://example.org",
            "announcement_url": "https://example.org/call", "publisher_status": "official",
            "review_status": "verified", "publication_status": "published",
            "application_deadline_at": "2026-11-20T18:00:00+01:00",
            "voice_types": ["tenor"], "eligibility_summary": "Age 18+ & eligible."
        }
        value.update(updates)
        return value

    def test_strictly_filters_non_verified_and_expired(self):
        records = [
            self.item(),
            self.item(id="third-party", publisher_status="third_party"),
            self.item(id="pending", review_status="pending_manual_review"),
            self.item(id="draft", publication_status="draft"),
            self.item(id="expired", application_deadline_at="2026-11-01T00:00:00+01:00"),
            self.item(id="bad-date", application_deadline_at="not-a-date"),
        ]
        self.assertEqual([x["id"] for x in eligible_items(records, self.now)], ["sample"])

    def test_date_only_in_both_complete_lists_and_no_synthetic_time(self):
        rows = [self.item(id=str(i), title=f"Notice [{i}]", application_deadline_at=None,
                          application_deadline_date=f"2026-11-{i:02}") for i in range(10, 23)]
        rows.append(self.item(id="exact", application_deadline_at="2026-11-10T14:00:00+01:00"))
        self.assertEqual(eligible_items(rows, self.now)[0]["id"], "exact")
        for build in (build_digest, build_personalized_digest):
            _, body, plain = build(rows, self.now)
            for output in (body, plain):
                self.assertIn("Notice [22]", output)
                self.assertIn("2026年11月22日（具体时间未注明，请核对公告）", output)
                self.assertNotIn("23:59", output)
                self.assertIn("14:00", output)
        self.assertIn("Notice [10]", build_personalized_digest(rows, self.now)[1]
                      .split("一周内截止")[1].split("全部开放机会")[0])

    def test_do_not_promote_ambiguous_dates_or_missing_evidence(self):
        cases = [
            dict(deadline_conflict=True), dict(application_open_at="2026-11-11T00:00:00+01:00"),
            dict(application_open_at="unknown"), dict(application_deadline_date="2026-11-10"),
            dict(application_deadline_at=None, application_deadline_date="2026-11-31"),
            dict(application_deadline_at="invalid", application_deadline_date="2026-11-20"),
            dict(announcement_url="https://example.org:99999/"),
            dict(announcement_url="https://example.org/\nbad"),
            dict(application_deadline_at="2026-11-20T18:00:00+01:88"),
            dict(evidence=[]), dict(evidence=[None]), dict(checked_at="2027-01-01T10:00:00Z"),
            dict(source_url=""), dict(announcement_url="javascript:void(0)"),
            dict(evidence=[dict(url="https://other.example/", checked_at="2026-11-09T12:00:00Z",
                                excerpt="not the organizer")]),
        ] + [dict(registration_status=s) for s in ("closed", "preview", "withdrawn", "cancelled")]
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(eligible_items([self.item(**case)], self.now), [])

    def test_each_local_day_through_dst_and_year_boundaries(self):
        from zoneinfo import ZoneInfo
        rome = ZoneInfo("Europe/Rome")
        for offset in range(370):
            day = dt.date(2026, 1, 1) + dt.timedelta(days=offset)
            end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(), rome)
            end = end.astimezone(dt.timezone.utc)
            record = self.item(application_deadline_at=None, application_deadline_date=str(day),
                               checked_at="2025-12-01T00:00:00Z")
            record["evidence"][0]["checked_at"] = record["checked_at"]
            with self.subTest(day=day):
                self.assertEqual(eligible_items([record], end - dt.timedelta(seconds=1)), [record])
                self.assertEqual(eligible_items([record], end), [])

    def test_sorts_by_deadline(self):
        records = [
            self.item(id="later", application_deadline_at="2026-11-22T00:00:00+01:00"),
            self.item(id="earlier", application_deadline_at="2026-11-12T00:00:00+01:00"),
        ]
        self.assertEqual([x["id"] for x in eligible_items(records, self.now)], ["earlier", "later"])

    def test_html_escapes_untrusted_text(self):
        _, rendered, _ = build_digest([self.item()], self.now)
        self.assertIn("Sample &lt;Call&gt;", rendered)
        self.assertIn("Age 18+ &amp; eligible.", rendered)
        self.assertNotIn("<Call>", rendered)

    def test_empty_digest_is_valid(self):
        _, rendered, plain = build_digest([], self.now)
        self.assertIn("本期暂无符合条件的信息", rendered)
        self.assertIn("本期暂无符合条件的信息", plain)

    def test_naive_deadline_is_rejected(self):
        self.assertIsNone(parse_deadline("2026-11-20T18:00:00"))

    def test_calendar_deadline_rome_midnight_without_invented_clock(self):
        from weekly_digest import build_personalized_digest
        for day, offset in [('2026-03-29', 2), ('2026-10-25', 1), ('2026-12-31', 1)]:
            edge = dt.datetime.fromisoformat(day + 'T00:00:00+00:00') + dt.timedelta(hours=24-offset)
            item = self.item(application_deadline_at=None, application_deadline_date=day,
                             checked_at="2026-01-01T10:00:00Z",
                             evidence=[dict(url='https://example.org/call', excerpt='Deadline '+day,
                                            checked_at='2026-01-01T10:00:00Z')])
            before = edge - dt.timedelta(seconds=1)
            with self.subTest(day=day):
                self.assertEqual(eligible_items([item], before), [item])
                self.assertFalse(eligible_items([item], edge))
                for render in (build_digest, build_personalized_digest):
                    for body in render([item], before)[1:]:
                        self.assertIn(dt.date.fromisoformat(day).strftime('%Y年%m月%d日'), body)
                        self.assertNotIn('23:59', body)
                        self.assertNotIn('00:00', body)

    def test_unsafe_or_unavailable_calls_are_not_open(self):
        from audit_opportunity_quality import is_open_call
        for change in ([dict(registration_status=s) for s in ('closed','preview','cancelled','withdrawn')]
                       + [dict(deadline_conflict=True), dict(application_open_at='2026-11-11T00:00:00Z'),
                          dict(evidence=[]), dict(checked_at=None), dict(hold=True),
                          dict(application_open_at='invalid'), dict(application_deadline_date='2026-11-19'),
                          dict(application_deadline_at=None, application_deadline_date='2026-11-19', evidence=[]),
                          dict(application_deadline_at=None, application_deadline_date='2026-11-31'),
                          dict(announcement_url='javascript:void(0)')]):
            with self.subTest(change=change):
                item = self.item(**change)
                self.assertFalse(eligible_items([item], self.now))
                self.assertFalse(is_open_call(item, self.now))

    def test_watch_hold_blocks_without_changing_original(self):
        from audit_opportunity_quality import apply_catalog_holds
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'italy_catalog_watch.json').write_text(
                '{"records":[{"id":"sample","hold":true}]}')
            original = [self.item(), self.item(id='other')]
            held = apply_catalog_holds(original, Path(tmp))
            self.assertEqual(eligible_items(held, self.now), [original[1]])
            self.assertNotIn('hold', original[0])

    def test_complete_listing_is_not_truncated(self):
        from weekly_digest import build_personalized_digest
        items = [self.item(id=str(i), title=f'Call-{i:02d}!') for i in range(12)]
        for body in build_personalized_digest(items, self.now)[1:]:
            self.assertIn('Call-11!', body.split('全部开放机会')[-1])


if __name__ == "__main__":
    unittest.main()
