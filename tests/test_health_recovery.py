"""Whole-page response checks against the real checked-out library, with no network calls."""
import io
import json
import os
import ssl
import unittest
from contextlib import redirect_stderr
from datetime import date, timedelta
from email.message import Message
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import system_health_check as health


class TransientReads(unittest.TestCase):
    def run_read(self, sequence, *, success=False):
        log = io.StringIO()
        with patch.object(health, "urlopen", side_effect=sequence) as fetch, \
                patch.object(health.time, "sleep") as pause, \
                patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}), redirect_stderr(log):
            url = "https://example.org/catalogue?discard=one"
            if success:
                self.assertEqual(health.fetch_url(url), b"ok")
            else:
                with self.assertRaises(RuntimeError):
                    health.fetch_url(url)
        self.assertNotIn("discard", log.getvalue())
        return fetch.call_count, [c.args[0] for c in pause.call_args_list], log.getvalue()

    @staticmethod
    def error(code, later=False):
        headers = Message()
        if later:
            headers["Retry-After"] = "300"
        return HTTPError("https://example.org/", code, "test", headers, None)

    def test_one_transport_recovery_and_bounded_backoff(self):
        reply = io.BytesIO(b"ok")
        reply.status = 200
        count, delays, log = self.run_read([self.error(503), reply], success=True)
        self.assertEqual((count, delays), (2, [1]))
        self.assertIn("HTTP 503", log)
        self.assertIn("200 on request 2", log)
        count, delays, log = self.run_read([URLError(TimeoutError()), self.error(502), self.error(504)])
        self.assertEqual((count, delays), (3, [1, 2]))
        self.assertIn("stopped after 3", log)

    def test_permanent_failures_never_replay(self):
        empty = io.BytesIO()
        empty.status = 200
        for error in (self.error(403), self.error(404), self.error(429), self.error(503, True),
                      URLError(ssl.SSLCertVerificationError()), empty):
            with self.subTest(error=str(error)):
                self.assertEqual(self.run_read([error])[:2], (1, []))
        workflow = (health.ROOT / ".github/workflows/system-health-check.yml").read_text()
        self.assertEqual(workflow.count("python system_health_check.py"), 1)


class PublishedLibrary(unittest.TestCase):
    url = "https://example.org/base"
    day = date(2026, 12, 27)

    def read(self, url):
        self.assertTrue(url.startswith(self.url + "/"))
        path = url.removeprefix(self.url + "/")
        data = (health.ROOT / path).read_bytes()
        if path == "data/repertoire.json":
            # The publisher rebases local PDF links, while source records keep their audited URLs.
            return data.replace((health.LEGACY_BASE + "data/scores/").encode(),
                                (health.PUBLIC_BASE + "data/scores/").encode())
        return data

    def test_domain_switch_requires_the_published_score_urls(self):
        raw = (health.ROOT / "data/repertoire.json").read_bytes()
        with patch.object(health, "PUBLIC_BASE", "https://operalab.art/"):
            with patch.object(health, "fetch_url", side_effect=self.read):
                self.assertIn("/data/repertoire.json", health.check_library(self.url, self.day))

            def stale(url):
                return raw if url.endswith("/data/repertoire.json") else self.read(url)

            with patch.object(health, "fetch_url", side_effect=stale), \
                    self.assertRaisesRegex(RuntimeError, "data/repertoire.json"):
                health.check_library(self.url, self.day)

    def test_rotation_covers_the_entire_catalogue_and_is_bounded(self):
        index = health.load_json(health.ROOT / "data/study/index.json")
        pages = {"/"+p["image"] for e in index["editions"] for p in e["pages"]}
        seen = set()
        with patch.object(health, "fetch_url", side_effect=self.read):
            for i in range((len(pages)+6)//7):
                paths = health.check_library(self.url, self.day+timedelta(days=i))
                self.assertLessEqual(len(paths), 11)
                seen.update(p for p in paths if p.endswith(".png"))
        self.assertEqual(seen, pages)

    def test_stale_catalogue_unreleased_notes_or_corrupt_page_stop_the_check(self):
        for suffix in ("vocal_scores.json", "repertoire.json", "study/index.json", "role-practice.js", ".png"):
            def serve(url):
                content = self.read(url)
                if not url.endswith(suffix):
                    return content
                if suffix.endswith(".json"):
                    obj = json.loads(content)
                    if "items" in obj:
                        obj["items"].pop()
                    else:
                        obj["editions"][0]["intro"] = "unreviewed"
                    return json.dumps(obj).encode()
                return b"wrong bytes"
            with self.subTest(suffix=suffix), patch.object(health, "fetch_url", side_effect=serve), \
                    self.assertRaisesRegex(RuntimeError, "Published"):
                health.check_library(self.url, self.day)

    def test_schedule_checks_release_while_push_may_precede_deployment(self):
        def read(url):
            if url.endswith("/"):
                return b"OperaLab."
            if url.endswith(".html"):
                return b"masterclass"
            return b'{"items":[]}'
        for event in ("schedule", "workflow_dispatch", "push"):
            with patch.dict(os.environ, {"GITHUB_EVENT_NAME":event}), \
                    patch.object(health, "fetch_url", side_effect=read), \
                    patch.object(health, "check_library", return_value=["/data/study/index.json"]) as check:
                paths = health.check_public_site(self.url)
                self.assertEqual("/data/study/index.json" in paths, event != "push")
                self.assertEqual(check.call_count, int(event != "push"))
