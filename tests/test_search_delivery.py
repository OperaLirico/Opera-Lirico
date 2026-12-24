from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from scripts import indexnow as ix


class IndexNowDelivery(TestCase):
    def test_scoped_changes_and_deletions(self):
        old = {"": "a", "removed/": "b"}
        new = {"": "a", "calls/test/": "c"}
        self.assertEqual(ix.delta(old, new), [ix.BASE+"calls/test/", ix.BASE+"removed/"])
        for path in ["//bad.example/", "../", "?query=x", "foo/%2e%2e/", "https://bad.example"]:
            with self.assertRaises(ValueError):
                ix.delta({}, {path:"b"})

    def test_confirm_before_post_and_no_duplicates(self):
        with TemporaryDirectory() as tmp:
            state = Path(tmp)
            site = state / "public"
            site.mkdir()
            (site / "sitemap.xml").write_text("map")
            (state / "current.json").write_text(json.dumps({"":"1","schools/":"2"}))
            posts = []
            def fake(url, data=None):
                if data:
                    self.assertEqual(url, ix.ENDPOINT)
                    posts.append(json.loads(data))
                    return 202,b""
                self.assertTrue(url.startswith(ix.BASE))
                return 200,(site / url.split("?")[0].removeprefix(ix.BASE)).read_bytes()
            with patch.multiple(ix, STATE=state, CACHE=state/"cache", SITE=site):
                ix.prepare()
                with self.assertRaises(RuntimeError):
                    ix.deliver(lambda url:(404,b""), lambda seconds:None)
                self.assertEqual(posts, [])
                ix.deliver(fake)
                ix.deliver(fake)
                self.assertEqual(len(posts),1)
                self.assertEqual(posts[0]["urlList"],[ix.BASE,ix.BASE+"schools/"])
                self.assertEqual(posts[0]["keyLocation"],ix.BASE+posts[0]["key"]+".txt")
                (state / "current.json").write_text(json.dumps({"":"2","schools/":"2"}))
                ix.prepare()
                ix.deliver(fake)
                self.assertEqual(posts[1]["urlList"],[ix.BASE])
                alternate = "https://operalab.art/" if ix.BASE == ix.LEGACY_BASE else ix.LEGACY_BASE
                with patch.object(ix, "BASE", alternate):
                    ix.deliver(fake)
                    ix.deliver(fake)
                    self.assertEqual(len(posts), 3)
                    self.assertEqual(posts[2]["host"], alternate.split("/")[2])
                    self.assertEqual(posts[2]["urlList"], [alternate, alternate + "schools/"])
                    self.assertTrue(posts[2]["keyLocation"].startswith(alternate))
                ix.deliver(fake)
                self.assertEqual(posts[3]["urlList"], [ix.BASE, ix.BASE + "schools/"])
