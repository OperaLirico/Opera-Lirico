"""Read-only score gates. Discovery writes only the internal repertoire audit."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit

from research.learning_segments import validate
from robots_policy import fetch_bytes_with_robots

ROOT = Path(__file__).resolve().parent
AUDIT = ROOT / ".github/audits/vocal-score-harvest.json"
MUTOPIA = "https://www.mutopiaproject.org/cgibin/"
BASE = "https://operalirico.github.io/Opera-Lirico/"


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(items, data):
    require(data["version"] == 1, "Unknown study format")
    files, hashes, studies, volumes = {}, set(), {}, set()
    for item in items:
        s = item["score"]
        scope = item["title"]
        require(s["source_url"].startswith("https://") and s["attribution"] and
                s["rights_checked_at"] and s["rights_basis"], scope)
        path = item.get("downloadUrl")
        if not path:
            require(not item.get("studyId") and not item.get("volume"), scope)
            continue
        require(re.fullmatch(r"data/scores/[a-z0-9-]+\.pdf", path) and
                s["file_url"] == BASE + path and s["rights_status"] == "public_domain_verified"
                and s["territories"] and s["format"] == "pdf", scope + " rights")
        sha = digest(path)
        require(sha == item["scoreSha256"] and sha not in hashes and item["scorePages"] > 0,
                scope + " changed or duplicate PDF")
        files[path] = item
        hashes.add(sha)
        if item.get("studyId"):
            require(item["studyId"] not in studies, scope + " duplicate edition")
            studies[item["studyId"]] = item
        if "volume" in item:
            v = item["volume"]
            book = data["volumes"][v["id"]]
            require(book["access"] == "link_only" and s["source_url"] == book["source"]
                    and book["publisher"] == s["publisher"] and v["excerptSha256"] == sha
                    and book["work"] == item["work"].split(" · ")[0]
                    and book["composer"] == item["composer"].split(" · ")[0]
                    and v["sourcePages"] and v["roles"] and v["scene"] and v["act"] > 0, scope + " volume")
            for span in (v["sourcePages"], v["printedPages"]):
                if span is not None:
                    start, end = span
                    require(start > 0 and end - start + 1 == item["scorePages"], scope + " page span")
            volumes.add(v["id"])
    require(volumes == set(data["volumes"]), "Unlinked volumes")
    for path, issue in data.get("editionQuestions", {}).items():
        require(path in files and files[path]["scoreSha256"] == issue["sha256"]
                and issue["source"] == files[path]["score"]["source_url"] and issue["question"],
                "Unresolved question refers to another edition")
    library = load("data/vocal_scores.json")["items"]
    for item in items:
        if not item.get("editionId"):
            continue
        require(item["editionId"] == item.get("studyId") and
                re.fullmatch(r"[a-f0-9]{64}", item.get("sourceSha256", "")), "Missing source pin")
        # A local rendition may outlive a temporarily unavailable external link.
        # If both records exist they must refer to the very same edition.
        for edition in library:
            if edition["editionId"] == item["editionId"]:
                require(all(edition[k] == item[k] for k in ("title", "scorePages", "scoreType"))
                        and edition["composer"] == item["composer"].split(" · ")[0]
                        and edition["scoreSha256"] == item["sourceSha256"]
                        and edition["score"]["source_url"] == item["score"]["source_url"],
                        "Library edition changed")
    for edition in library:
        for item in items:
            v = item.get("volume")
            if not v or v["id"] != edition["editionId"]:
                continue
            # A temporarily held score can disappear. A replacement must never inherit its page numbers.
            require(edition["scoreType"] == "opera" and edition["scoreSha256"] == v["volumeSha256"]
                    and edition["score"]["source_url"] == item["score"]["source_url"]
                    and edition["title"] == data["volumes"][v["id"]]["work"]
                    and v["sourcePages"][-1] <= edition["scorePages"], "Volume mismatch")
    for term in data["terms"].values():
        require(all(term.get(k) for k in ("original", "lang", "category", "zh", "explanation", "ambiguity"))
                and data["references"].get(term["reference"], "").startswith("https://"), "Unverified term")
    images = set()
    for e in data["editions"]:
        item = studies.pop(e["id"], None)
        require(item and files.get(e["file"]) == item and item["title"] == e["title"]
                and item["scoreSha256"] == e["sha256"] and e["credit"] == item["score"]["attribution"]
                and item["score"]["source_url"] == e["source"] and item["scorePages"] == len(e["pages"]),
                e["id"] + " edition mismatch")
        rights = e["rights"]
        require(all(rights.get(k) for k in ("composition", "edition", "arrangement", "lyrics",
                                            "translation", "digital", "checked"))
                and rights["territories"] == item["score"]["territories"], "Incomplete rights")
        for p, page in enumerate(e["pages"], 1):
            path = f'data/study/{Path(e["file"]).stem}-{p}.png'
            require(path == page["image"] and digest(path) == page["sha256"], path)
            images.add(ROOT / path)
        seen = set()
        for mark in e["terms"]:
            p, x, y = mark["at"]
            require(mark["term"] in data["terms"] and mark["part"] and (p, x, y) not in seen
                    and 1 <= p <= len(e["pages"]) and 0 <= x < 1000 and 0 <= y < 1000, "Invalid marker")
            seen.add((p, x, y))
        if e["phrases"]:
            sections = {}
            for row in validate(e["phrases"], pages=len(e["pages"])):
                require(row["role"] in e["roles"] and row["literal"] and row["note"]
                        and type(row["verse"]) is int and row["verse"] >= 1
                        and sections.setdefault(row["verse"], row.get("section")) == row.get("section")
                        and (not row.get("ipa") or row.get("ipaEvidence")),
                        "Unreviewed phrase or IPA")
    require(not studies and images == set((ROOT / "data/study").glob("*.png")), "Orphan study assets")


def review_hash(e, index):
    used = {m["term"] for m in e["terms"]}
    content = [{k: v for k, v in e.items() if k != "review"},
               {k: index["terms"][k] for k in used}, index["references"]]
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def release(index):
    """Emit original pages by default. Scope an independent review to exact content."""
    def select(record, fields):
        return {k: record[k] for k in fields if k in record}

    result = {"version": index["version"], "editions": []}
    approved = set()
    for e in index["editions"]:
        decision = e.get("review", {})
        # Public projections are allowlisted at every level, including the original pages.
        page_set = select(e, ("id", "title", "source", "file", "sha256", "credit"))
        page_set.update(pages=[select(p, ("image", "sha256")) for p in e["pages"]],
                        terms=[], phrases=[], intro="", roles=[])
        if decision.get("result") == "PASS":
            require(not e.get("questions") and e["file"] not in index.get("editionQuestions", {}),
                    "Resolve the edition questions before approval")
            require(decision.get("evidence") and decision.get("reviewer") and
                    decision.get("sha256") == review_hash(e, index), "Stale or incomplete independent review")
            approved.update(m["term"] for m in e["terms"])
            page_set.update(roles=e["roles"], intro=e["intro"],
                            terms=[select(m, ("term", "at", "part", "context")) for m in e["terms"]],
                            phrases=[select(r, ("source", "translation", "literal", "verse", "section", "role",
                                                "at", "ipa", "note", "repeatAt")) for r in e["phrases"]])
        result["editions"].append(page_set)
    result["terms"] = {k: select(v, ("original", "lang", "category", "zh", "explanation",
                                    "ambiguity", "reference"))
                       for k, v in index["terms"].items() if k in approved}
    references = {v["reference"] for v in result["terms"].values()}
    result["references"] = {k: v for k, v in index["references"].items() if k in references}
    return result


def positions(path):
    """Match text bounding boxes in local, rights-cleared PDFs. No network or OCR guesses."""
    result = subprocess.run(["pdftotext", "-bbox", str(ROOT / path), "-"],
                            capture_output=True, timeout=15, check=True)
    words = []
    for p, block in enumerate(result.stdout.decode().split("<page ")[1:], 1):
        width, height = map(float, re.match(r'width="([\d.]+)" height="([\d.]+)"', block).groups())
        for x, y, token in re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" [^>]+>(.*?)</word>', block):
            words.append((p, round(float(x)*1000/width), round(float(y)*1000/height), unescape(token)))
    return words


def lyric_fragment(text):
    """Compare a printed syllable without editorial punctuation or soft hyphens."""
    return "".join(c for c in text.casefold() if c.isalpha())


def term_candidates(items, draft, previous, limit=30):
    """Cache only review hints. Never create an edition or approve a translation here."""
    # One-letter dynamics are often OCR garbage or lyrics. Prefer the longest
    # complete phrase on a single line, e.g. 'cresc. poco a poco' before 'cresc.'.
    vocabulary = {k: t["original"].split() for k, t in draft["terms"].items()
                  if len(lyric_fragment(t["original"])) >= 3}
    ordered = sorted(vocabulary.items(), key=lambda pair: -len(pair[1]))
    version = hashlib.sha256(json.dumps(ordered, ensure_ascii=False).encode()).hexdigest()
    cache = previous.get("termCandidates", {})
    old = cache.get("files", {}) if cache.get("vocabulary") == version else {}
    files = {}
    deadline = time.monotonic() + 15
    for item in items:
        path = item.get("downloadUrl")
        if not path or item.get("studyId"):
            continue
        sha = item["scoreSha256"]
        record = {"sha256": sha}
        files[path] = record
        found = old.get(path, {})
        if found.get("sha256") == sha and found.get("status") in ("suggested", "no_match", "no_text"):
            files[path] = found
            continue
        if limit <= 0 or time.monotonic() >= deadline:
            record.update(status="queued")
            continue
        limit -= 1
        try:
            words = positions(path)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            record.update(status="error", reason=type(error).__name__)
            continue
        matches = []
        skip = 0
        for i, (page, x, y, token) in enumerate(words):
            if i < skip or page > item["scorePages"] or not (0 <= x < 1000 and 0 <= y < 1000):
                continue
            for term, tokens in ordered:
                if token != tokens[0]:
                    continue
                span = words[i:i+len(tokens)]
                if ([w[3] for w in span] == tokens and
                        all(p == page and abs(v-y) <= 6 and u >= x for p, u, v, _ in span)):
                    matches.append([term, page, x, y])
                    skip = i + len(tokens)
                    break
        if matches:
            record.update(status="suggested", count=len(matches), sample=matches[:3])
        else:
            record.update(status="no_match" if words else "no_text")
    return {"vocabulary": version, "files": files}


def check_positions(index):
    counts = {}
    for e in index["editions"]:
        words = positions(e["file"])
        for mark in e["terms"]:
            original = index["terms"][mark["term"]]["original"].split()
            p, x, y = mark["at"]
            matches = [i for i, (q, u, v, token) in enumerate(words) if q == p and
                       abs(u-x) <= 2 and abs(v-y) <= 2 and token == original[0]]
            require(any([w[3] for w in words[i:i+len(original)]] == original for i in matches),
                    f'{e["id"]} term {mark}')
        for row in e["phrases"]:
            source = lyric_fragment(row["source"])
            offset = 0
            repeats = row.get("repeatAt", [])
            require(all(type(i) is int and 1 < i <= len(row["at"]) for i in repeats)
                    and repeats == sorted(set(repeats)), "Invalid repeat anchor")
            for number, (p, x, y) in enumerate(row["at"], 1):
                if number in repeats:
                    offset = 0
                fragments = [lyric_fragment(token) for q, u, v, token in words
                             if p == q and abs(u-x) <= 2 and abs(v-y) <= 2]
                # The initial anchor starts the printed phrase. Subsequent syllables
                # must be further along, including when a phrase crosses systems.
                hits = [(source.find(f, offset), len(f)) for f in fragments if f]
                hit = min(((i, length) for i, length in hits if i >= 0 and (offset or i == 0)), default=None)
                require(hit is not None, f'{e["id"]} lyric {p} {x} {y}')
                offset = hit[0] + hit[1]
        counts[e["id"]] = dict(terms=len(e["terms"]), lyrics=sum(len(r["at"]) for r in e["phrases"]))
    return counts


def links(index):
    """Fixed origin and identifier grammar. Check the five linked study sources, not their PDFs."""
    results = {}
    for entry in list(index["editions"]) + list(index["volumes"].values()):
        source = entry["source"]
        try:
            if source.startswith(MUTOPIA) and re.fullmatch(r"piece-info[.]cgi[?]id=\d+", source[len(MUTOPIA):]):
                text = fetch(source)
                title = re.split(r", (?:D |Op[.] )", entry["title"])[0]
                require("Public Domain" in text and title in text and
                        "-"+source.split("=")[-1] in text, "Licence or title changed")
            elif re.fullmatch(r"https://archive[.]org/details/[a-zA-Z0-9_-]+", source):
                meta = json.loads(fetch(source.replace("/details/", "/metadata/")))["metadata"]
                require(entry["work"].casefold() in meta["title"].casefold() and
                        str(entry["catalogueExtent"])+" p." in str(meta["description"]) and
                        "vocal score" in str(meta["description"]).lower(), "Volume mismatch")
            else:
                raise ValueError("No approved adapter")
            results[source] = "matched"
        except (ValueError, KeyError, TypeError, OSError) as exc:
            results[source] = str(exc)[:80]
    return results


def inventory(items, index, editions=()):
    # Compare identities, never differences in cumulative totals. Keep editions separate from works.
    keys = {"works": [], "pdfWorks": [], "scores": [], "volumes": [],
            "terms": [], "lyrics": [], "sourceHosts": []}
    by_id = {e["id"]: e for e in index["editions"]}
    for item in items:
        key = item["composer"].split(" · ")[0] + " / " + item["title"]
        keys["works"].append(key)
        keys["sourceHosts"].append(urlsplit(item["score"]["source_url"]).hostname)
        if item.get("downloadUrl"):
            keys["pdfWorks"].append(key)
            keys["scores"].append(item.get("sourceSha256", item["scoreSha256"]))
        e = by_id.get(item.get("studyId"))
        if e:
            for field, attr in (("lyrics", "phrases"), ("terms", "terms")):
                if e[attr]:
                    keys[field].append(key)
    for edition in editions:
        keys["scores"].append(edition["scoreSha256"])
        keys["sourceHosts"].append(urlsplit(edition["score"]["source_url"]).hostname)
        if edition["scoreType"] == "opera":
            keys["volumes"].append(edition["editionId"])
        elif not edition.get("archiveSource"):
            keys["works"].append(edition["composer"] + " / " + edition["title"])
    return {k: sorted(set(values)) for k, values in keys.items()}


def additions(current, previous):
    return {k: len(set(v) - set(previous[k])) if k in previous else None for k, v in current.items()}


def fetch(url):
    response = fetch_bytes_with_robots(url, max_bytes=450_000, timeout=12)
    require(response["status"] == "ok" and response["final_url"] == url, response["status"])
    return response["body"].decode("utf-8")


def daily_state(items, public, draft, editions, previous):
    current = inventory(items, public, editions)
    staged = inventory(items, draft)
    old = previous.get("inventory", {})
    # Keep one small, stable set of identities. Avoid duplicating entire source or title lists.
    identifiers = {k: sorted(hashlib.sha256(v.encode()).hexdigest()[:20] for v in values)
                   for k, values in current.items()}
    active = {e["editionId"] for e in editions}
    shared = {t["editionId"] for t in items if t.get("editionId")} & active
    return dict(inventory=identifiers, additions=additions(identifiers, old),
                libraryOnly=len(editions)-len(shared), localAndLibrary=sorted(shared),
                totals={k: len(v) for k, v in current.items()},
                draftTerms=len(draft["terms"]), draftCoverage={k: len(staged[k]) for k in ("terms", "lyrics")},
                curatedCoverage={k: [len(staged[k] if k == "pdfWorks" else current[k]), len(items)]
                                 for k in ("pdfWorks", "terms", "lyrics")},
                holds=[dict(id=e["id"], reviewHash=review_hash(e, draft)) for e in draft["editions"]
                       if e.get("review", {}).get("result") != "PASS"],
                inactiveVolumes=[key for key in draft["volumes"] if key not in active],
                linkOnly=[t["title"] for t in items if not t.get("downloadUrl")],
                needsStudy=[t["title"] for t in items if t.get("downloadUrl") and not t.get("studyId")])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--daily", action="store_true", help="attach metrics to the existing harvest, once per run")
    parser.add_argument("--positions", action="store_true", help="require Poppler pdftotext")
    parser.add_argument("--export", action="store_true", help="regenerate the public, reviewed subset")
    parser.add_argument("--links", action="store_true", help="check study sources online")
    args = parser.parse_args()
    items = load("data/repertoire.json")["items"]
    index = load(".github/study/annotations.json")
    verify(items, index)
    anchors = check_positions(index) if args.export or args.positions or shutil.which("pdftotext") else None
    public = release(index)
    if args.export:
        (ROOT / "data/study/index.json").write_text(json.dumps(public, ensure_ascii=False, indent=2)+"\n",
                                                   encoding="utf-8")
    require(public == load("data/study/index.json"), "Regenerate and review public index with --export")
    audit = load(AUDIT)
    previous = audit.get("study", {})
    report = daily_state(items, public, index, load("data/vocal_scores.json")["items"], previous)
    report.update(run=audit["run"], anchors=anchors)
    if args.daily or args.links:
        sources = {i["source"] for i in [*index["editions"], *index["volumes"].values()]}
        cached = previous.get("links")
        if (previous.get("run") != audit["run"] or args.links or set(cached or {}) != sources
                or previous.get("inventory") != report["inventory"]):
            cached = None
        report["links"] = cached or links(index)
        unavailable = sum(v != "matched" for v in report["links"].values())
        if args.links:
            require(not unavailable, "Review source mismatch")
        if unavailable:
            print(f"::warning::{unavailable} study source(s) need review")
    if args.daily:
        from collect_vocal_scores import save
        require(audit["run"] == datetime.now(timezone.utc).date().isoformat(), "Stale harvest")
        report["termCandidates"] = term_candidates(items, index, previous)
        report["editionQuestions"] = sorted(index.get("editionQuestions", {}))
        statuses = [v["status"] for v in report["termCandidates"]["files"].values()]
        if "error" in statuses:
            print(f"::warning::{statuses.count('error')} term extraction failure(s) need review")
        if previous.get("run") == audit["run"] and previous.get("inventory") == report["inventory"]:
            report["additions"] = previous["additions"]
        audit["study"] = report
        save(AUDIT, audit)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
                print("### 读谱校验", report["run"], file=out)
                for key, label in (("pdfWorks", "本站 PDF"), ("terms", "中文术语"), ("lyrics", "中文歌词")):
                    n, total = report["curatedCoverage"][key]
                    print(f"- {label}　{n}/{total}", file=out)
                print(f"- 待复核版本　{len(report['holds'])}，来源异常　{unavailable}", file=out)
                print(f"- 馆藏与本站重合　{len(report['localAndLibrary'])}，仅馆藏　{report['libraryOnly']}", file=out)
                print(f"- 有术语候选　{statuses.count('suggested')}，无文字　{statuses.count('no_text')}，"
                      f"排队　{statuses.count('queued')}，失败　{statuses.count('error')}，"
                      f"版本疑点　{len(report['editionQuestions'])}", file=out)
    print(json.dumps({k:v for k,v in report.items() if k != "inventory"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
