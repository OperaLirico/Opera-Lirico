"""Business inputs for the existing private draft upload. No outreach or social API."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from content_engine import generate
from content_engine.market_bench import PANEL, evaluate, feed
from robots_policy import fetch_bytes_with_robots


class PublicText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"style", "script", "template", "svg"}:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in {"style", "script", "template", "svg"}:
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def observe(day, live=False):
    """One public document per day. A challenge or missing signal is never a finding."""
    config = json.loads((PANEL / "watch.json").read_text(encoding="utf-8"))
    row = config[day.toordinal() % len(config)]
    output = dict(name=row["name"], url=row["url"], decision=row["decision"], status="离线未检查")
    if not live:
        return output
    try:
        result = fetch_bytes_with_robots(row["url"], 1200000, timeout=9,
                                         user_agent="OperaLabResearch/1.0 (+https://operalab.art/)")
        if result["status"] != "ok" or "html" not in (result.get("content_type") or "").lower():
            output["status"] = "未核实 · " + result["status"]
            return output
        doc = PublicText()
        doc.feed(result["body"].decode("utf-8", "replace"))
        visible = " ".join(" ".join(doc.parts).split()).lower()
        if len(visible) < 120 or re.search("anubis|verify you are human|just a moment|captcha|checking your browser", visible):
            output["status"] = "受限或无足够正文"
        elif not all(term.lower() in visible for term in row["signals"]):
            output["status"] = "未找到完整基准特征，需对照原页"
        else:
            output["status"] = "本次可见 " + " / ".join(row["signals"])
    except (OSError, ValueError, UnicodeError):
        output["status"] = "请求失败，未核实"
    return output


def host(url):
    p = urlsplit(url)
    return (p.hostname or "").removeprefix("www.") if p.scheme in {"http", "https"} else ""


def institutions():
    entries = {}

    def add(name, url, category, item=None):
        key = host(url)
        if not key or not name:
            return
        org = entries.setdefault(key, dict(id=key, name=name, url=url, categories=set(), history=[]))
        org["categories"].add(category)
        if item:
            details = [item.get("title_zh") or item["title"], item.get("teacher"),
                       item.get("fee_label_zh"), item.get("application_deadline_date") or item.get("application_deadline_at")]
            org["history"].append(" · ".join(str(x) for x in details if x)[:200])

    for category, r in generate.catalogue():
        if r.get("publisher_status") != "official" or r.get("review_status") != "verified":
            continue
        if r.get("publication_status") not in {"published", "archived"}:
            continue
        add(r["source_name"], r["source_url"], category, r)
    for r in feed("conservatori")["items"]:
        if r["number"] < 300:
            add(r["school"], r["url"], "音乐学院")
    for r in feed("conservatori_manual")["items"]:
        add(r["city"] + " · " + host(r["source_url"]), r["source_url"], "剧院与艺术培训")
    for r in feed("masterclass_sources")["sources"]:
        if r.get("publisher_status") == "official":
            add(r["name"], r["url"], "培训主办方")
    for r in feed("italy_official_opportunity_seeds")["sources"]:
        if r.get("source_names"):
            add(r["source_names"][0], r["official_website"], "官方来源")
    output = []
    for key, org in entries.items():
        school = "音乐学院" in org["categories"]
        topic = "各专业报名窗口与考试日期" if school else "各组别截止日期、费用与奖学金"
        history = org.pop("history")
        org.update(category="、".join(sorted(org.pop("categories"))),
                   value=f"核对{topic}，减少重复咨询。现有活动记录 {len(history)} 条。",
                   history="\n".join(history[:5]) or "尚未关联到已核实的活动",
                   contact="https://arte-piano.com/contact/" if key == "arte-piano.com" else "通过官网查找公开联络入口，尚未核实联系人",
                   proposal=f"合作草案 · 试核一份简章中的{topic}，对照官方页面保留原文与日期。先核对一例，再评估更正次数和咨询变化。",
                   mail=("Oggetto — Verifica delle informazioni per studenti di lingua cinese\n\n"
                         f"Gentile team di {org['name']},\n"
                         "OperaLab aiuta studenti e giovani musicisti di lingua cinese a consultare i bandi ufficiali. "
                         "Potreste indicarci la pagina aggiornata con le scadenze per ciascun percorso "
                         "e il canale pubblico per eventuali rettifiche?\nGrazie per la disponibilità.\nOperaLab"))
        output.append(org)
    return sorted(output, key=lambda x: (x["history"].startswith("尚未"), x["name"]))


def active():
    data = {}
    for _, item in generate.records():
        if not item.get("evidence") or not item.get("last_verified_at"):
            continue
        if not host(item["source_url"]) or not item.get("title_zh"):
            continue
        if item["id"] in data:
            raise ValueError("Duplicate opportunity identity")
        data[item["id"]] = item
    return sorted(data.values(), key=lambda i: generate.application_windows(i)[0][0])


def entry(item):
    date = generate.application_windows(item)[0][0]
    detail = "；".join(generate.directions(item)) or generate.format_cutoff(date)
    return f"{item['title_zh']}\n申请截止 {detail}\n{item['source_url']}"


def copy_for(topic, entries):
    if not entries:
        return "本期暂无可核实条目，不发布。"
    return (f"社群｜{topic}\n" + "\n\n".join(entries[:6]) +
            f"\n\n小红书｜{topic}，先查自己的方向\n" + "\n\n".join(entries[:3]) +
            "\n建议保存对应组别的原文，提交前再查名额、材料与时区。\n\n"
            f"抖音｜{topic}\n口播：这期先看这一项。报名时记得分清申请截止和活动日期。"
            "\n字幕与来源\n" + entries[0] + "\n请以官方最新公告为准。")


def promotable(items, today):
    stale = {r["id"] for r in feed("italy_catalog_watch")["records"] if r.get("readable")==0}
    return [r for r in items if r["id"] not in stale or
             date.fromisoformat(r["last_verified_at"][:10]) >= today - timedelta(days=7)]


def drafts(items, today):
    stop = today + timedelta(days=7)
    selected = {
        "本周机会": items,
        "七日截止提醒": [r for r in items if datetime.fromisoformat(generate.application_windows(r)[0][0]).date() < stop],
        "艺术指导与排练钢琴": [r for r in items if "opera_coaching" in r.get("disciplines", [])],
        "合作钢琴": [r for r in items if "collaborative_piano" in r.get("disciplines", [])],
        "院校招聘": [r for r in items if r.get("opportunity_type") == "faculty_recruitment"],
        # Masterclasses have a separate schema without opportunity_type.
        "钢琴比赛与大师班": [r for r in items if "piano" in r.get("disciplines", [])
                       and r.get("opportunity_type") in {None, "music_competition", "vocal_competition"}],
    }
    out = {k:copy_for(k, [entry(r) for r in group]) for k, group in selected.items()}
    school = feed("conservatori_manual")
    institutions_by_number = {r["number"]:r["school"] for r in feed("conservatori")["items"]}
    out["院校专业与招生"] = copy_for("院校专业与招生", [
        f"{r['city']} · {institutions_by_number[r['number']]} · {r['notes'][0]}\n{r['source_url']}" for r in school["items"]
        if r.get("status") == "open" and r.get("notes") and r.get("application_deadline_date","") >= today.isoformat()
    ] + [f"{institutions_by_number[p['number']]} 已开设 · {p['title']}，本页不代表正在报名。\n{p['source_url']}" for p in school["programs"]
         if p.get("number") in institutions_by_number and "collaborative_piano" in p["disciplines"]])
    europe = {r["id"]:r["institution"] for r in feed("europe_institutions")["items"]}
    blocked = {r["id"] for r in feed("italy_catalog_watch")["records"] if r.get("hold") or r.get("needs_confirmation")}
    out["欧洲入学考试报名预告"] = copy_for("欧洲入学考试报名预告", [
        f"{europe[p['institution_id']]} · {p['title']} · {p['intake']}\n"
        f"入学考试报名 {p['application_open_date']} 至 {p['application_deadline_date']}（当地日期）\n{p['source_url']}"
        for p in school["programs"] if p.get("institution_id") in europe
        and p.get("id") not in blocked and p.get("application_open_date","") > today.isoformat() and p.get("application_deadline_date")])
    music = [r for r in feed("vocal_scores")["items"] if r["editionId"].startswith("mutopia-") and
             r.get("score",{}).get("rights_checked_at") and r["score"].get("access_mode") == "external_link"]
    out["乐谱与曲目"] = copy_for("乐谱与曲目", [
        f"{r['composer']} · {r['title']}，先核对版本，再标记歌声进入前的钢琴提示。仅供访问原版。\nhttps://operalab.art/music/{r['editionId']}/"
        for r in sorted(music, key=lambda x:x.get("checked",""), reverse=True)[:3]])
    out["意大利专业术语"] = copy_for("意大利专业术语", [
        f"Maestro collaboratore 常指参与排练与伴奏的钢琴师。核对职责时请看简章中的曲目与考试要求。\n{p['source_url']}"
        for p in school["programs"] if "Maestro collaboratore" in p["title"]][:1])
    return out


def changes():
    try:
        log = subprocess.check_output(["git","log","--since=7 days ago","--first-parent","-4","--format=%h %s",
                                       "--","assets/contact.js","app.js","ops-dashboard/market.mjs",
                                       "content_engine/market.py","edition.js","masterclasses.html"],
                                      text=True, cwd=ROOT, timeout=5)
        return log.strip()[:500]
    except (OSError, subprocess.SubprocessError):
        return ""


def build(live=False):
    items = active()
    now = datetime.now(timezone.utc)
    bench = evaluate()
    quality = bench["quality"]
    monitor = feed("italy_catalog_watch")["records"]
    readable = sum(bool(r.get("readable")) for r in monitor)
    quality["note"] += (f" 需复核 {len(quality['pending'])} 条。"
                        f"官网巡检中能读到原文的记录 {readable}/{len(monitor)}。")
    today = now.astimezone(ZoneInfo("Europe/Rome")).date()
    ready = promotable(items, today)
    return dict(highlights={r["id"]:entry(r) for r in ready}, ids=[r["id"] for r in items], quality=quality, observation=observe(now.date(),live),
                partners=institutions(), revision=changes(), drafts=drafts(ready,today),
                disciplines=Counter(d for r in items for d in r.get("disciplines",["vocal"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    payload = build(live=args.live)
    raw = json.dumps(payload,ensure_ascii=False)
    if len(raw.encode()) > 295000:
        raise ValueError("Snapshot exceeds private dashboard size limit")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(raw,encoding="utf-8")
    print("Market snapshot built from published records; delivery is private.")
