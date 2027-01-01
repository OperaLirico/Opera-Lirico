#!/usr/bin/env python3
"""Rule-based first-pass review for the private content queue (L4 automation).

The review queue is human-first by design. This script adds a narrow, auditable
automation layer in front of it:

* every pending draft is re-checked against machine-verifiable rules
* only drafts that pass *all* rules are approved automatically
* everything else stays ``pending_review`` and is annotated so a human still
  sees it, together with the reason the machine refused to decide
* nothing is ever published to a social network: publishing stays manual

The rules are deliberately conservative. A wrong "pending_review" costs one
click; a wrong "approved" puts an unverified claim in front of readers.
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

if __package__:
    from .generate import catalogue, directions, date_is_current, draft_links, draft_title, eligible, safe_id
else:
    from generate import catalogue, directions, date_is_current, draft_links, draft_title, eligible, safe_id

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("OPS_DASHBOARD_URL", "https://opera-lirico-ops.wl19971007.workers.dev").rstrip("/")
PASSWORD = os.environ.get("OPS_DASHBOARD_PASSWORD", "")
MAX_APPROVALS = int(os.environ.get("AUTO_REVIEW_MAX_APPROVALS", "8"))
MIN_AGE_MINUTES = int(os.environ.get("AUTO_REVIEW_MIN_AGE_MINUTES", "60"))
REVIEWER = "auto-review-v2"

BANNED_CLAIMS = re.compile(
    r"保证|100%|全网最低|最低价|第一品牌|绝对(?:可靠|有效)|国家级|权威认证|包过|速抢|最后机会|稳赚"
)
SHORTENER_HOSTS = {"bit.ly", "t.co", "tinyurl.com", "goo.gl", "ow.ly", "is.gd", "buff.ly", "linktr.ee"}


def request(opener, path, payload=None, method=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    verb = method or ("GET" if payload is None else "POST")
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=verb,
        headers={
            "Accept": "application/json",
            "Origin": BASE,
            "User-Agent": "OperaLiricoAutoReview/1.0",
            **({"Content-Type": "application/json"} if data else {}),
        },
    )
    try:
        with opener.open(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1024).decode("utf-8", errors="replace")
        raise RuntimeError(f"dashboard request failed: HTTP {exc.code}; {detail[:300]}") from None


def official_hosts() -> set[str]:
    """Hosts the project already treats as official sources."""
    hosts: set[str] = set()
    for name in ("sources.json", "masterclass_sources.json", "opportunities.json", "masterclasses.json"):
        path = ROOT / "data" / name
        if not path.exists():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        items = payload.get("items") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            for key in ("source_url", "url", "official_source_url", "official_evidence_url"):
                value = item.get(key)
                if isinstance(value, str) and value.startswith("https://"):
                    host = urlparse(value).hostname
                    if host:
                        hosts.add(host.lower())
    return hosts


def host_matches(host: str, allowed: set[str]) -> bool:
    """True when host is an allowed domain or a subdomain of one."""
    return any(host == candidate or host.endswith("." + candidate) for candidate in allowed)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def judge(draft: dict, allowed_hosts: set[str], approved_captions: set[str]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    title = str(draft.get("title") or "").strip()
    caption = str(draft.get("caption") or "").strip()
    source_url = str(draft.get("source_url") or "").strip()
    category = str(draft.get("category") or "").strip()

    if not title or len(title) > 120:
        reasons.append("标题缺失或超过 120 字")
    if not caption:
        reasons.append("正文为空")
    elif len(caption) < 120:
        reasons.append(f"正文过短（{len(caption)} 字），证据不足以自动通过")
    elif len(caption) > 900:
        reasons.append(f"正文过长（{len(caption)} 字），需要人工删减")

    parsed = urlparse(source_url) if source_url else None
    if not parsed or parsed.scheme != "https" or not parsed.hostname:
        reasons.append("来源链接缺失或不是 HTTPS")
    else:
        host = parsed.hostname.lower()
        if host in SHORTENER_HOSTS or host_matches(host, {"forms.gle", "myoperahub.com", "form.jotform.com"}):
            reasons.append("请使用主办方公告作为来源，报名平台或短链不能作为证据")
        elif not host_matches(host, allowed_hosts):
            reasons.append(f"来源域名不在官方来源清单内：{host}")

    hit = BANNED_CLAIMS.search(caption) or BANNED_CLAIMS.search(title)
    if hit:
        reasons.append(f"出现未经核实的绝对化表述：{hit.group(0)}")

    if not category:
        reasons.append("缺少内容分类")

    first_block = normalize(caption)[:120]
    if first_block and first_block in approved_captions:
        reasons.append("与已通过的内容重复")

    return (not reasons, reasons)


def catalogue_by_id():
    """Require one exact record for this draft. Never trust a shared form host."""
    lookup = {}
    for category, item in catalogue():
        if not item.get("id"):
            continue
        key = safe_id(item["id"])
        lookup[key] = (category, item) if key not in lookup else None
    return lookup


def disposition(draft, lookup, held, allowed_hosts, approved_captions):
    entry = lookup.get(draft["id"])
    if not entry:
        return "pending_review", ["没有唯一对应的项目"]
    category, item = entry
    cutoff = item.get("application_deadline_at") or item.get("application_deadline_date")
    if any(t.get("application_deadline_date") or t.get("application_deadline_at") for t in item.get("tracks", [])):
        cutoff = max(t.get("application_deadline_at") or t.get("application_deadline_date") or cutoff or "" for t in item["tracks"])
    expired = False
    if cutoff and not item.get("deadline_conflict"):
        try:
            moment = datetime.fromisoformat(cutoff.replace("Z", "+00:00"))
            expired = ("T" not in cutoff or moment.tzinfo is not None) and not date_is_current(cutoff)
        except (ValueError, TypeError):
            return "pending_review", ["截止日期格式异常"]
    if (item.get("publication_status") == "archived"
            or item.get("registration_status") in {"closed", "withdrawn", "cancelled"} or expired):
        return "archived", ["报名已结束或项目已归档"]
    if item["id"] in held or not eligible(item, category):
        return "pending_review", ["项目状态或官方材料需要核实"]
    tracks = directions(item)
    if tracks and [line.removeprefix("- 分组截止：") for line in draft.get("caption","").splitlines() if line.startswith("- 分组截止：")] != tracks:
        return "pending_review", ["请核对各组当前截止日期"]
    source, application = draft_links(item)
    if draft.get("source_url") != source or (draft.get("application_url") or "") != application:
        return "pending_review", ["草稿来源或报名入口与当前简章记录不一致"]
    if draft.get("title") != draft_title(item) or draft.get("category") != category:
        return "pending_review", ["草稿标题或类别与当前项目不一致"]
    if application:
        try:
            target = urlparse(application)
            if (target.scheme != "https" or not target.hostname or target.username or target.password
                    or target.port or any(c.isspace() for c in application)):
                raise ValueError()
        except ValueError:
            return "pending_review", ["报名链接格式异常"]
    # A user-edited caption must not introduce unrelated or substituted links.
    links = set(re.findall(r"https?://[^\s]+", str(draft.get("caption") or ""), flags=re.I))
    if links != {url for url in (source, application) if url}:
        return "pending_review", ["草稿中的链接与简章记录不一致"]
    ok, reasons = judge(draft, allowed_hosts, approved_captions)
    return ("approved" if ok else "pending_review"), reasons


def main() -> int:
    if not PASSWORD or len(PASSWORD) < 32:
        print("OPS_DASHBOARD_PASSWORD 缺失或过短，跳过自动审核。", file=sys.stderr)
        return 1

    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    request(opener, "/api/login", {"password": PASSWORD})

    drafts = request(opener, "/api/content/drafts").get("items") or []
    allowed_hosts = official_hosts()
    lookup = catalogue_by_id()
    watch = json.loads((ROOT / "data/italy_catalog_watch.json").read_text(encoding="utf-8"))
    held = {record["id"] for record in watch["records"] if record.get("hold") or record.get("needs_confirmation")}
    approved_captions = {
        normalize(str(item.get("caption") or ""))[:120]
        for item in drafts
        if item.get("status") in {"approved", "published"}
    }

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=MIN_AGE_MINUTES)
    archived = 0
    approved = 0
    escalated = 0
    skipped = 0

    for draft in drafts:
        if draft.get("status") != "pending_review":
            continue
        draft_id = str(draft.get("id") or "")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", draft_id):
            continue

        created_raw = str(draft.get("created_at") or "")
        try:
            created = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
        except ValueError:
            created = None
        if created and created > cutoff:
            skipped += 1  # too fresh: the generator may still be writing this batch
            continue

        status, reasons = disposition(draft, lookup, held, allowed_hosts, approved_captions)
        if status == "approved" and approved >= MAX_APPROVALS:
            status, reasons = "pending_review", [f"本轮自动通过已达上限 {MAX_APPROVALS} 条"]

        review = {
            "reviewer": REVIEWER,
            "auto": True,
            "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "reasons": reasons[:6],
        }
        result = request(
            opener,
            f"/api/content/drafts/{draft_id}",
            {
                "status": status,
                "expected_updated_at": draft.get("updated_at"),
                "review": review,
            },
            method="PATCH",
        )
        if result.get("skipped"):
            skipped += 1
            continue
        if status == "archived":
            archived += 1
            print(f"archived {draft_id}")
        elif status == "approved":
            approved += 1
            approved_captions.add(normalize(str(draft.get("caption") or ""))[:120])
            print(f"approved  {draft_id}  {str(draft.get('title') or '')[:60]}")
        else:
            escalated += 1
            print(f"escalated {draft_id}  {' / '.join(reasons[:3])}")

    print(
        f"\nsummary: approved={approved} escalated={escalated} "
        f"archived={archived} skipped={skipped} total_pending={sum(1 for d in drafts if d.get('status') == 'pending_review')}"
    )
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write("## 自动审核\n")
            handle.write(f"- 自动通过：**{approved}**\n")
            handle.write(f"- 升级人工：**{escalated}**\n")
            handle.write(f"- 已归档 **{archived}**，生成中或已变更 **{skipped}**\n")
            handle.write(f"- 规则版本：`{REVIEWER}`\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
