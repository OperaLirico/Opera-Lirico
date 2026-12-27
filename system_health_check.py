#!/usr/bin/env python3
"""Read-only system health checks for Opera Lirico."""
from __future__ import annotations
import hashlib
import json
import os
import re
import ssl
from http.client import IncompleteRead, RemoteDisconnected
from urllib.parse import urlsplit
import sys
import time
from pathlib import Path
from scripts.public_site import LEGACY_BASE, PUBLIC_BASE
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
BASE_URL = PUBLIC_BASE.rstrip("/")
OPS_URL = "https://opera-lirico-ops.wl19971007.workers.dev"
JSON_FILES = (
    "data/masterclasses.json",
    "data/opportunities.json",
    "data/conservatori.json",
    "data/repertoire.json",
)
PUBLIC_PATHS = (
    "/",
    "/masterclasses.html",
    "/data/masterclasses.json",
    "/data/opportunities.json",
    "/data/conservatori.json",
)

def parse_datetime(value, context):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"{context}: invalid ISO datetime {value!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{context}: datetime must include a timezone")
    return parsed

def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"{path.relative_to(ROOT)}: cannot parse JSON: {exc}") from exc

def check_discovery_freshness(payload, now):
    # A missing scheduled run produces no failure event. Check the last persisted data.
    # A no-op or cooldown batch must not mask a stalled fetcher.
    last_read = next((r.get("started_at") for r in payload.get("runs", [])
                      if r.get("pages_read", r.get("pages_checked", 0)) > 0), None)
    if payload.get("runs") and not last_read:
        raise ValueError("No successful discovery batch in the retained history")
    stamp = parse_datetime(last_read or payload.get("updated_at"), "Italy discovery")
    if stamp > now + timedelta(minutes=10) or now - stamp > timedelta(hours=48):
        raise ValueError(f"Italy discovery last updated at {stamp.isoformat()}. Check the scheduled workflow.")
    if not any(row.get("fetch_status") == "ok" for row in payload.get("pages", [])):
        raise ValueError("Italy discovery has no readable sources")


def check_archive_lag(items, today):
    for item in items:
        if item.get("publication_status") != "published":
            continue
        deadline = item.get("application_deadline_at") or item.get("application_deadline_date")
        if "opportunity_type" in item:
            end = item.get("performance_end_at") or item.get("audition_end_at")
            cutoffs = (end, deadline)
        else:
            cutoffs = (item.get("end_at") or item.get("start_at") or deadline,)
        for value in cutoffs:
            if value and datetime.fromisoformat(value).date() < today - timedelta(days=1):
                raise ValueError(f"Archive overdue for {item.get('id')}. Check the automatic publisher.")


def check_local_data():
    check_discovery_freshness(load_json(ROOT / "data/italy_official_page_reviews.json"), datetime.now(timezone.utc))
    checked = ["official source discovery freshness"]
    for relative in JSON_FILES:
        path = ROOT / relative
        if not path.is_file():
            raise ValueError(f"Required public data file is missing: {relative}")
        payload = load_json(path)
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise ValueError(f"{relative}: expected an object with an items array")
        if relative in {"data/opportunities.json", "data/masterclasses.json"}:
            check_archive_lag(payload["items"], datetime.now(ZoneInfo("Europe/Rome")).date())
        checked.append(relative)

    masterclasses = load_json(ROOT / "data/masterclasses.json")
    schema = load_json(ROOT / "data/masterclass.schema.json")
    required = schema.get("required", [])
    items = masterclasses["items"]
    ids = [item.get("id") for item in items]
    if any(not value for value in ids) or len(ids) != len(set(ids)):
        raise ValueError("Published masterclasses contain missing or duplicate IDs")

    for index, item in enumerate(items, 1):
        label = f"masterclass #{index} ({item.get('id')})"
        missing = [key for key in required if not item.get(key)]
        if missing:
            raise ValueError(f"{label}: missing required fields: {', '.join(missing)}")
        if item.get("publication_status") not in {"published", "archived"} or item.get("review_status") != "verified" or item.get("publisher_status") != "official":
            raise ValueError(f"{label}: public record failed the publication gate")
        if not str(item.get("source_url", "")).startswith("https://"):
            raise ValueError(f"{label}: source_url must use HTTPS")
        evidence = item.get("evidence") or []
        if not evidence:
            raise ValueError(f"{label}: evidence is missing")
        for evidence_index, record in enumerate(evidence, 1):
            evidence_label = f"{label}, evidence #{evidence_index}"
            if not str(record.get("url", "")).startswith("https://") or not str(record.get("excerpt", "")).strip():
                raise ValueError(f"{evidence_label}: evidence URL/excerpt is incomplete")
            parse_datetime(record.get("checked_at"), evidence_label)
        for field in ("checked_at", "last_verified_at", "start_at", "end_at", "application_deadline_at"):
            if item.get(field):
                parse_datetime(item[field], f"{label}.{field}")
        if item.get("start_at") and item.get("end_at") and parse_datetime(item["end_at"], label) < parse_datetime(item["start_at"], label):
            raise ValueError(f"{label}: end_at is earlier than start_at")

    candidates_path = ROOT / "data/masterclass_candidates.json"
    if candidates_path.is_file():
        candidates = load_json(candidates_path)
        candidate_ids = [item.get("candidate_id") for item in candidates.get("items", [])]
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("Masterclass candidate queue contains duplicate candidate IDs")
        for item in candidates.get("items", []):
            if item.get("review_status") != "verified" and item.get("publication_status") == "published":
                raise ValueError(f"Unverified candidate {item.get('candidate_id')} is marked published")
    checked.extend(["masterclass publication gate and evidence", "masterclass candidate queue isolation"])
    return checked

def retryable(error):
    # A server-selected retry time belongs to a later sweep, never a tight local loop.
    if isinstance(error, HTTPError):
        return error.code in {408, 500, 502, 503, 504} and (error.headers or {}).get("Retry-After") is None
    cause = error.reason if isinstance(error, URLError) else error
    if isinstance(cause, ssl.SSLError):
        return False
    return isinstance(cause, (TimeoutError, ConnectionError, IncompleteRead, RemoteDisconnected)) or (
        isinstance(error, URLError) and isinstance(cause, OSError))


def report_retry(url, failures, outcome):
    if not failures:
        return
    path = urlsplit(url).path or "/"
    # Report transport separately. A later content check can still reject the response.
    label = re.sub(r"[^a-zA-Z0-9._/-]", "_", path)[:180]
    row = f"- GET `{label}` · {', '.join(failures)} · {outcome}"
    print(row, file=sys.stderr)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
            print(row, file=file)


def fetch_url(url, attempts=3):
    failures = []
    for attempt in range(attempts):
        try:
            request = Request(url, headers={"User-Agent": "OperaLirico-SystemHealth/1.0", "Accept": "*/*"})
            with urlopen(request, timeout=20) as response:
                if response.status != 200:
                    raise RuntimeError(f"{url}: HTTP {response.status}")
                body = response.read()
                if not body:
                    raise RuntimeError(f"{url}: empty response")
        except (HTTPError, URLError, TimeoutError, ConnectionError, IncompleteRead, RuntimeError) as exc:
            failures.append(f"HTTP {exc.code}" if isinstance(exc, HTTPError) else type(exc).__name__)
            if attempt + 1 >= attempts or not retryable(exc):
                report_retry(url, failures, f"stopped after {attempt+1} request(s)")
                raise RuntimeError(f"Public endpoint unavailable after {attempt+1} attempts: {url}: {exc}") from exc
            time.sleep(2 ** attempt)
            continue
        report_retry(url, failures, f"HTTP 200 on request {attempt+1}, content checked separately")
        return body
    raise ValueError("A positive request budget is required")


def check_library(base_url, day):
    """Use only the checked-out release as a source of page paths. Never follow URLs from live JSON."""
    checked = []
    for path in ("data/vocal_scores.json", "data/repertoire.json", "data/study/index.json",
                 "assets/role-practice.js"):
        live = fetch_url(base_url.rstrip("/") + "/" + path)
        expected = (ROOT / path).read_bytes()
        if path == "data/repertoire.json" and PUBLIC_BASE != LEGACY_BASE:
            # Mirror the file URL rewrite performed by scripts/build-public.mjs.
            catalogue = json.loads(expected)
            for item in catalogue["items"]:
                file = item.get("downloadUrl")
                if file and item["score"].get("file_url") == LEGACY_BASE + file:
                    item["score"]["file_url"] = PUBLIC_BASE + file
            matches = json.loads(live) == catalogue
        else:
            matches = live == expected
        if not matches:
            raise RuntimeError(f"Published library differs from checkout at {path}. Check the deployed revision.")
        checked.append("/" + path)
    # Rotate through the full list at bounded cost, even as the catalogue grows.
    pages = [page for e in load_json(ROOT / "data/study/index.json")["editions"] for page in e["pages"]]
    if not pages:
        raise RuntimeError("Missing study pages")
    batch = min(7, len(pages))
    for index in range(batch):
        page = pages[(day.toordinal() * batch + index) % len(pages)]
        path = page["image"]
        if not re.fullmatch(r"data/study/[a-z0-9-]+[.]png", path):
            raise RuntimeError("Unexpected local study path")
        body = fetch_url(base_url.rstrip("/") + "/" + path)
        if hashlib.sha256(body).hexdigest() != page["sha256"]:
            raise RuntimeError(f"Published page failed integrity check at {path}")
        checked.append("/" + path)
    return checked


def check_public_site(base_url):
    checked = []
    for path in PUBLIC_PATHS:
        url = base_url.rstrip("/") + path
        body = fetch_url(url)
        if path.endswith(".json"):
            try:
                payload = json.loads(body.decode("utf-8"))
            except Exception as exc:
                raise RuntimeError(f"{url}: response is not valid UTF-8 JSON: {exc}") from exc
            if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
                raise RuntimeError(f"{url}: response JSON has an unexpected structure")
        elif path == "/" and b"OperaLab." not in body:
            raise RuntimeError(f"{url}: homepage response does not contain expected OperaLab. brand")
        elif path == "/masterclasses.html" and b"Opera Lirico" not in body and b"masterclass" not in body.lower():
            raise RuntimeError(f"{url}: masterclass page does not contain expected content")
        checked.append(path)
    # A push can start before its matching Pages deployment. Compare on the scheduled or manual sweep.
    if os.environ.get("GITHUB_EVENT_NAME") != "push":
        checked.extend(check_library(base_url, datetime.now(timezone.utc).date()))
    return checked

def check_ops_dashboard(base_url):
    root = fetch_url(base_url.rstrip("/") + "/")
    if b"Opera Lirico" not in root or b"\xe8\xbf\x90\xe8\x90\xa5\xe5\x90\x8e\xe5\x8f\xb0" not in root:
        raise RuntimeError("Operations dashboard root is not serving the expected login page")
    health_body = fetch_url(base_url.rstrip("/") + "/api/health")
    try:
        health = json.loads(health_body.decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"Operations health endpoint returned invalid JSON: {exc}") from exc
    if health != {"ok": True, "service": "opera-lirico-ops"}:
        raise RuntimeError("Operations health endpoint returned an unexpected response")

    protected_paths = (
        "/api/session",
        "/api/data",
        "/api/content/drafts",
        "/api/discovery/coverage",
        "/api/workflows",
        "/api/admin/backup",
    )
    for path in protected_paths:
        request = Request(base_url.rstrip("/") + path, headers={"User-Agent": "OperaLirico-SystemHealth/1.0"})
        try:
            with urlopen(request, timeout=20) as response:
                status = response.status
        except HTTPError as exc:
            status = exc.code
        except (URLError, TimeoutError) as exc:
            raise RuntimeError(f"Operations endpoint {path} could not be reached: {exc}") from exc
        expected = (401, 503) if path == "/api/admin/backup" else (401,)
        if status not in expected:
            raise RuntimeError(f"Protected endpoint {path} returned HTTP {status}; expected one of {expected} without credentials")
    return ["operations dashboard login page", "public runtime health endpoint", *[f"{path} rejects unauthenticated access" for path in protected_paths]]

def main():
    base_url = sys.argv[1] if len(sys.argv) > 1 else BASE_URL
    print("Opera Lirico read-only health check")
    print(f"Public base URL: {base_url}")
    try:
        local = check_local_data()
        remote = check_public_site(base_url)
        ops = check_ops_dashboard(OPS_URL)
    except Exception as exc:
        print(f"HEALTH CHECK FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"PASS: {len(local)} local data and publication checks")
    for item in local:
        print(f"  - {item}")
    print(f"PASS: {len(remote)} deployed public endpoints")
    for item in remote:
        print(f"  - {item}")
    print(f"PASS: {len(ops)} private-dashboard availability and access-control checks")
    for item in ops:
        print(f"  - {item}")
    print("No content was modified.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
