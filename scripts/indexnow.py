"""Send one deduplicated batch per production release, only after the actual site is live."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

if __package__:
    from .public_site import PUBLIC_BASE as BASE, LEGACY_BASE
else:
    from public_site import PUBLIC_BASE as BASE, LEGACY_BASE
ENDPOINT = "https://api.indexnow.org/indexnow"
STATE = Path(".search-state")
CACHE = STATE / "accepted"
SITE = Path("_site")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, data=None):
    req = Request(url, data=data, headers={"Content-Type": "application/json; charset=utf-8"} if data else {})
    with build_opener(NoRedirect()).open(req, timeout=16) as res:
        return res.status, res.read(4_000_000)


def load(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def delta(previous, current):
    paths = sorted(p for p in set(previous) | set(current) if previous.get(p) != current.get(p))
    if any(not re.fullmatch(r"(?:[a-z0-9-]+/)*(?:[a-z0-9-]+\.html)?", p) for p in paths):
        raise ValueError("Non-canonical path in change set")
    return [BASE + path for path in paths]


def prepare():
    CACHE.mkdir(parents=True, exist_ok=True)
    file = CACHE / "verification"
    # This is public IndexNow proof, published only at its protocol path, not an account credential.
    key = file.read_text() if file.exists() else secrets.token_hex(16)
    if not re.fullmatch("[0-9a-f]{32}", key):
        raise ValueError("Unexpected verification file format")
    file.write_text(key)
    (SITE / (key + ".txt")).write_text(key)
    # Detect accidental deploys of an older version before notifying.
    (SITE / "release.txt").write_text(hashlib.sha256((STATE / "current.json").read_bytes()).hexdigest())


def deliver(fetch=request, pause=time.sleep):
    current = load(STATE / "current.json")
    if "" not in current:
        raise ValueError("Missing production URL list")
    # Do not reuse the previous host's acknowledgement on cutover or rollback.
    receipt = CACHE / "accepted-base.txt"
    last_base = receipt.read_text().strip() if receipt.exists() else LEGACY_BASE
    previous = load(CACHE / "hashes.json") if last_base == BASE else {}
    urls = delta(previous, current)
    if not urls:
        return "No changed pages. No notification sent."
    key = (CACHE / "verification").read_text()
    location = BASE + key + ".txt"
    proof = (SITE / "release.txt").read_bytes()
    for attempt in range(6):
        try:
            if (fetch(BASE+"release.txt?v="+proof[:16].decode())[1] == proof and
                    fetch(location)[1] == key.encode() and
                    fetch(BASE+"sitemap.xml?v="+proof[:16].decode())[1] == (SITE/"sitemap.xml").read_bytes()):
                break
        except (URLError, TimeoutError):
            pass
        pause(5)
    else:
        raise RuntimeError("Published snapshot or verification file not confirmed. No submission.")
    for start in range(0, len(urls), 10000):
        batch = urls[start:start+10000]
        payload = dict(host=urlsplit(BASE).hostname, key=key, keyLocation=location, urlList=batch)
        status, _ = fetch(ENDPOINT, json.dumps(payload).encode())
        if status not in (200, 202):
            raise RuntimeError("IndexNow submission not accepted")
        print(f"IndexNow HTTP {status}, URLs: {len(batch)}. " +
              ("Received, key verification pending." if status == 202 else "Received. Indexing is not guaranteed."))
        for url in batch:
            path = url[len(BASE):]
            if path in current:
                previous[path] = current[path]
            else:
                previous.pop(path, None)
        (CACHE / "hashes.json").write_text(json.dumps(previous))
        receipt.write_text(BASE)
    return f"IndexNow notified of {len(urls)} changes. Not an indexing report."


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["send"] and os.environ.get("GITHUB_REPOSITORY")=="OperaLirico/Opera-Lirico" and os.environ.get("GITHUB_REF")=="refs/heads/main":
        try:
            print(deliver())
        except (HTTPError, URLError, TimeoutError, RuntimeError) as error:
            print(f"::warning::IndexNow delivery incomplete ({getattr(error,'code',type(error).__name__)}). Retry on next publication.")
            sys.exit(1)
    else:
        sys.exit("Use prepare, or send on the production branch.")
