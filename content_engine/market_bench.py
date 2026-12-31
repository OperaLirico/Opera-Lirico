"""Independent frozen listings and manual rulings. No edits to the live catalogue."""
import csv
from collections import Counter
import json
import re
from pathlib import Path
import subprocess
from urllib.parse import urlsplit
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "docs/rea-research-lab/market"


def rows(kind):
    with (PANEL / f"{kind}-20261231.tsv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def feed(name, revision=None):
    path = f"data/{name}.json"
    raw = subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT) if revision else (ROOT / path).read_bytes()
    return json.loads(raw)


def normalized(url):
    p = urlsplit(url)
    return p.hostname, p.path.rstrip("/"), p.query


def cutoff(t):
    return t.get("application_deadline_at") or t.get("application_deadline_date")


def dates(record):
    return {cutoff(track) or cutoff(record) for track in record.get("tracks") or [{}]} - {None}


def records(revision):
    for name in ("opportunities", "masterclasses"):
        for r in feed(name, revision)["items"]:
            if (r.get("publication_status") in ("published", "archived")
                    and r.get("review_status") == "verified" and r.get("publisher_status") == "official"):
                yield r
    for school in feed("conservatori_manual", revision)["items"]:
        # Parse a prior inline deadline without reading the answer from the review.
        r = dict(school, id=f"school:{school['number']}", title_zh=" ".join(school.get("notes", [])))
        if not cutoff(r):
            match = re.search(r"截止日期为\s*(\d{4}) 年 (\d+) 月 (\d+) 日", r["title_zh"])
            if match:
                r["application_deadline_date"] = datetime(*map(int, match.groups())).date().isoformat()
        yield r


def evaluate(revision=None):
    panel = rows("panel")
    inventory = list(records(revision))
    result = []
    for case in rows("review"):
        expected = set(filter(None, case["cutoffs"].split(",")))
        labels = set(filter(None, case["disciplines"].split(",")))
        matches = []
        for r in inventory:
            sources = [r.get(k) for k in ("source_url", "application_url", "announcement_url")]
            if normalized(case["official"]) not in [normalized(u) for u in sources if u]:
                continue
            # Do not let a previous year on a recycled official URL score a hit.
            if expected and dates(r) and not ({v[:4] for v in expected} & {v[:4] for v in dates(r)}):
                continue
            matches.append(r)
        item = matches[0] if len(matches) == 1 else {}
        result.append(dict(case=case["case"], group=case["group"], ids=[x["id"] for x in matches],
                           dates=dates(item) == expected if item and expected else None,
                           labels=set(item.get("disciplines", ["vocal"])) == labels if item and labels else None,
                           source=case["official"], ruling=case["ruling"]))
    target = [x for x in result if x["group"] == "target"]
    found = [x for x in target if x["ids"]]
    missing = [x["case"] for x in target if not x["ids"]]
    def score(key):
        known = [r[key] for r in found if r[key] is not None]
        return [sum(known), len(known)]
    controls = [x for x in result if x["group"] in ("closed","course")]
    wrong = {r["id"] for r in inventory if r.get("publication_status") == "published" and
             not r.get("deadline_conflict") and r.get("registration_status") not in
             ("closed","withdrawn","preview","cancelled") and any(d[:10] >= "2026-12-31" for d in dates(r))}
    valid = sum(not wrong.intersection(x["ids"]) for x in controls)
    scored = [x for x in found if x["dates"] is not None and x["labels"] is not None]
    quality = dict(panel=len(panel), coverage=[len(found), len(target)], dates=score("dates"), labels=score("labels"),
                   fields=[sum(x["dates"] and x["labels"] for x in scored),len(scored)],
                   negatives=[valid,len(controls)], pending=[x["case"] for x in result if x["group"]=="hold"],
                   duplicates=sum(max(0,len(r["ids"])-1) for r in target),
                   missing="、".join(missing), discovery_hours=None, chinese_review=None,
                   note="按官方网址和届次核对历史收录，未核定样本不计分。延迟与中文盲评待采集。")
    checked = {r["case"]:r for r in result}
    # Keep every unscreened listing in the inventory without assigning a false miss.
    inventory_rows = [dict(case=x["case"], group=checked.get(x["case"],{}).get("group","unscored"),
                           provider=x["provider"], url=x["url"]) for x in panel]
    return dict(quality=quality, inventory=inventory_rows, by_provider=Counter(x["provider"] for x in panel),
                by_type=Counter(x["type"] for x in panel), results=result)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision")
    print(json.dumps(evaluate(parser.parse_args().revision), ensure_ascii=False, indent=2))
