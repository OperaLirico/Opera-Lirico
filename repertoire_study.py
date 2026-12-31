"""Read-only score gates. Discovery writes only the internal repertoire audit."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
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
        if e.get("originalOnly") or e.get("volume") or item.get("volume"):
            volume = item.get("volume", {})
            require(e.get("originalOnly") is True and e.get("volume") in data["volumes"]
                    and volume.get("id") == e["volume"] and e["roles"] == volume["roles"]
                    and not (e["terms"] or e["phrases"] or e["intro"] or e.get("review")),
                    "Facsimile must be a linked, original-only edition")
        if "textRoles" in item:
            names = item["textRoles"]
            lines = item["text"].splitlines()
            require(item["textSource"].startswith("https://") and len(set(names)) == len(names) >= 2
                    and lines[0] in names and set(lines).issuperset(names)
                    and all(line.strip() and (line not in names or
                            (i+1 < len(lines) and lines[i+1] not in names)) for i,line in enumerate(lines)),
                    "Missing text, role headings or dialogue provenance")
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
            occupied = set()
            for row in validate(e["phrases"], pages=len(e["pages"])):
                require(row["role"] in e["roles"] and row["literal"] and row["note"]
                        and type(row["verse"]) is int and row["verse"] >= 1
                        and sections.setdefault(row["verse"], row.get("section")) == row.get("section")
                        and (not row.get("ipa") or row.get("ipaEvidence")),
                        "Unreviewed phrase or IPA")
                # A position is unique within one singer's line and verse.
                # Reprises and simultaneous ensemble parts can share the page.
                for anchor in row["at"]:
                    key = (row["role"], row["verse"], *anchor)
                    require(key not in occupied, f"{e['id']} overlapping lyric anchors")
                    occupied.add(key)
    require(not studies and images == set((ROOT / "data/study").glob("*.png")), "Orphan study assets")


def review_hash(e, index):
    used = {m["term"] for m in e["terms"]}
    content = [{k: v for k, v in e.items() if k != "review"},
               {k: index["terms"][k] for k in used}, index["references"]]
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def published_handout(page_set):
    """Reposition the already published Millard handout. Never read a draft or issue a review."""
    path = "study/lagrima/index.html"
    require(page_set["sha256"] == "953e5c0d83b4977175401c4193267a2990ce1cdde6af07a9d72c668031659f73"
            and digest(path) == "beaddb08915f832dba968d303ce6fd302db45b59caf8d22bab55a4a16e38bfd8",
            "Recheck the printed page against the published handout")
    article = (ROOT/path).read_text(encoding="utf-8")
    anchors = {"tempo":[[1,304,277]], "soft":[[1,315,324]], "grow":[[1,670,450]],
               "ease":[[1,250,564]], "tear":[[1,218,693]], "eyes":[[1,642,696],[2,217,178]]}
    pairs = re.findall(r'data-cue="([a-z]+)">(?:<small>[^<]+</small>)?<i lang="it">([^<]+)</i>([^<]+)</button>', article)
    require([k for k,_,_ in pairs] == list(anchors), "Handout cues changed")
    return [dict(layer="lyrics" if key in ("tear","eyes") else "terms",
                 source=source, translation=zh.strip(), at=anchors[key]) for key,source,zh in pairs]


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
        elif e["id"] == "loc-2023821331-millard":
            page_set["handout"] = published_handout(page_set)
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


def long_terms(vocabulary, words, pages):
    """The original longest-phrase matcher, kept as the control."""
    matches = []
    skip = 0
    for i, (page, x, y, token) in enumerate(words):
        if i < skip or page > pages or not (0 <= x < 1000 and 0 <= y < 1000):
            continue
        for term, tokens in vocabulary:
            if token != tokens[0]:
                continue
            span = words[i:i+len(tokens)]
            if ([w[3] for w in span] == tokens and
                    all(p == page and abs(v-y) <= 6 and u >= x for p, u, v, _ in span)):
                matches.append([term, page, x, y])
                skip = i + len(tokens)
                break
    return matches


def vocabulary(terms):
    words = [(k, t["original"].split()) for k, t in terms.items()
             if len(lyric_fragment(t["original"])) >= 3]
    short = {t["original"]: k for k, t in terms.items()
             if t["category"] == "力度" and re.fullmatch(r"[fpm]{1,2}", t["original"])}
    return sorted(words, key=lambda pair: -len(pair[1])), short


MUSIC_FONT = re.compile(r"(?:[A-Z]{6}\+)?(?:Emmentaler-\d+|feta-alphabet\d+)")


def music_glyphs(path):
    """Second extraction from the same PDF. Do not follow links or save images."""
    # Scans often contain an invisible OCR font. Avoid decoding page images
    # when the document cannot possibly contain any supported music glyphs.
    fonts = subprocess.run(["pdffonts", str(ROOT / path)], capture_output=True,
                           timeout=4, check=True).stdout.decode(errors="replace")
    if not any(MUSIC_FONT.fullmatch(line.split()[0]) for line in fonts.splitlines() if line.strip()):
        return []
    result = subprocess.run(["pdftohtml", "-xml", "-i", "-stdout", str(ROOT / path)],
                            capture_output=True, timeout=5, check=True)
    # Poppler can emit non-XML control characters for music glyphs. Read only
    # its numeric layout attributes, allowlisted font names and literal symbols.
    doc = result.stdout.decode("utf-8")
    fonts = {number for number, family in re.findall(
        r'<fontspec id="(\d+)" [^>]*family="([^"]+)"', doc)
        if MUSIC_FONT.fullmatch(family)}
    glyphs = []
    for block in doc.split("<page ")[1:]:
        header = re.match(r'number="(\d+)" [^>]*height="(\d+)" width="(\d+)"', block)
        require(header, "Unsupported music font geometry")
        page, height, width = map(int, header.groups())
        require(height and width, "Invalid PDF page geometry")
        for y, x, font, token in re.findall(
                r'<text top="(\d+)" left="(\d+)" [^>]*font="(\d+)">([fpm]{1,2})</text>', block):
            if font in fonts:
                glyphs.append((page, round(int(x)*1000/width), round(int(y)*1000/height), token))
    return glyphs


def dynamics(words, glyphs, short, pages):
    """Keep the text anchor only when the music font independently locates it."""
    hits, collisions = [], []
    for p, x, y, token in words:
        if token not in short or not (1 <= p <= pages and 0 <= x < 1000 and 0 <= y < 1000):
            continue
        # The two Poppler tools use different vertical font metrics.
        if sum(q == p and t == token and abs(u-x) <= 2 and abs(v-y) <= 20
               for q, u, v, t in glyphs) != 1:
            continue
        row = [short[token], p, x, y]
        if sum(q == p and abs(u-x) <= 2 and abs(v-y) <= 2 for q, u, v, _ in words) != 1:
            collisions.append(row)
        else:
            hits.append(row)
    return hits, collisions


def scan_tokens(e):
    """Keep transcribed starts tied to the actual facsimile. Never count them as OCR hits."""
    data = e["scanAnchors"]
    require(data["method"] == "visual" and digest(e["file"]) == e["sha256"]
            and len(data["sourcePages"]) == len(e["pages"]) and
            all(digest(p["image"]) == p["sha256"] for p in e["pages"]), "Scan edition changed")
    numbers = data["sourcePages"]
    require(all(type(i) is int and i > 0 for i in numbers) and numbers == sorted(set(numbers)),
            "Unordered scan pages")
    tokens = data["tokens"]
    points = set()
    for p,x,y,token in tokens:
        require(all(type(n) is int for n in (p,x,y)) and 1 <= p <= len(numbers)
                and 0 <= x < 1000 and 0 <= y < 1000 and (p,x,y) not in points
                and isinstance(token,str) and token.strip(), "Invalid scan reference")
        points.add((p,x,y))
    expected = [tuple(m["at"]) for m in e["terms"]] + [tuple(a) for r in e["phrases"] for a in r["at"]]
    require(points and len(points) == len(expected) and points == set(expected), "Scan marker drift")
    return tokens


def term_trial(draft):
    """Compare on pinned reading editions. Only the internal hint cache can opt in."""
    from research.paired import compare
    ordered, short = vocabulary(draft["terms"])
    samples, differences, scans = [], [], []
    for e in draft["editions"]:
        if e.get("originalOnly"):
            require(not (e["phrases"] or e["terms"]), "Cannot exclude annotated reference")
            continue
        split = "dev" if e["id"] in {"mutopia-1001", "mutopia-1037", "mutopia-2247"} else "acceptance"
        require(digest(e["file"]) == e["sha256"], "Reference edition changed")
        words = positions(e["file"])
        if "scanAnchors" in e:
            require(not words and scan_tokens(e), "Use PDF text when present")
            scans.append(dict(edition=e["id"], textHits=0, visualTerms=len(e["terms"]),
                              status="pending_review"))
            continue
        pages = len(e["pages"])
        control = long_terms(ordered, words, pages)
        hints, collisions = dynamics(words, music_glyphs(e["file"]), short, pages)
        old = set(map(tuple, control))
        new = old | set(map(tuple, hints))
        labels = {(m["term"], *m["at"]) for m in e["terms"]}
        samples.append((e["sha256"], split, labels, old, new))
        if new != labels or collisions:
            differences.append(dict(edition=e["id"], extra=sorted(new-labels),
                                    missed=sorted(labels-new), ambiguous=collisions))
    result = compare(samples)
    result.update(differences=differences, scans=scans, method="music-font-v1",
                  reference=digest(".github/study/annotations.json"))
    return result


def evaluate_hints(items, draft, previous):
    """Run the experiment before enabling the extra internal matcher. Fail closed."""
    try:
        trial = term_trial(draft)
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError) as error:
        trial = dict(decision="BLOCKED", reason=type(error).__name__)
    hints = term_candidates(items, draft, previous, enable_short=trial["decision"] == "PASS")
    return trial, hints


def term_candidates(items, draft, previous, limit=30, *, enable_short=False):
    """Never use an experimental method before its reference comparison passes."""
    ordered, short = vocabulary(draft["terms"])
    version = hashlib.sha256(json.dumps([ordered, short if enable_short else {}, "music-font-v1"],
                                        ensure_ascii=False).encode()).hexdigest()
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
        if not found.get("fallback") and found.get("sha256") == sha and found.get("status") in ("suggested", "no_match", "no_text"):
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
        matches = long_terms(ordered, words, item["scorePages"])
        if enable_short and any(token in short for _, _, _, token in words):
            try:
                extra, collisions = dynamics(words, music_glyphs(path), short, item["scorePages"])
                if extra:
                    record.update(dynamics=len(extra), dynamicsSample=extra[:3])
                if collisions:
                    record.update(ambiguous=len(collisions))
                matches.extend(extra)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                record.update(fallback=type(error).__name__)
        if matches:
            record.update(status="suggested", count=len(matches), sample=matches[:3])
        else:
            record.update(status="no_match" if words else "no_text")
    return {"vocabulary": version, "files": files}


def check_positions(index):
    counts = {}
    for e in index["editions"]:
        words = positions(e["file"])
        if "scanAnchors" in e:
            require(not words, "Cannot replace a text layer with a transcription")
            words = scan_tokens(e)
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
        if "scanAnchors" in e:
            counts[e["id"]]["method"] = "visual"
    return counts


def links(index):
    """Fixed origin and identifier grammar. Check the linked study sources, not their PDFs."""
    results = {}
    # A linked excerpt shares its source with the complete volume, checked once below.
    for entry in [e for e in index["editions"] if not e.get("volume")] + list(index["volumes"].values()):
        source = entry["source"]
        try:
            if source.startswith(MUTOPIA) and re.fullmatch(r"piece-info[.]cgi[?]id=\d+", source[len(MUTOPIA):]):
                text = fetch(source)
                title = re.split(r", (?:D |Op[.] )", entry["title"])[0]
                require("Public Domain" in text and title in text and
                        "-"+source.split("=")[-1] in text, "Licence or title changed")
            elif re.fullmatch(r"https://archive[.]org/details/[a-zA-Z0-9_-]+", source):
                info = json.loads(fetch(source.replace("/details/", "/metadata/")))
                meta = info["metadata"]
                if entry.get("id") == "loc-2023821331-millard":
                    require(not info.get("is_dark") and not meta.get("access-restricted-item")
                            and meta["identifier"] == source.split("/")[-1] and meta["date"] == "1874"
                            and "Furtiva lagrima, Una" in meta["title"] and "www.loc.gov/item/2023821331/" in meta["description"]
                            and "collection is in the public domain" in meta["description"], "LOC edition mismatch")
                else:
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
            "terms": [], "lyrics": [], "handouts": [], "sourceHosts": []}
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
            if e.get("handout"):
                keys["handouts"].append(key)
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
                       if not e.get("originalOnly") and e.get("review", {}).get("result") != "PASS"],
                inactiveVolumes=[key for key in draft["volumes"] if key not in active],
                linkOnly=[t["title"] for t in items if not t.get("downloadUrl")],
                needsStudy=[t["title"] for t in items if t.get("downloadUrl") and not t.get("studyId")])


def annotation_revision(index):
    """Match legacy feedback only if removing reference-only facsimiles reconstructs its entire book."""
    annotated = []
    for edition in index["editions"]:
        if edition.get("originalOnly") and not edition.get("questions"):
            require(not (edition["terms"] or edition["phrases"] or edition["intro"] or edition.get("review")),
                    "Facsimile cannot carry annotation feedback")
            continue
        annotated.append(edition)
    data = json.dumps(dict(index, editions=annotated), ensure_ascii=False, indent=2) + "\n"
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def sample_image(path, page, x, y):
    """Render a margin around the printed word without modifying the source or drawing on it."""
    import base64

    args = ["-f", str(page), "-l", str(page)]
    info = subprocess.run(["pdfinfo", *args, "-box", str(ROOT / path)], capture_output=True,
                          env={**os.environ, "LC_ALL": "C"}, check=True, timeout=5).stdout.decode(errors="replace")
    size = re.search(r"Page\s+\d+ size:\s+([\d.]+) x ([\d.]+) pts", info)
    boxes = re.findall(r"(?:Media|Crop)Box:\s*([^\n]+)", info)
    require(size and len(boxes) == 2 and boxes[0].split() == boxes[1].split()
            and re.search(r"Page\s+\d+ rot:\s+0\b", info), "Cannot align source page " + path)
    width = 2100
    height = round(width*float(size[2])/float(size[1]))
    require(700 <= height <= 5400, "Unexpected page aspect ratio")
    left = max(0, min(round(x*width/1000)-185, width-920))
    top = max(0, min(round(y*height/1000)-92, height-230))
    image = subprocess.run(["pdftocairo", *args, "-singlefile", "-scale-to-x", str(width),
                            "-scale-to-y", "-1", "-gray", "-png", "-x", str(left), "-y", str(top),
                            "-W", "920", "-H", "230", str(ROOT / path), "-"],
                           capture_output=True, timeout=10, check=True).stdout
    require(image.startswith(b"\x89PNG\r\n\x1a\n") and len(image) < 400000, "Invalid source image")
    return base64.b64encode(image).decode("ascii")


def review_samples(items, index, state, limit=48):
    """Use daily suggestions only as pointers. Re-read the same local edition before showing a prompt."""
    ordered, _ = vocabulary(index["terms"])
    records = state.get("termCandidates", {}).get("files", {})
    rows = []
    for item in items:
        path = item.get("downloadUrl")
        found = records.get(path, {})
        score = item.get("score", {})
        year = score.get("publication_year")
        if (not path or item.get("studyId") or found.get("status") != "suggested"
                or found.get("fallback") or found.get("ambiguous") or path in index.get("editionQuestions", {})
                or score.get("rights_status") != "public_domain_verified" or "US" not in score.get("territories", [])
                or type(year) is not int or not 0 < year < datetime.now(timezone.utc).year - 95):
            continue
        require(re.fullmatch(r"data/scores/[a-z0-9-]+[.]pdf", path) and score["source_url"].startswith("https://")
                and score["attribution"] and score["rights_basis"], "Invalid sample source")
        if found.get("sha256") != item["scoreSha256"] or digest(path) != found["sha256"]:
            continue
        current = long_terms(ordered, positions(path), item["scorePages"])
        for group in sample_groups(found.get("sample", []), current):
            _, page, x, y = group[0]
            row = dict(title=item["title"], source=score["source_url"], credit=score["attribution"],
                       year=year, sha256=item["scoreSha256"], marks=group, page=page,
                       image=sample_image(path, page, x, y))
            row["id"] = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
            rows.append(row)
            if len(rows) >= limit:
                return rows
    return rows


def sample_groups(candidates, current):
    """Nearby pointers can share one image. They do not determine the translation of a phrase."""
    kept, seen = [], set()
    for mark in candidates[:3]:
        if mark in current and all(type(v) is int for v in mark[1:]) and mark[0] not in seen:
            kept.append(mark)
            seen.add(mark[0])
    groups = []
    for mark in sorted(kept, key=lambda row: (row[1], row[2])):
        _, page, x, y = mark
        for group in groups:
            _, first, left, top = group[0]
            if first == page and x-left <= 205 and abs(y-top) <= 5:
                group.append(mark)
                break
        else:
            groups.append([mark])
    return sorted(groups, key=lambda group: (group[0][1], group[0][3]))


def export_review(target, index, items, *, samples=()):
    """Reuse the site reader in an offline workbook. It cannot change review decisions."""
    import base64
    import copy

    require(not target.resolve().is_relative_to(ROOT.resolve()), "Write private workbooks outside the checkout")
    book = copy.deepcopy(index)
    for e in book["editions"]:
        e.pop("review", None)
        if e["file"] in index.get("editionQuestions", {}):
            e.setdefault("questions", []).append(index["editionQuestions"][e["file"]]["question"])
    rows = [{k: item[k] for k in ("studyId", "title", "scoreSha256", "scorePages", "downloadUrl", "score")}
            for item in items if item.get("studyId")]
    pages = {p["image"]: base64.b64encode((ROOT/p["image"]).read_bytes()).decode("ascii")
             for e in book["editions"] for p in e["pages"]}
    revision = digest(".github/study/annotations.json")
    payload = json.dumps(dict(book=book, items=rows, pages=pages, revision=revision,
                              legacyRevision=annotation_revision(index), samples=samples),
                         ensure_ascii=False).replace("<", r"\u003c")
    html = (ROOT / "research/score-review.html").read_text(encoding="utf-8")
    css = (ROOT / "taste-home.css").read_text(encoding="utf-8").split(
        "/* The score and the notes never share the same drawing surface. */", 1)[1]
    reader = (ROOT / "score-study.js").read_text(encoding="utf-8")
    # Only this local copy uses the embedded index. The remote reader is unchanged.
    reader = reader[:reader.index("  const preview")] + "  const preview = true;\n" + reader[reader.index("  const make"):]
    # Offline I/O is supplied by the workbook, never by the public application or network.
    require(reader.count("Opera.readStudy(") == 2, "Recheck the offline reader adapter")
    pairs = (ROOT / "research/review-pairs.js").read_text(encoding="utf-8")
    html = html.replace("/* REVIEW_PAIRS */", pairs)
    for anchor, hook in [('termNotes.append(block);', 'form(block,keys(e,"terms",e.terms.indexOf(mark)));'),
                         ('notes.append(block);', 'form(block,keys(e,"phrases",e.phrases.indexOf(row)));')]:
        require(reader.count(anchor) == 1, "Reader layout changed. Recheck review controls.")
        reader = reader.replace(anchor, hook + anchor)
    html = html.replace("/* READER_CSS */", css).replace("/* READER_JS */", reader)
    with target.open("x", encoding="utf-8") as file:
        file.write(html.replace("/* REVIEW_DATA */", payload))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review-html", type=Path, help="create an offline worksheet outside this repository")
    parser.add_argument("--term-samples", action="store_true", help="add offline crops of rechecked daily hints")
    parser.add_argument("--experiment", action="store_true", help="compare internal hints offline without writing")
    parser.add_argument("--daily", action="store_true", help="attach metrics to the existing harvest, once per run")
    parser.add_argument("--positions", action="store_true", help="require Poppler pdftotext")
    parser.add_argument("--export", action="store_true", help="regenerate the public, reviewed subset")
    parser.add_argument("--links", action="store_true", help="check study sources online")
    args = parser.parse_args()
    if args.term_samples and not args.review_html:
        parser.error("--term-samples requires --review-html")
    if (args.experiment or args.review_html) and (args.daily or args.links or args.export):
        parser.error("Run the experiment or review pack separately from daily collection, links and public export")
    items = load("data/repertoire.json")["items"]
    index = load(".github/study/annotations.json")
    verify(items, index)
    anchors = check_positions(index) if args.export or args.positions or args.review_html or shutil.which("pdftotext") else None
    public = release(index)
    if args.export:
        (ROOT / "data/study/index.json").write_text(json.dumps(public, ensure_ascii=False, indent=2)+"\n",
                                                   encoding="utf-8")
    require(public == load("data/study/index.json"), "Regenerate and review public index with --export")
    audit = load(AUDIT)
    previous = audit.get("study", {})
    if args.review_html:
        samples = review_samples(items, index, previous) if args.term_samples else []
        export_review(args.review_html, index, items, samples=samples)
        if args.term_samples:
            print(f"{len(samples)} review images from {len({s['sha256'] for s in samples})} editions",
                  file=sys.stderr)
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
    if args.daily or args.experiment:
        start = time.monotonic()
        trial, hints = evaluate_hints(items, index, previous)
        report.update(termTrial=trial, termCandidates=hints)
        if args.experiment:
            report["elapsedSeconds"] = round(time.monotonic() - start, 3)
        else:
            print("Term experiment", trial["decision"], "elapsed seconds", round(time.monotonic() - start, 3))
            if trial["decision"] != "PASS":
                print("::warning::Using only the previous long-term matcher")
            if any(row.get("fallback") for row in hints["files"].values()):
                print("::warning::Some editions reverted to text matching and will retry")
    if args.daily:
        from collect_vocal_scores import save
        from research.iiif import rotate
        require(audit["run"] == datetime.now(timezone.utc).date().isoformat(), "Stale harvest")
        # A bad third-party manifest must not replace a working score or halt opportunity collection.
        report["iiif"] = rotate(items, previous.get("iiif", {}), audit["run"], fetch)
        key = report["iiif"]["checked"]
        result = report["iiif"]["records"][key]["status"]
        if result in ("retry", "review_change"):
            print(f"::warning::Review library metadata for {key} ({result})")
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
                print(f"- IIIF 馆藏目录　{key} · {result}（仅元数据）", file=out)
                print(f"- 已发布的读谱手记节选　{report['totals']['handouts']} 版，另计于整曲译注之外", file=out)
                for key, label in (("pdfWorks", "本站 PDF"), ("terms", "中文术语"), ("lyrics", "中文歌词")):
                    n, total = report["curatedCoverage"][key]
                    print(f"- {label}　{n}/{total}", file=out)
                print(f"- 在线读谱　{len(public['editions'])} 版，"
                      f"{sum(len(e['pages']) for e in public['editions'])} 页", file=out)
                print("- 力度记号定位对照（仅审阅提示）", trial["decision"], file=out)
                for split, counts in trial.get("splits", {}).items():
                    print(f"  - {split}　{counts['baseline']} → {counts['candidate']} / {counts['labels']}，"
                          f"未收录位置 {counts['extra']}，退化 {counts['lost']}", file=out)
                print(f"- 待复核版本　{len(report['holds'])}，来源异常　{unavailable}", file=out)
                print(f"- 馆藏与本站重合　{len(report['localAndLibrary'])}，仅馆藏　{report['libraryOnly']}", file=out)
                print(f"- 有术语候选　{statuses.count('suggested')}，无文字　{statuses.count('no_text')}，"
                      f"排队　{statuses.count('queued')}，失败　{statuses.count('error')}，"
                      f"版本疑点　{len(report['editionQuestions'])}", file=out)
    print(json.dumps({k:v for k,v in report.items() if k != "inventory"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
