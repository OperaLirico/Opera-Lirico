#!/usr/bin/env python3
"""Access-traffic watchdog: fails the run when analytics silently stops reporting.

The dashboard once showed "—" for a week because the GraphQL query used the
beacon token as ``siteTag``. Nothing alerted, because an empty result looked
exactly like "no visitors". This script exists so that condition can never
pass unnoticed again.

Exit code 0 = analytics query/health endpoint works; low-traffic freshness warnings are reported as notes.
Exit code 1 = missing/invalid analytics data or an unavailable operations health endpoint.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from scripts.public_site import PUBLIC_BASE
import sys
import urllib.error
import urllib.request
from http.client import HTTPException
from scripts.verified_read import EvidenceGap, verified_read
from datetime import date, datetime, timedelta, timezone

GRAPHQL = "https://api.cloudflare.com/client/v4/graphql"
HEALTH = os.environ.get("OPS_HEALTH_URL", "https://opera-lirico-ops.wl19971007.workers.dev/api/health")
ACCOUNT = os.environ.get("CF_ACCOUNT_ID", "")
TOKEN = os.environ.get("CF_ANALYTICS_API_TOKEN", "")
# The GraphQL siteTag is the Web Analytics site id, not the beacon token.
SITE_TAG = os.environ.get("CF_WEB_ANALYTICS_SITE_TAG", "e6657aea01794d4295506abb40a09e99")

PUBLIC_HOME = PUBLIC_BASE
BEACON = "https://static.cloudflareinsights.com/beacon.min.js"

QUERY = (
    'query { viewer { accounts(filter: { accountTag: "%s" }) { '
    'rumPageloadEventsAdaptiveGroups(limit: 1000, filter: { siteTag: "%s", date_geq: "%s", date_leq: "%s" }) '
    '{ count sum { visits } dimensions { date } } '
    'rolling: rumPageloadEventsAdaptiveGroups(limit: 1, filter: { siteTag: "%s", datetime_geq: "%s", datetime_lt: "%s" }) '
    '{ count } } } }'
)


def analytics_window(now):
    """The daily chart is UTC. The rolling count covers exactly [now - 48 h, now)."""
    end = now.astimezone(timezone.utc).replace(microsecond=0)
    start = end - timedelta(hours=48)
    return tuple(value.isoformat().replace("+00:00", "Z") for value in (start, end))


def rolling_pageviews(account):
    rows = account.get("rolling")
    if not isinstance(rows, list) or len(rows) > 1:
        raise ValueError("缺少最近 48 小时的独立统计")
    if not rows:
        return 0
    count = rows[0].get("count") if isinstance(rows[0], dict) else None
    if type(count) is not int or count < 0:
        raise ValueError("最近 48 小时的浏览数无效")
    return count


def check_instrumentation():
    """Verify the public script and configuration without generating a visitor event."""
    from html.parser import HTMLParser

    class Scripts(HTMLParser):
        def handle_starttag(self, tag, attrs):
            values = dict(attrs)
            if tag == "script" and values.get("src") == BEACON:
                scripts.append(values)

    def download(url):
        req = urllib.request.Request(url, headers={"User-Agent":"OperaLab-AnalyticsHealth/1.0"})
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.read(500000).decode("utf-8", "replace")
    scripts = []
    Scripts().feed(download(PUBLIC_HOME))
    config = Path(__file__).with_name("site-config.js").read_text(encoding="utf-8")
    expected = re.search(r'cloudflareWebAnalyticsToken\s*:\s*"([a-f0-9]{32})"', config)
    if (len(scripts) != 1 or not expected or
            json.loads(scripts[0].get("data-cf-beacon") or "{}").get("token") != expected[1]):
        raise ValueError("首页统计脚本缺失、重复或配置不符")
    script = download(BEACON)
    if len(script) < 500 or script.lstrip().startswith("<"):
        raise ValueError("统计脚本返回异常内容")


def post_json(url: str, payload: dict, headers: dict, timeout: int = 25) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "OperaLiricoWatchdog/1.0", **headers},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def get_json(url: str, timeout: int = 15) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "OperaLiricoWatchdog/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))



def assess_traffic_freshness(
    pageviews_7d: int,
    pageviews_last_48h: int,
    latest_date: date | None,
    today: date,
) -> tuple[list[str], list[str]]:
    """Avoid treating a quiet site or Cloudflare's reporting delay as an outage.

    Report low traffic separately from query failures and missing instrumentation.
    """
    problems: list[str] = []
    notes: list[str] = []

    if pageviews_7d > 0 and pageviews_last_48h == 0:
        message = (
            f"最近 48 小时没有浏览记录，最近一次统计为 "
            f"{latest_date.isoformat() if latest_date else '未知'}"
        )
        if latest_date and latest_date >= today - timedelta(days=2):
            notes.append(message + "，仍在 72 小时容忍窗口内，按低流量/统计延迟观察")
        elif pageviews_7d >= 30:
            notes.append(message + f"，但最近 7 天仍有 {pageviews_7d} 次浏览，不能据此判定埋点中断")
        elif pageviews_7d >= 10:
            notes.append(message + "，流量样本不足，继续观察")
        else:
            notes.append(message + "，样本量过低，需结合后续周期判断")

    return problems, notes


class InvalidWindow(ValueError):
    """Fixed diagnostic safe for the Actions summary."""


def read_window(now, failures, queries):
    """Retry a contradictory empty chart once with explicit UTC boundaries.

    Both requests are read-only GraphQL queries. No beacon, write or newsletter
    operation is eligible. A replacement must pass every check on its own.
    """
    since, until = analytics_window(now)
    end = now.astimezone(timezone.utc).date()
    start = end - timedelta(days=6)
    initial = QUERY % (ACCOUNT, SITE_TAG, start, end, SITE_TAG, since, until)
    alternate = QUERY.replace("date_geq:", "datetime_geq:").replace("date_leq:", "datetime_lt:")
    alternate %= (ACCOUNT, SITE_TAG, f"{start}T00:00:00Z", until, SITE_TAG, since, until)

    def request(query):
        queries.append("datetime" if query == alternate else "date")
        return post_json(GRAPHQL, {"query": query}, {"Authorization": "Bearer " + TOKEN})

    def verify(body):
        if not isinstance(body, dict) or body.get("errors"):
            raise InvalidWindow("Cloudflare GraphQL 返回错误")
        accounts = body["data"]["viewer"]["accounts"]
        if not isinstance(accounts, list) or len(accounts) != 1 or not isinstance(accounts[0], dict):
            raise InvalidWindow("统计账户缺失或范围不唯一")
        recent = rolling_pageviews(accounts[0])
        rows = accounts[0]["rumPageloadEventsAdaptiveGroups"]
        if not isinstance(rows, list) or len(rows) > 7:
            raise InvalidWindow("每日统计分组异常")
        days = {}
        for row in rows:
            stamp = date.fromisoformat(row["dimensions"]["date"])
            views, visits = row["count"], row["sum"]["visits"]
            if stamp in days or not start <= stamp <= end:
                raise InvalidWindow("统计日期重复或超出本次查询范围")
            if any(type(n) is not int or n < 0 for n in (views, visits)):
                raise InvalidWindow("统计值缺失或无效")
            days[stamp] = (views, visits)
        total = sum(v for v, _ in days.values())
        if not total and recent:
            raise EvidenceGap("7 天无数据但 48 小时有浏览，不能确认统计")
        if not total:
            raise InvalidWindow("最近 7 天没有有效浏览记录")
        # Do not let two mutually incompatible responses certify each other.
        overlapping = sum(views for stamp, (views, _) in days.items() if stamp >= end - timedelta(days=2))
        if "EvidenceGap" in failures and not 0 < recent <= overlapping:
            raise InvalidWindow("复核的每日分组与 48 小时计数仍不一致")
        return days, recent

    return verified_read(lambda: request(initial), verify, alternate=lambda: request(alternate),
                         failures=failures)


def main(now=None) -> int:
    problems: list[str] = []
    notes: list[str] = []

    if not TOKEN or not ACCOUNT:
        print("CF_ANALYTICS_API_TOKEN 或 CF_ACCOUNT_ID 缺失，无法运行看门狗。", file=sys.stderr)
        return 1

    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    since, until = analytics_window(now)
    today = now.date()
    start = (today - timedelta(days=6)).isoformat()
    end = today.isoformat()

    failures, queries = [], []
    days = {}
    pv7 = visits7 = latest = last48 = None
    try:
        days, last48 = read_window(now, failures, queries)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, HTTPException) as exc:
        # Keep response bodies and account identifiers out of error summaries.
        problems.append(str(exc) if isinstance(exc, (InvalidWindow, EvidenceGap))
                        else f"统计复核失败（{type(exc).__name__}）")
    else:
        pv7 = sum(count for count, _ in days.values())
        visits7 = sum(visits for _, visits in days.values())
        latest = max(day for day, (count, _) in days.items() if count)
        if failures:
            notes.append("首次读取异常，复查通过" + ("（UTC 时间区间）" if "EvidenceGap" in failures else "（同一查询）"))
        traffic_problems, traffic_notes = assess_traffic_freshness(pv7, last48, latest, today)
        problems.extend(traffic_problems)
        notes.extend(traffic_notes)
    try:
        check_instrumentation()
    except (OSError, ValueError, AttributeError) as exc:
        problems.append("首页访问统计脚本检查失败 " + str(exc)[:140])
    if pv7 and visits7 > pv7:
        notes.append(f"visits({visits7}) 高于 pageviews({pv7})，口径需人工确认")

    try:
        health = get_json(HEALTH)
        if not health.get("ok"):
            problems.append("运营后台 /api/health 未返回 ok")
    except urllib.error.URLError as exc:
        problems.append(f"运营后台健康检查不可达：{exc}")

    state = "异常" if problems else "需观察" if notes else "正常"
    print(
        json.dumps(
            {
                "window": {"start": start, "end": end},
                "rolling_utc": {"since":since, "until":until},
                "state": state,
                "read_trace": failures,
                "queries": queries,
                "days_with_data": len(days),
                "pageviews_7d": pv7,
                "visits_7d": visits7,
                "pageviews_last_48h": last48,
                "latest_date": latest.isoformat() if latest else None,
                "problems": problems,
                "notes": notes,
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write("## 访问统计看门狗\n")
            handle.write(f"- 窗口：{start} → {end}，有效日期 {len(days)} 天\n")
            if failures:
                handle.write(f"- 读取异常　{', '.join(failures)}\n")
            if pv7 is None:
                handle.write("- 统计未通过核验，本轮数值不可用\n")
            else:
                handle.write(f"- 7 天浏览 **{pv7}** / 访问 **{visits7}**，最近 48h 浏览 **{last48}**\n")
            handle.write(f"- 结论：**{state}**\n")
            for item in problems:
                handle.write(f"- ❌ {item}\n")
            for item in notes:
                handle.write(f"- ⚠️ {item}\n")

    if problems:
        for item in problems:
            print("::error::" + item)
        return 1
    print("analytics watchdog:", state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
