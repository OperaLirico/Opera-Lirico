"""Offline OperaLab Bench. Run from repository root with python tests/operalab_bench.py.

No fetching, publishing or API keys. Use --html-dir for optional original C01.html ...
C10.html byte replays. Only matching snapshots are accepted. Exit nonzero on gaps.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
from importlib.metadata import version, PackageNotFoundError
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from auto_publish_official_events import classify_type
from extract_official_opportunity_pages import classify_date_mentions, extract_pdf, page_text
from watch_official_catalog import signals
from weekly_digest import eligible_items
from audit_opportunity_quality import parse_dt

CASES = json.loads(Path(__file__).with_name("operalab-bench.json").read_text(encoding="utf-8"))


@lru_cache(None)
def catalog(name):
    return json.loads((ROOT / "data" / (name + ".json")).read_text(encoding="utf-8"))["items"]


@lru_cache(None)
def digest_baseline():
    """Same historical input as tests/replay_digest.py, without copying the entire feed."""
    snapshot = subprocess.run(
        ["git", "show", "9ecff52413f5c3b5f298ebb7963b3fcc624d5936:data/opportunities.json"],
        cwd=ROOT, capture_output=True, timeout=15)
    if snapshot.returncode or hashlib.sha256(snapshot.stdout).hexdigest() != (
            "ee26b0909c56629f4f9012f790b8fc62fd2433c796f9a1dfc3e7999106dc487c"):
        raise ValueError("Missing or altered 2026-12-22 digest snapshot. Use a full checkout.")
    return {row["id"]: row for row in json.loads(snapshot.stdout)["items"]}


@lru_cache(None)
def pdf(file, digest):
    data = (ROOT / file).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("PDF snapshot changed")
    return extract_pdf(data)


def evaluate(case, html_dir=None):
    group = case["id"][0]
    expected = case["expected"]
    if group == "A":
        # Reference labels are from an earlier edition, not an independent discovery census.
        records = [r for r in catalog(case["catalog"]) if r.get("id", r.get("number")) == case["record"]]
        if len(records) != 1:
            return False, {"matches": len(records)}, "10_catalog"
        record = records[0]
        actual = {field: record.get(field) for field in expected}
        source = record.get("source_url", record.get("url"))
        if case["catalog"] != "conservatori" and not any(
            isinstance(e, dict) and e.get("excerpt") and e.get("url")
            and e["url"] in (source, record.get("announcement_url"), record.get("official_pdf_url"))
            for e in record.get("evidence") or []
        ):
            return False, actual, "07_evidence"
        if source != case["url"]:
            return False, {"source": source}, "02_channel"
        if actual != expected:
            return False, actual, "07_fields"
        if case["catalog"] == "opportunities":
            guess = classify_type(record["title"] + " " + case["evidence"])
            return guess == expected["opportunity_type"], {"catalog": "match", "type": guess}, "06_type"
        return True, {"catalog": "match"}, None
    if group == "B":
        text, kind = pdf(case["file"], case["sha256"])
        found = expected.casefold() in text.casefold()
        return found, {"method": kind, "field_text_present": found}, "05_pdf"
    if group == "C":
        excerpt = case["evidence"]
        mode = "excerpt"
        if html_dir:
            body = (html_dir / (case["id"] + ".html")).read_bytes()
            if hashlib.sha256(body).hexdigest() != case["sha256"]:
                raise ValueError("HTML snapshot changed")
            document, kind = page_text(body, "text/html", case["url"])
            if kind != "html" or excerpt not in document["text"]:
                return False, {"missing": excerpt}, "04_html"
            mode = "html+excerpt"
        # Judge only the specific clause. One page can list multiple voice parts.
        direct = [m["date"] for m in classify_date_mentions(excerpt) if m["role"] == "application_deadline"]
        clues = signals(excerpt)["deadlines"]
        target = [expected] if expected else []
        return clues == target, {"mode": mode, "primary": direct, "watch": clues}, "07_cue"
    if group == "D":
        row = next(r for r in catalog("opportunities") if r["id"] == case["record"])
        frozen = digest_baseline().get(case["record"], {})
        if any(r.get("announcement_url") != case["url"] for r in (row, frozen)):
            return False, row.get("announcement_url"), "02_channel"
        now = datetime.fromisoformat(case["now"])
        # A re-verification tomorrow cannot qualify as evidence for yesterday.
        historical = bool(eligible_items([frozen], now))
        rolling = bool(eligible_items([row], now))
        verified = parse_dt(row.get("last_verified_at") or row.get("checked_at"))
        future = bool(verified and verified > now)
        actual = dict(historical=historical, rolling=rolling, later_verification=future)
        ok = historical == expected and rolling == (False if future else expected)
        return ok, actual, "09_digest_eligibility"
    raise ValueError("unknown group")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "acceptance", "regression"])
    parser.add_argument("--html-dir", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    if (len({c["id"] for c in CASES}) != len(CASES)
            or Counter(c["id"][0] for c in CASES) != {"A": 20, "B": 10, "C": 10, "D": 10}):
        parser.error("Expected unique IDs and the complete v1.0 sample")
    results = []
    for case in CASES:
        if args.split and args.split != case["split"]:
            continue
        try:
            ok, actual, reason = evaluate(case, args.html_dir)
            status = "PASS" if ok else "FAIL"
            if case["id"].startswith("B") and actual["method"] in (
                    "pdf_parser_unavailable", "pdf_no_text_requires_ocr"):
                status = "BLOCKED"
        except (OSError, ValueError, StopIteration) as error:
            status, actual, reason = "BLOCKED", None, str(error) or "missing record"
        results.append({"id": case["id"], "split": case["split"], "status": status,
                        "actual": actual, "reason": None if status == "PASS" else reason})
    try:
        reader = version("pypdf")
    except PackageNotFoundError:
        reader = None
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True)
    print(json.dumps({"dirty": bool(dirty.stdout), "utc": datetime.now(timezone.utc).isoformat(), "head": git.stdout.strip(),
                      "pypdf": reader, "seconds": round(time.perf_counter() - start, 3),
                      "scope": "A catalog drift and 16 short-input types, B PDF text, C watch clues, D 9ecff524 and rolling draft selection",
                      "counts": Counter(r["status"] for r in results), "results": results},
                     indent=2, ensure_ascii=False))
    return int(not results or any(r["status"] != "PASS" for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
