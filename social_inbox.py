"""Private, ephemeral OCR and comparison job. No submissions go into the checkout or logs."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib import error, parse, request
from datetime import datetime

import social_review as review

OPS = "https://opera-lirico-ops.wl19971007.workers.dev"
INBOX = "/api/social/inbox"
DATA = Path(__file__).resolve().parent / "data"


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def session(password):
    client = request.build_opener(NoRedirect)
    headers = {"Content-Type": "application/json", "Origin": OPS,
               "User-Agent": "OperaLab-Private-Review/1.0"}

    def call(path, method="GET", body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = request.Request(OPS + path, data=data, method=method, headers=headers)
        with client.open(req, timeout=20) as resp:
            if path == "/api/login":
                cookie = resp.headers["Set-Cookie"].split(";", 1)[0]
                if not cookie.startswith("__Host-opera_ops="):
                    raise ValueError("Invalid session")
                headers["Cookie"] = cookie
            return json.load(resp)

    call("/api/login", "POST", {"password": password})
    return call


def sanitize_image():
    # Decode untrusted input in a separate process with no credentials. Strip metadata.
    from io import BytesIO
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 3_000_000
    with Image.open(BytesIO(sys.stdin.buffer.read(414000)), formats=["JPEG"]) as image:
        if max(image.size) > 1600 or min(image.size) < 20:
            raise ValueError("Unsupported dimensions")
        ImageOps.grayscale(image).save(sys.stdout.buffer, format="PPM")


def recognize(poster):
    clean_env = {"PATH": os.environ["PATH"], "OMP_THREAD_LIMIT": "1"}
    raw = base64.b64decode(poster, validate=True)
    if len(raw) > 412500 or not raw.startswith(b"\xff\xd8\xff"):
        raise ValueError("Invalid poster")
    img = subprocess.run([sys.executable, "-B", __file__, "--sanitize"], input=raw,
                         capture_output=True, timeout=8, env=clean_env, check=True)
    r = subprocess.run(["tesseract", "stdin", "stdout", "-l", "ita+eng", "--psm", "6"],
                       input=img.stdout, capture_output=True, timeout=30, env=clean_env, check=True)
    return r.stdout.decode("utf-8", errors="replace").strip()[:4000]


def process(call, records, today):
    cursor, checked, photos, failures = "", 0, 0, 0
    while True:
        page = call(INBOX + "?cursor=" + parse.quote(cursor, safe=""))
        for tip in sorted(page["items"], key=lambda t:t.get("checked", "")):
            if not re.fullmatch("[a-f0-9]{64}", tip["id"]):
                raise ValueError("Invalid id")
            path = INBOX + "/" + tip["id"]
            body = {}
            if tip.get("has_poster") and photos < 10:
                photos += 1
                try:
                    poster = call(path).get("poster")
                    if poster and (text := recognize(poster)):
                        body["ocr"] = text
                except (ValueError, OSError, subprocess.SubprocessError):
                    failures += 1
            text = tip["text"] + "\n" + body.get("ocr", tip.get("ocr", ""))
            body["analysis"] = review.inspect(text, records, today)
            if tip.get("analysis") == body["analysis"] and "ocr" not in body:
                continue
            try:
                call(path, "PATCH", body)
                checked += 1
            except error.HTTPError as exc:
                if exc.code not in (404, 410):
                    raise
        cursor = page.get("next")
        if not cursor:
            return checked, photos, failures


def run():
    password = os.environ.pop("OPS_DASHBOARD_PASSWORD")
    now = datetime.now(review.ROME)
    watch = json.loads((DATA / "italy_catalog_watch.json").read_text(encoding="utf-8"))
    rows = review.catalog(DATA, watch, now)
    for attempt in range(5):
        try:
            return process(session(password), rows, now.date())
        except error.HTTPError as exc:
            if exc.code not in (404, 502, 503) or attempt == 4:
                raise
            time.sleep(20)


if __name__ == "__main__":
    if sys.argv[1:] == ["--sanitize"]:
        sanitize_image()
    else:
        try:
            checked, photos, failures = run()
            print("Private comparisons updated:", checked, "posters attempted:", photos, "failed:", failures)
            if failures:
                print("::warning::Some posters could not be read and remain available for review.")
        except Exception as exc:
            sys.exit("Private review unavailable: " + type(exc).__name__ + " " + str(getattr(exc, "code", "")))
