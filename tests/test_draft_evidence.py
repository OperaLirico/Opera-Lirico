import unittest
from unittest.mock import patch
from content_engine import auto_review as review
from content_engine import generate


class DraftEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(id='sample', publication_status='published', registration_status='open',
                        publisher_status='official', review_status='verified', source_name='Teatro',
                        source_url='https://teatro.example/2027/call',
                        application_url='https://forms.gle/official-application',
                        application_deadline_date='2099-01-03', title='Bando di canto')
        self.draft = dict(id='sample', source_url=self.row['source_url'], application_url=self.row['application_url'],
                          title='Bando di canto', category='音乐机会',
                          caption='正文'*81+'\n'+self.row['source_url']+'\n'+self.row['application_url'])

    def status(self, held=(), allowed=('teatro.example',)):
        return review.disposition(self.draft, {'sample':('音乐机会', self.row)}, set(held), set(allowed),set())[0]

    def test_external_form_is_not_the_official_evidence(self):
        self.assertEqual(self.status(), 'approved')
        self.assertEqual(self.status(allowed=()),'pending_review')
        self.draft['source_url'] = self.row['application_url']
        self.assertEqual(self.status(allowed=('forms.gle',)),'pending_review')

    def test_opera_hub_can_only_be_used_as_the_registered_application_url(self):
        url = 'https://myoperahub.com/portal?apply=2027'
        self.draft['caption'] = self.draft['caption'].replace(self.draft['application_url'],url)
        self.draft['application_url'] = self.row['application_url'] = url
        self.assertEqual(self.status(), 'approved')
        self.draft['application_url'] = url+'-unrelated'
        self.assertEqual(self.status(), 'pending_review')

    def test_block_conflicts_and_unrelated_links(self):
        self.assertEqual(self.status(held={'sample'}),'pending_review')
        self.row['deadline_conflict'] = True
        self.assertEqual(self.status(),'pending_review')
        self.row['deadline_conflict'] = False
        self.draft['caption'] += '\nhttps://forms.gle/unrelated'
        self.assertEqual(self.status(), 'pending_review')

    def test_old_draft_never_approved_just_by_shortening_it(self):
        self.row['title'] = 'A'*231
        self.row['title_zh'] = '音乐学院外聘歌手试唱'
        self.assertEqual(generate.draft_title(self.row), '音乐学院外聘歌手试镜')
        self.row['application_deadline_date'] = '2000-12-17'
        self.assertEqual(self.status(), 'archived')
        self.row['publication_status'] = 'archived'
        self.assertEqual(self.status(), 'archived')

    def test_ambiguous_and_unknown_ids_are_never_approved(self):
        with patch.object(review, 'catalogue', return_value=[('音乐机会',self.row)]*2):
            lookup=review.catalogue_by_id()
        for collection in [lookup,{}]:
            status,_=review.disposition(self.draft, collection, set(), {'teatro.example'},set())
            self.assertEqual(status,'pending_review')

    def test_identical_source_and_registration_only_appears_once(self):
        self.row['application_url']=self.row['source_url']
        self.assertEqual(generate.draft_links(self.row),(self.row['source_url'],''))

    def test_separate_cutoffs_and_future_opening(self):
        self.row.update(application_deadline_date="2000-12-17", tracks=[
            {"role":"常规","application_deadline_date":"2000-12-17"},
            {"role":"协奏曲","application_deadline_date":"2099-04-15"}])
        self.assertTrue(generate.eligible(self.row, "音乐机会"))
        self.assertEqual(generate.directions(self.row),["协奏曲 2099-04-15"])
        self.assertEqual(self.status(),"pending_review")
        self.row["application_open_at"]="2099-04-01T10:00:00+02:00"
        self.assertFalse(generate.eligible(self.row, "音乐机会"))

    def test_teaching_jobs_do_not_displace_piano_contests_and_courses(self):
        from content_engine import market
        job = dict(self.row, title_zh="钢琴室内乐教授", disciplines=["piano","collaborative_piano"],
                   opportunity_type="faculty_recruitment")
        contest = dict(self.row, title_zh="钢琴比赛项目", disciplines=["piano"], opportunity_type="music_competition")
        course = dict(self.row, title_zh="钢琴进修课", disciplines=["piano"])
        drafts = market.drafts([job,contest,course], generate.TODAY)
        self.assertIn(job["title_zh"], drafts["院校招聘"])
        self.assertIn(job["title_zh"], drafts["合作钢琴"])
        piano = drafts["钢琴比赛与大师班"]
        self.assertNotIn(job["title_zh"], piano)
        self.assertIn(course["title_zh"], piano)
        self.assertIn(contest["title_zh"], piano)
        self.assertEqual(generate.format_cutoff("2027-01-03"), "2027-01-03")
        self.assertEqual(generate.format_cutoff("2027-01-03T23:00:00Z"), "2027-01-04 00:00（意大利时间）")

    def test_operating_report_is_private_and_evidence_based(self):
        from content_engine import market
        with patch.object(market,"fetch_bytes_with_robots") as fetch:
            data=market.build()
            fetch.assert_not_called()
            fetch.return_value={"status":"ok","body":b"<html>Loading Anubis</html>","content_type":"text/html"}
            self.assertIn("受限",market.observe(generate.TODAY, True)["status"])
        self.assertEqual(len(data["ids"]),len(set(data["ids"])))
        self.assertEqual(len(data["partners"]),len({x["id"] for x in data["partners"]}))
        self.assertNotIn("spoleto-libere-audizioni-2027",data["ids"])
        held={r["id"] for r in market.feed("italy_catalog_watch")["records"] if r.get("hold") or r.get("needs_confirmation")}
        self.assertFalse(held.intersection(data["ids"]))
        self.assertFalse(held.intersection(data["highlights"]))
        self.assertNotIn("https://",market.copy_for("空",[]))
        self.assertTrue(all(x in data["ids"] for x in data["highlights"]))
        self.assertLess(len(market.json.dumps(data,ensure_ascii=False).encode()),295000)
