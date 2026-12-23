"""No provider, no real subscriber information and no send in these tests."""
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import weekly_delivery as w
from rea_weekly_check import verify

NOW = datetime.fromisoformat('2026-12-28T09:00:00+01:00')
CHECK = '2026-12-27T14:00:00+01:00'
URL = 'https://example.org/call'


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/'data').mkdir()
        self.row = dict(id='sample', publication_status='published', review_status='verified',
                        publisher_status='official', source_url=URL, announcement_url=URL,
                        title='Example & test', application_deadline_date='2027-01-03',
                        checked_at=CHECK, evidence=[dict(url=URL,excerpt='Call',checked_at=CHECK)])
        self.watch = dict(generated_at=CHECK, records=[dict(id='sample',hold=False,
                          last_success=CHECK,urls=[URL],issues=[])])
        self.subs = [dict(id='s1',type='regular',metadata=dict(consent=True,source='site:newsletter-form'))]
        self.emails = []
        self.posted = []
        self.changes = {}

    def api(self,method,url,payload=None):
        if method=='GET' and url.endswith('em_test'):
            return {**self.draft, **self.changes}
        if method=='GET':
            data = self.subs if url.endswith('subscribers') else self.emails
            return dict(results=data,count=len(data),next=None)
        self.posted.append(url)
        if url.endswith('/publish'):
            return dict(id='em_test',status='about_to_send')
        self.draft = dict(payload,id='em_test',should_trigger_pay_per_email_billing=False)
        self.emails.append(self.draft)
        return self.draft

    def send(self,now=NOW):
        (self.root/'data/opportunities.json').write_text(json.dumps(dict(items=[self.row])))
        (self.root/'data/italy_catalog_watch.json').write_text(json.dumps(self.watch))
        return w.deliver(self.api,self.root,now,100)

    def test_once_and_no_replay(self):
        self.assertIn('about_to_send',self.send())
        with self.assertRaises(ValueError):
            self.send()
        self.draft['status']='sent'
        self.assertIn('Already sent',self.send())
        self.assertEqual(len(self.posted),2)
        self.assertIn('具体时间未注明',self.draft['body'])

    def test_no_send_for_conflict_or_hold(self):
        self.row['deadline_conflict']=True
        with self.assertRaises(ValueError):
            self.send()
        self.row['deadline_conflict']=False
        self.watch['records'][0]['hold']=True
        with self.assertRaises(ValueError):
            self.send()
        self.assertEqual(self.posted,[])

    def test_no_blind_retry_if_timeout(self):
        original=self.api
        def uncertain(method,url,payload=None):
            data=original(method,url,payload)
            if url.endswith('/publish'):
                raise TimeoutError()
            return data
        self.api=uncertain
        with self.assertRaises(TimeoutError):
            self.send()
        with self.assertRaises(ValueError):
            self.send()
        self.assertEqual(len(self.posted),2)

    def test_stale_missing_or_changed_watch(self):
        for delta in [dict(last_success='2025-01-01T10:00:00Z'),dict(issues=['new terms']),dict(urls=[])]:
            old=self.watch['records'][0]
            self.watch['records'][0]={**old,**delta}
            with self.assertRaises(ValueError):
                self.send()
            self.watch['records'][0]=old
        self.assertFalse(self.posted)

    def test_no_opt_in_or_too_many(self):
        user=self.subs[0]
        for audience in [[],[dict(user,type='unactivated')],[dict(user,metadata={})],
                         [dict(user,id=str(i)) for i in range(101)]]:
            self.subs=audience
            with self.assertRaises(ValueError):
                self.send()
        self.assertFalse(self.posted)

    def test_paid_or_changed_draft(self):
        for delta in [dict(should_trigger_pay_per_email_billing=True),dict(body='changed'),
                      dict(status='sent'),dict(archival_mode='enabled')]:
            self.emails=[]
            self.changes=delta
            with self.assertRaises(ValueError):
                self.send()
        self.assertFalse(any(x.endswith('/publish') for x in self.posted))

    def test_manual_runs_and_non_monday_denied(self):
        with patch.dict(os.environ,{},clear=True),self.assertRaises(ValueError):
            w.main()
        with self.assertRaises(ValueError):
            self.send(NOW.replace(day=29))
        self.assertFalse(self.posted)

    def test_auditor_rejects_dropped_record_and_link(self):
        for selected in ([],[self.row]):
            with self.assertRaises(ValueError):
                verify([self.row],self.watch,selected,'全部开放机会</h2><ol></ol>',NOW)

    def test_no_foreign_pagination(self):
        with self.assertRaises(ValueError):
            w.collection(lambda *a:dict(results=[],next='https://example.org/steal'),'emails')
