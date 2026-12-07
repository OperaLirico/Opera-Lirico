#!/usr/bin/env python3
"""Publish masterclass candidates explicitly confirmed in the private dashboard."""
from __future__ import annotations
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
CANDIDATES_PATH = ROOT / "data" / "masterclass_candidates.json"
PUBLISHED_PATH = ROOT / "data" / "masterclasses.json"
API = "https://api.cloudflare.com/client/v4"
PREFIX = "masterclass-review:"

def now_iso():
    return datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds")

def canonical_url(value):
    parts = urlsplit(str(value or "").strip())
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), parts.query, ""))

def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def is_official_candidate(candidate):
    url = str(candidate.get("source_url") or "").strip()
    try:
        parts = urlsplit(url)
        return (candidate.get("publisher_status") == "official" and parts.scheme == "https"
                and bool(parts.hostname) and len(str(candidate.get("evidence_excerpt") or "").strip()) >= 40
                and bool(str(candidate.get("title_hint") or "").strip()))
    except ValueError:
        return False

def build_public_record(candidate, review):
    """Build a transparent listing without inventing unknown course details."""
    if not is_official_candidate(candidate):
        return None
    source_url = canonical_url(candidate.get("source_url", ""))
    evidence_url = canonical_url(review.get("official_evidence_url", ""))
    excerpt = re.sub(r"\s+", " ", str(review.get("official_evidence_excerpt") or "")).strip()
    if not source_url or evidence_url != source_url or len(excerpt) < 40:
        return None
    title = re.sub(r"\s+", " ", str(candidate.get("title_hint") or "")).strip()
    if len(title) < 5:
        return None
    source_name = re.sub(r"\s+", " ", str(candidate.get("source_name") or "主办方")).strip()
    contexts = [re.sub(r"\s+", " ", str(v)).strip() for v in (candidate.get("date_context") or []) if str(v).strip()][:3]
    context_text = "；".join(contexts)[:900]
    description = (
        "该项目已由运营后台确认来自主办方官方页面。"
        f"官方页面内容摘录：{excerpt[:650]}。"
        + (f"页面中的日期及项目上下文：{context_text}。" if context_text else "")
        + "未在页面摘录中明确的课程日期、费用、申请资格及报名状态，请以主办方原始页面为准。"
    )
    reviewed_at = str(review.get("reviewed_at") or candidate.get("checked_at") or now_iso())
    candidate_id = re.sub(r"[^a-fA-F0-9]", "", str(candidate.get("candidate_id") or ""))[:12]
    if len(candidate_id) != 12:
        return None
    return {
        "id": f"confirmed-masterclass-{candidate_id.lower()}",
        "title": title, "source_name": source_name, "source_url": source_url,
        "publisher_status": "official", "review_status": "verified",
        "publication_status": "published",
        "checked_at": str(candidate.get("checked_at") or reviewed_at),
        "last_verified_at": reviewed_at,
        "evidence": [{"url": evidence_url, "excerpt": excerpt[:2000], "checked_at": reviewed_at}],
        "title_zh": title, "description_zh": description,
        "date_label_zh": "具体日期及报名安排请查看主办方官方公告",
        "focus_zh": "声乐大师班 / 课程信息", "fee_label_zh": "以主办方官方公告为准",
    }

def cloudflare_request(path, token, method="GET", payload=None):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(API + path, data=body, method=method, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/json",
        **({"Content-Type": "application/json"} if body is not None else {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            if "application/json" in response.headers.get("Content-Type", ""):
                return json.loads(raw.decode("utf-8"))
            return raw.decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read(500).decode("utf-8", errors="replace")
        raise RuntimeError(f"Cloudflare KV API returned HTTP {error.code}: {detail}") from None

def list_confirmations(account_id, namespace_id, token):
    cursor, found = None, []
    while True:
        query = {"prefix": PREFIX, "limit": "1000"}
        if cursor:
            query["cursor"] = cursor
        result = cloudflare_request(
            f"/accounts/{account_id}/storage/kv/namespaces/{namespace_id}/keys?{urllib.parse.urlencode(query)}", token
        )
        for item in result.get("result", []):
            key = str(item.get("name") or "")
            if not key.startswith(PREFIX):
                continue
            raw = cloudflare_request(
                f"/accounts/{account_id}/storage/kv/namespaces/{namespace_id}/values/{urllib.parse.quote(key, safe='')}", token
            )
            try:
                value = json.loads(raw) if isinstance(raw, str) else raw
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict) and value.get("status") == "confirmed_for_publication":
                found.append((key, value))
        cursor = (result.get("result_info") or {}).get("cursor")
        if not cursor:
            break
    return found

def save_confirmation(account_id, namespace_id, token, key, review):
    cloudflare_request(
        f"/accounts/{account_id}/storage/kv/namespaces/{namespace_id}/values/{urllib.parse.quote(key, safe='')}?expiration_ttl=31536000",
        token, method="PUT", payload=review,
    )

RECEIPTS_PATH = ROOT / ".github" / "audits" / "confirmed-masterclass-publication-receipts.json"

def main():
    account_id = os.environ.get("CF_ACCOUNT_ID", "")
    token = os.environ.get("CF_WORKERS_DEPLOY_TOKEN", "")
    namespace_id = os.environ.get("KV_NAMESPACE_ID", "")
    if not all((account_id, token, namespace_id)):
        print("Missing Cloudflare account, token or KV namespace ID.", file=sys.stderr)
        return 2

    if "--mark-published" in sys.argv:
        if not RECEIPTS_PATH.exists():
            print("No publication receipts to finalize.")
            return 0
        receipts = load_json(RECEIPTS_PATH).get("items", [])
        for receipt in receipts:
            review = dict(receipt.get("review") or {})
            review.update({
                "status": "published",
                "published_at": now_iso(),
                "published_record_id": str(receipt.get("record_id") or ""),
            })
            save_confirmation(account_id, namespace_id, token, str(receipt["key"]), review)
        RECEIPTS_PATH.unlink(missing_ok=True)
        print(f"Marked {len(receipts)} confirmed masterclass review(s) as published.")
        return 0

    candidates = load_json(CANDIDATES_PATH).get("items", [])
    by_id = {str(item.get("candidate_id")): item for item in candidates}
    published = load_json(PUBLISHED_PATH)
    items = published.get("items", [])
    existing_by_url = {
        canonical_url(item.get("source_url", "")): item
        for item in items if item.get("source_url")
    }
    confirmations = list_confirmations(account_id, namespace_id, token)
    receipts, added, skipped = [], 0, 0

    for key, review in confirmations:
        candidate = by_id.get(str(review.get("candidate_id") or ""))
        if not candidate or not is_official_candidate(candidate):
            skipped += 1
            continue
        url = canonical_url(candidate.get("source_url", ""))
        existing = existing_by_url.get(url)
        if existing:
            record_id = str(existing.get("id") or "")
        else:
            record = build_public_record(candidate, review)
            if not record:
                skipped += 1
                continue
            items.append(record)
            existing_by_url[url] = record
            record_id = record["id"]
            added += 1
        receipts.append({"key": key, "review": review, "record_id": record_id})

    if added:
        published["items"] = items
        published["updated_at"] = now_iso()
        PUBLISHED_PATH.write_text(json.dumps(published, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    RECEIPTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RECEIPTS_PATH.write_text(
        json.dumps({"items": receipts}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"confirmed={len(confirmations)} published_new={added} ready_to_finalize={len(receipts)} skipped={skipped}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
