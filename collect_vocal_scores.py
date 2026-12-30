"""Daily vocal-score catalogue. Link to verified editions, never mirror unreviewed PDFs."""
from __future__ import annotations

import hashlib
from http.client import HTTPException
import json
import os
import re
import subprocess
import tempfile
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from lxml import html

from robots_policy import check_url

ROOT = Path(__file__).resolve().parent
CATALOG = ROOT / "data/vocal_scores.json"
AUDIT = ROOT / ".github/audits/vocal-score-harvest.json"
IA = "https://archive.org"
MUT = "https://www.mutopiaproject.org"
MB = 1024 * 1024
GENRES = {"song": "歌曲", "aria": "歌剧选段", "opera": "整部歌剧"}
LIBRARIES = {
    "facultyofmusic": "多伦多大学", "gaylordmusiclibrary": "圣路易斯华盛顿大学",
    "brigham_young_university": "杨百翰大学", "bplmusic": "波士顿公共图书馆",
    "westernopera": "西安大略大学", "newyorkpubliclibrary": "纽约公共图书馆",
}
# Full-text searches alone also return libretti, potpourris, and instrumental parts.
QUERIES = {
    "opera": 'subject:"Operas" AND subject:"Vocal scores with piano" AND NOT subject:Excerpts',
    "orchestra": 'subject:Operas AND subject:Scores AND NOT subject:(Excerpts OR Vocal OR Arranged) AND date:[1780 TO 1928]',
    "aria": 'subject:Operas AND subject:Excerpts AND subject:"Vocal scores with piano"',
    "song": 'subject:"Songs with piano" AND date:[1780 TO 1928]',
}
BAD_SCOPE = re.compile(r"\b(?:libretto|songbook|lyrics|m[eé]lodies|lieder|gedichte|songs|piano forte|harp|selections?|potpourri|arranged|fantasi[ae]|medley|chorus|overture|extracts?|fragments?|duett?|trio|anthology|piano solo|four hands|part \w+|vol(?:ume)? \w+)\b", re.I)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "").casefold())
    s = "".join(c for c in s if not unicodedata.combining(c) and c not in "'’")
    return " ".join(re.sub(r"[\W_]+", " ", s).split())


def first(value):
    return str(value[0] if isinstance(value, list) and value else value or "")


def text(value):
    return " ".join(map(str, value)) if isinstance(value, list) else str(value or "")


def permitted(url):
    u = urlsplit(url)
    return (u.scheme == "https" and u.hostname in {"www.mutopiaproject.org", "archive.org"}
            and u.netloc == u.hostname and not u.fragment and ".." not in u.path
            and not re.search(r"[%\\\s]", u.path))


def edition_url(url):
    return permitted(url) and bool(re.fullmatch(
        r"https://(?:www\.mutopiaproject\.org/ftp/[\w./()+,-]+|archive\.org/download/[\w.-]+/[\w.()+,-]+)\.pdf", url))


class LibraryRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urlsplit(newurl)
        origin = urlsplit(req.full_url)
        # Internet Archive serves public files from dedicated archival storage hosts.
        storage = ((origin.hostname == "archive.org" or origin.hostname.endswith(".archive.org")) and u.scheme == "https"
                   and re.fullmatch(r"(?:ia|dn)\d+\.[a-z0-9]+\.archive\.org", u.netloc)
                   and "/items/" in u.path and u.path.split("/items/")[-1] == origin.path.split("/download/")[-1].split("/items/")[-1])
        require(storage or (permitted(newurl) and u.netloc == origin.netloc), "unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Fetch:
    def __init__(self):
        self.open = build_opener(LibraryRedirect()).open
        self.used = 0

    def __call__(self, url, limit=3 * MB):
        require(permitted(url), "unapproved host")
        policy = check_url(url)
        require(policy["allowed"], policy["status"])
        limit = min(limit, 200 * MB - self.used)
        require(limit > 0, "daily byte budget")
        time.sleep(0.65)
        with self.open(Request(url, headers={"User-Agent": "OperaLab-Catalog-Review/1.0 (https://operalirico.github.io/Opera-Lirico/)"}), timeout=28) as response:
            require(response.status == 200, "partial response")
            expected = int(response.headers.get("Content-Length", 0))
            require(expected <= limit, "oversized response")
            body = response.read(limit + 1)
            self.used += len(body)
            require(0 < len(body) <= limit and (not expected or len(body) == expected), "short/large response")
            return body


def staff_page(image):
    """Look for repeated, regularly spaced long horizontal strokes on a gray preview."""
    header = re.match(rb"P5\s+(\d+)\s+(\d+)\s+255\s", image)
    if not header:
        return False
    width, height = map(int, header.groups())
    data = image[header.end():]
    if len(data) != width * height:
        return False
    dark = bytes(int(i < 183) for i in range(256))
    rows = {y for y in range(height) if sum(data[y*width:(y+1)*width].translate(dark)) > width * .28}
    hits = {y for y in rows for gap in (2, 3, 4, 5, 6, 7, 8, 9)
            if all(any(y + gap * n + shift in rows for shift in (-1, 0, 1)) for n in range(1, 5))}
    return any(y + 32 < max(hits) for y in hits)


def inspect_pdf(body, kind, expected=None, reviewed=False):
    require(body.startswith(b"%PDF-") and body.rstrip().endswith(b"%%EOF"), "not a complete PDF")
    if expected:
        # The library publishes SHA-1 for transfer integrity. Pin SHA-256 separately.
        require(len(body) == int(expected["size"]) and
                hashlib.sha1(body, usedforsecurity=False).hexdigest() == expected["sha1"], "catalogue checksum mismatch")
    # Compressed scans can contain coincidental /JS bytes. Examine PDF syntax, not the image streams.
    syntax = re.sub(rb"\bstream\r?\n.*?\bendstream\b", b"", body, flags=re.S)
    syntax = re.sub(rb"/OpenAction\s*\[\s*\d+ \d+ R /Fit\s*\]", b"", syntax)
    if reviewed:
        # Some historical scans have an indirect, view-only /Fit initial destination.
        for ref in re.findall(rb"/OpenAction\s+(\d+) 0 R", syntax):
            if re.search(rb"(?m)^"+ref+rb" 0 obj\s*\[\s*\d+ 0 R\s*/Fit\s*\]\s*endobj", syntax):
                syntax = re.sub(rb"/OpenAction\s+"+ref+rb" 0 R\b", b"", syntax)
    require(not re.search(rb"/(?:JavaScript|JS|AA|OpenAction|Launch|EmbeddedFile|RichMedia|AcroForm|SubmitForm|ImportData|GoToR)\b", syntax), "active content")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "edition.pdf"
        path.write_bytes(body)

        def tool(program, *args):
            return subprocess.run([program, *map(str, args)], cwd=tmp, timeout=16, check=True,
                                  env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": tmp},
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout

        info = tool("pdfinfo", path)
        count = re.search(rb"(?m)^Pages:\s+(\d+)", info)
        require(count and re.search(rb"Encrypted:\s+no", info) and not re.search(rb"JavaScript:\s+yes", info), "locked or malformed PDF")
        pages = int(count[1])
        low, high = (100, 1100) if kind == "opera" else (1, 50)
        require(low <= pages <= high, "unexpected page count")
        if reviewed:
            return pages, "", ""
        def read(start, end):
            return tool("pdftotext", "-layout", "-f", start, "-l", end, path, "-").decode("utf-8", "replace")
        front = read(1, min(15, pages))
        end = read(max(1, pages-12), pages) if pages > 15 else front
        samples = sorted({max(1, pages // 2), min(3, pages), max(1, pages-1)} if kind != "opera"
                         else {pages // 4, pages // 2, 3 * pages // 4})
        hits = sum(staff_page(tool("pdftoppm", "-gray", "-scale-to", "850", "-singlefile", "-f", p, "-l", p, path))
                   for p in samples)
        require(hits >= (2 if kind == "opera" else 1), "insufficient staff evidence")
        return pages, front, end


def record(key, kind, title, composer, label, library, source, url, body, pages, today, basis, year=None):
    require(edition_url(url) and permitted(source), "invalid edition URL")
    require(0 < len(title) < 150 and 1 < len(composer) < 100 and not re.search(r"[<>\x00-\x1f]", title+composer), "bad title")
    return {
        "editionId": key, "title": title, "composer": composer, "scoreType": kind, "scoreOnly": True,
        "kind": GENRES[kind], "section": "整部歌剧" if kind == "opera" else "馆藏歌剧选段" if kind == "aria" else "馆藏歌曲",
        "scorePages": pages, "scoreSha256": hashlib.sha256(body).hexdigest(), "checked": today,
        "score": {"format": "pdf", "access_mode": "external_link", "rights_status": "link_only",
                  "rights_basis": basis, "rights_checked_at": today+"T00:00:00Z", "territories": [],
                  "edition_title": label, "source_name": library, "source_url": source, "file_url": url,
                  "publication_year": year, "attribution": f"{composer} — {title}. {library}. {source}"},
    }


def mutopia_rows(page):
    doc = html.fromstring(page.decode("utf-8"))
    rows = []
    for table in doc.xpath('//table[contains(@class,"result-table")]'):
        cols = [" ".join(c.text_content().split()) for c in table.xpath(".//td")]
        ids = table.xpath('.//a[contains(@href,"piece-info.cgi?id=")]/@href')
        files = table.xpath('.//a[contains(@href,"-a4.pdf")]/@href')
        if len(cols) < 10 or "Public Domain" not in cols or not files or not ids:
            continue
        if not re.fullmatch(r"for Voice(?: \(\w+\))?(?: and|,) Piano", cols[4], re.I):
            continue
        m = re.fullmatch(r"piece-info.cgi\?id=(\d+)", ids[0])
        if m and not re.search(r"\b(vocalise|chorus|satb|hymn)\b", cols[0], re.I):
            rows.append(("mutopia-"+m[1], cols[0], cols[1], files[0]))
    return rows, bool(doc.xpath('//a[contains(text(),"Next")]'))


def verify_mutopia(row, fetch, today):
    key, title, by, url = row
    number = key.split("-")[1]
    source = MUT + "/cgibin/piece-info.cgi?id=" + number
    doc = html.fromstring(fetch(source).decode("utf-8"))
    fields = " ".join(doc.text_content().split())
    ref = re.search(r"Mutopia-\d{4}/\d\d/\d\d-"+number+r"\b", fields)
    require(ref and norm(doc.xpath("string(//h2)")) == norm(title) and
            norm(doc.xpath("string(//h4)")) == norm(by) and "Copyright: Public Domain" in fields and
            url in doc.xpath("//a/@href") and edition_url(url), "catalogue/edition disagreement")
    composer = re.sub(r"^by | \([^()]*\)$", "", by).strip()
    body = fetch(url, 6 * MB)
    pages, front, end = inspect_pdf(body, "song")
    require(norm(title) in norm(front) and norm(composer.split()[-1]) in norm(front).split()
            and ref[0] in end and re.search("public domain|publicdomain", end, re.I)
            and not re.search("by-nc|noncommercial|all rights reserved", front+end, re.I), "title, composer, ID or license mismatch")
    entry = record(key, "song", title, composer, "独唱与钢琴", "Mutopia", source, url, body, pages, today,
                  "Public Domain on edition page and engraved PDF. "+ref[0]+". External link only.")
    return entry, front


def catalogue_url(kind, page=1):
    query = "mediatype:texts AND (" + QUERIES[kind] + ") AND (collection:toronto OR collection:americana OR collection:universityofillinoisurbana-champaign OR collection:wustl OR collection:bplmusic OR collection:musiclibrary) AND NOT access-restricted-item:true"
    return IA+"/advancedsearch.php?"+urlencode({"q": query, "fl[]": "identifier,title,creator,year,subject,language,collection",
                                               "sort[]": "identifier asc", "page": page, "rows": 5000, "output": "json"})


def library_fields(row, kind):
    require(re.fullmatch(r"[\w-]{4,90}", row["identifier"]), "invalid identifier")
    library = next((label for group, label in LIBRARIES.items() if group in row.get("collection", [])), "")
    author = first(row.get("creator")).split(",")
    require(library and len(author) >= 2, "unidentified library/creator")
    name = " ".join((author[1].strip(), author[0].strip()))
    year = re.search(r"\b(1[789]\d\d)\b", str(row.get("year") or row.get("date")))
    require(year and int(year[1]) <= 1928, "undated/recent edition")
    subject = norm(text(row.get("subject")))
    title = row["title"]
    require(not BAD_SCOPE.search(title) and not re.search(r"\b(?:arranged|chorus|duets|trios|instrumental)\b", subject), "ambiguous scope")
    if kind == "orchestra":
        require("operas scores" in subject and "excerpts" not in subject and "vocal" not in subject
                and re.search(r"\b(?:acts|atti|actes|akten)\b", norm(title)), "uncertain orchestral score")
    elif kind == "opera":
        require("operas vocal scores with piano" in subject and "excerpts" not in subject
                and re.search(r"\b(?:opera|oper|dramma|tragedia|melodramma)\b", norm(title))
                and re.search(r"\b(?:acts|atti|actes|akten)\b", norm(title)), "incomplete opera evidence")
    elif kind == "aria":
        require("operas excerpts vocal scores with piano" in subject and
                not re.search(r"\b(?:duets?|quartets?|choruses|exercises)\b", subject), "not a vocal excerpt")
    else:
        require("songs with piano" in subject and "opera" not in subject, "not a solo song")
    namepart = re.split(r" : | = | ; | / |; |, (?:an? |op\.)", title)[0].strip(" .\"")
    require(4 <= len(namepart) <= 68 and len(norm(namepart)) >= 4, "ambiguous title")
    return namepart, name, library, int(year[1])


def verify_library(row, kind, fetch, today):
    title, composer, library, year = library_fields(row, kind)
    uid = row["identifier"]
    info = json.loads(fetch(IA+"/metadata/"+uid))
    m = info["metadata"]
    require(not info.get("is_dark") and not m.get("access-restricted-item") and m["identifier"] == uid
            and library_fields(m, kind) == (title, composer, library, year), "edition changed")
    files = [f for f in info["files"] if f.get("format") == "Text PDF" and not f.get("private")]
    require(len(files) == 1 and files[0]["name"] in {uid+".pdf", uid+"_text.pdf"} and int(files[0]["size"]) < 48*MB, "no single public file")
    url = f"{IA}/download/{uid}/"+files[0]["name"]
    body = fetch(url, 48*MB)
    if kind == "orchestra":
        require("miniature score" in norm(text(m.get("description"))) or
                "full score" in norm(text(m.get("description"))), "orchestration not confirmed")
    category = "opera" if kind == "orchestra" else kind
    pages, front, end = inspect_pdf(body, category, files[0])
    require(norm(title) in norm(front) and norm(composer.split()[-1]) in norm(front).split(), "print attribution mismatch")
    require(not re.search(r"\b(?:volume [ivx\d]+|act [ivx\d]+ only|libretto only|selections from)\b", front, re.I), "partial work")
    if category == "opera":
        require(re.search(r"\b(?:fine|fin|ende|the end|curtain|sipario)\b", end, re.I), "no ending evidence")
    else:
        require(pages <= 28 and not re.search(r"\b(?:anthology|collection of|song cycle)\b", norm(title)), "multi-work volume")
    label = {"orchestra": "全剧管弦乐总谱", "opera": "全剧钢琴声乐谱", "aria": "歌剧选段 · 声乐与钢琴", "song": "独唱与钢琴"}[kind]
    entry = record("ia-"+uid, category, title, composer, label, library, IA+"/details/"+uid, url, body, pages, today,
                  "Pre-1929 library print. Public catalogue, exact scan digest and printed credit checked. Link only.", year)
    return entry, front


def identity(item):
    return norm(item["title"]), norm(item.get("composer", "").split("·")[0])


def archive_items(core, raw):
    known = {(norm(i["title"]), norm(i.get("composer", ""))) for i in core}
    for item in raw:
        key = norm(item["title"]), norm(item.get("composer", ""))
        if key[0] and key not in known:
            known.add(key)
            yield item


def coverage(archive, index, editions):
    """Match only exact named works. Translations and similar titles stay unresolved."""
    exact = {identity(i): i["editionId"] for i in editions if i["scoreType"] != "opera" and i.get("archiveSource")}
    whole = {identity(i): i["editionId"] for i in editions if i["scoreType"] == "opera"}
    leads = {}
    for kind, row in index:
        if kind in ("opera", "orchestra"):
            continue
        author = first(row.get("creator")).split(",")
        if len(author) < 2:
            continue
        title = norm(re.split(r" : | = | ; | / |, [Oo]p\.", row.get("title", ""))[0])
        key = title, norm(author[1]+" "+author[0])
        if len(title) > 4:
            leads.setdefault(key, []).append(row["identifier"])
    result = {"total": len(archive), "edition": {}, "related_opera": {}, "review": {}, "unresolved": 0}
    for item in archive:
        key, src = identity(item), item["textSource"]
        opera = whole.get((norm(item.get("work")), key[1]))
        if key in exact:
            result["edition"][src] = exact[key]
        elif opera:
            result["related_opera"][item["title"]] = opera
        elif key in leads:
            result["review"][src] = leads[key][:5]
        else:
            result["unresolved"] += 1
    return result


def targeted_url(batch):
    # Search all public sheet-music collections for this slice, including less common composers.
    clauses = []
    for item in batch:
        author = norm(item["composer"]).split()
        title = norm(item["title"])
        if author and len(title) > 4 and len(title) < 70 and not item.get("work"):
            clauses.append(f'(title:"{title}" AND creator:"{author[-1]}")')
    if not clauses:
        return None
    return IA+"/advancedsearch.php?"+urlencode({"q": 'mediatype:texts AND ('+" OR ".join(clauses)+') AND NOT access-restricted-item:true',
        "fl[]":"identifier,title,creator,year,subject,language,collection", "rows":200, "output":"json"})


def score_subject(row):
    # A title can also identify a paper, a recording or a libretto.
    subject = norm(text(row.get("subject")))
    if "operas excerpts" in subject:
        return "aria"
    if "songs with piano" in subject:
        return "song"
    if re.search(r"\b(?:scores?|operas?|songs?|lieder|arias?|sheet music)\b", subject):
        return "index"
    return None


def discover(fetch, state, archive, core=()):
    index, errors, music = [], {}, []
    for kind in QUERIES:
        try:
            page = 1 + (state.get("offsets", {}).get(kind, 0) % 40)
            results = json.loads(fetch(catalogue_url(kind, page), 7*MB))["response"]
            chunk = results["docs"]
            require(isinstance(chunk, list) and chunk, "empty catalogue")
            index.extend((kind, row) for row in chunk if isinstance(row, dict) and row.get("identifier") and row.get("title"))
            state.setdefault("offsets", {})[kind] = page if results["numFound"] > page*5000 else 0
        except (ValueError, KeyError, TypeError, OSError, HTTPException) as exc:
            errors[kind] = type(exc).__name__
            state.setdefault("offsets", {})[kind] = 0
    # IMSLP's historical open metadata is used for discovery only, never automatic publication.
    try:
        query = urlencode({"q": 'mediatype:texts AND collection:imslp AND (subject:"Songs" OR subject:"Operas" OR subject:"Arias")',
                           "fl[]": "identifier,title,creator,year,subject,language,collection", "rows": 5500, "output": "json"})
        rows = json.loads(fetch(IA+"/advancedsearch.php?"+query, 7*MB))["response"]["docs"]
        require(rows, "empty catalogue")
        index.extend(("index", row) for row in rows if isinstance(row, dict) and row.get("identifier") and row.get("title"))
    except (ValueError, KeyError, TypeError, OSError, HTTPException) as exc:
        errors["index"] = type(exc).__name__
    start = state.get("archive_start", 0) % max(1, len(archive))
    batch = archive[start:start+20]
    # Add missing curated titles to the same search. Never infer redistribution
    # rights, replace a curated record or publish an unconfirmed match.
    missing = [{"title": item["title"], "composer": item.get("composer", "").split("·")[0]}
               for item in core if not item.get("downloadUrl")][:5]
    extra_url = targeted_url(missing + batch)
    try:
        if extra_url:
            rows = json.loads(fetch(extra_url))["response"]["docs"]
            for row in rows:
                if not isinstance(row, dict) or not row.get("title") or not row.get("identifier"):
                    continue
                kind = score_subject(row)
                if kind:
                    index.append((kind, row))
        state["archive_start"] = (start+len(batch)) % max(1, len(archive))
    except (ValueError, KeyError, TypeError, OSError, HTTPException) as exc:
        errors["targeted"] = type(exc).__name__
    for _ in range(6):
        offset = state.get("mutopia_start", 0)
        try:
            response = fetch(MUT+"/cgibin/make-table.cgi?Instrument=Voice&startat="+str(offset))
            rows, more = mutopia_rows(response)
            music.extend(rows)
            state["mutopia_start"] = offset+10 if more else 0
            if len(music) >= 5 or not more:
                break
        except (ValueError, OSError, HTTPException) as exc:
            errors["mutopia"] = type(exc).__name__
            break
    return index, music, errors


def plan(index, music, archive, state, existing, today):
    from collections import defaultdict
    bands = defaultdict(list)
    authors = {norm(a["composer"]) for a in archive}
    priority = {x for ids in coverage(archive, index, existing)["review"].values() for x in ids}
    for kind, row in index:
        if kind == "index":
            continue
        try:
            title, composer, _, _ = library_fields(row, kind)
        except (ValueError, KeyError, TypeError):
            continue
        key = "ia-"+row["identifier"]
        rank = (row["identifier"] not in priority, norm(composer) not in authors)
        bands[kind].append((rank, key, row))
    bands["mutopia"] = [((False, False), r[0], r) for r in music]
    known = {i["editionId"] for i in existing}
    queue = state["queue"]
    for kind, limit in [("mutopia", 5), ("aria", 4), ("song", 3), ("opera", 2), ("orchestra", 1)]:
        def order(entry):
            rank, key, _ = entry
            return (queue.get(key, {}).get("last", ""), rank, key)
        for _, key, row in sorted(bands[kind], key=order):
            if key in known or queue.get(key, {}).get("retry", "") > today:
                continue
            known.add(key)
            yield kind, key, row
            limit -= 1
            if not limit:
                break


def audit_existing(editions, fetch, today, state):
    """Never silently substitute a changed edition or remove an entire catalogue on an outage."""
    held = state.setdefault("held", {})
    since = (date.fromisoformat(today) - timedelta(days=14)).isoformat()
    due = [x for x in editions if x["checked"] <= since]
    retry = [x for x in held.values() if x["retry"] <= today and x["reason"] == "unavailable"]
    for item in (sorted(due, key=lambda x:x["checked"])[:2] + [e["item"] for e in retry[:1]]):
        if getattr(fetch, "used", 0) > 95*MB:
            break
        key = item["editionId"]
        url = item["score"]["file_url"]
        require(edition_url(url), "invalid existing score URL")
        try:
            body = fetch(url, 75*MB)
            require(body.startswith(b"%PDF-") and body.rstrip().endswith(b"%%EOF"), "incomplete download")
            if hashlib.sha256(body).hexdigest() != item["scoreSha256"]:
                held[key] = {"reason": "changed", "retry": "", "item": item}
                if item in editions:
                    editions.remove(item)
                continue
            item["checked"] = today
            state["failures"].pop(key, None)
            if key in held:
                del held[key]
                editions.append(item)
        except (OSError, ValueError, HTTPException):
            errors = state["failures"].setdefault(key, [])
            if today not in errors:
                errors.append(today)
            if len(errors) >= 3:
                held[key] = {"reason": "unavailable", "retry": (date.fromisoformat(today)+timedelta(days=7)).isoformat(), "item": item}
                if item in editions:
                    editions.remove(item)


def bind_archive(edition, archive, front):
    matches = [a for a in archive if identity(a) == identity(edition)]
    if not matches:
        return
    require(len(matches) == 1 and edition["scoreType"] != "opera", "ambiguous archive title")
    # Require a printed lyric phrase in addition to the name and composer.
    words = norm(matches[0].get("text", "")).split()
    visible = norm(front).replace(" ", "")
    phrases = ["".join(words[i:i+7]) for i in range(min(25, len(words)-6))]
    require(any(len(p) >= 24 and p in visible for p in phrases), "archive match needs review")
    edition["title"] = matches[0]["title"]
    edition["composer"] = matches[0]["composer"]
    edition["archiveSource"] = matches[0]["textSource"]


def daily(core, raw, editions, state, fetch, today):
    if state.get("run") == today:
        print("Already collected today; no duplicate batch.")
        return
    archive = list(archive_items(core, raw))
    state.setdefault("failures", {})
    state.setdefault("queue", {})
    index, music, errors = discover(fetch, state, archive, core)
    require(index or music, "all catalogues unavailable, retaining prior snapshot")
    audit_existing(editions, fetch, today, state)
    known = {identity(i) for i in core+editions}
    linked = {i["score"]["source_url"] for i in core+editions if i.get("score")}
    additions = []
    start = time.monotonic()
    for kind, key, row in plan(index, music, archive, state, editions, today):
        if time.monotonic()-start > 310 or getattr(fetch, "used", 0) >= 186*MB:
            break
        if key in state["held"]:
            continue
        try:
            if kind == "mutopia":
                edition, front = verify_mutopia(row, fetch, today)
            else:
                edition, front = verify_library(row, kind, fetch, today)
            pair = identity(edition)
            require(pair not in known and edition["score"]["source_url"] not in linked, "duplicate edition")
            bind_archive(edition, archive, front)
            known.add(pair)
            linked.add(edition["score"]["source_url"])
            editions.append(edition)
            additions.append(key)
            state["queue"].pop(key, None)
        except (ValueError, OSError, KeyError, IndexError, TypeError, HTTPException, subprocess.SubprocessError) as exc:
            reason = str(exc) if type(exc) is ValueError else type(exc).__name__
            cooldown = 7 if isinstance(exc, OSError) else 60
            state["queue"][key] = {"reason": reason[:96], "last": today,
                                   "retry": (date.fromisoformat(today)+timedelta(days=cooldown)).isoformat()}
    unresolved = [item for item in core if not item.get("downloadUrl")]
    # Use the same exact title/composer test as the archive. Keep proposals internal.
    state["curated_review"] = coverage(
        [dict(i, textSource=i["title"], composer=i.get("composer", "").split("·")[0]) for i in unresolved],
        index, [],
    )["review"]
    audit = coverage(archive, index, editions)
    for src, ids in state.get("archive", {}).get("review", {}).items():
        if src not in audit["edition"] and src not in audit["review"] and any(i["textSource"] == src for i in archive):
            audit["review"][src] = ids
            audit["unresolved"] -= 1
    state.update(run=today, sources_failed=errors, library_rows=len(index), added=additions, archive=audit)
    print(f"Checked {len(archive)} archive records against {len(index)} catalogue rows; {len(additions)} new editions, {len(editions)} active.")
    if errors:
        print("::warning::Score catalogue source unavailable: "+", ".join(errors))
    if state["held"] or state["failures"]:
        print(f"::warning::Scores held: {len(state['held'])}, failed probes: {len(state['failures'])}")


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    tmp.replace(path)


def piano_reference(row, fetch, today):
    """Match catalogue to holding metadata. Never request or republish a score file."""
    uid = row["identifier"]
    require(re.fullmatch(r"\d{14}", uid), "not a Toronto accession")
    def facts(meta):
        year = int(str(meta.get("year") or meta.get("date"))[:4])
        creator = meta.get("creator")
        subjects = meta["subject"] if isinstance(meta["subject"], list) else [meta["subject"]]
        require("facultyofmusic" in meta["collection"] and meta["identifier"] == uid
                and 1750 <= year <= 1928 and isinstance(creator, str)
                and re.search(r"\b1[6789]\d\d-(?:1[678]\d\d|19[0-4]\d)$", creator)
                and "Piano music" in subjects and set(subjects) <= {"Piano music", "Piano, Musique de", "Ballades (Instrumental music)"}
                and not re.search(r"hands|mains|händen|trio|duet|arrang|violin|voice|orchestr|concerto|quatre", meta["title"], re.I),
                "ambiguous solo piano attribution")
        return year, creator, meta["title"]
    year, creator, title = facts(row)
    result = json.loads(fetch(IA+"/metadata/"+uid))
    m = result["metadata"]
    require(not result.get("is_dark") and not m.get("access-restricted-item") and m.get("publisher")
            and facts(m) == (year, creator, title), "unconfirmed catalogue edition")
    return dict(editionId="ia-"+uid, title=title, composer=creator.split(", 1")[0],
                scoreType="piano", scoreOnly=True, kind="钢琴独奏", section="钢琴独奏 · 馆藏目录",
                work=f"多伦多大学 · {year}", score=dict(source_url=IA+"/details/"+uid,
                source_name="多伦多大学", edition_title=f"{m['publisher']} · {year}",
                rights_status="link_only", rights_checked_at=today,
                rights_basis="Historic library metadata. No redistribution licence inferred. Catalogue link only."))


def refresh_piano(references, fetch, today):
    # One results page and at most two holding checks per day. Keep these out of the verified PDF collection.
    query = urlencode({"q": 'mediatype:texts AND subject:"Piano music" AND collection:facultyofmusic AND date:[1780 TO 1928] AND NOT access-restricted-item:true',
                       "fl[]":"identifier,creator,year,title,subject,collection", "rows":100,
                       "page":1+date.fromisoformat(today).toordinal()%20, "sort[]":"identifier asc", "output":"json"})
    budget = 2
    def bounded(url):
        nonlocal budget
        budget -= 1
        return fetch(url)
    try:
        docs = json.loads(fetch(IA+"/advancedsearch.php?"+query))["response"]["docs"]
        known = {r["editionId"] for r in references}
        for row in docs:
            if not budget:
                break
            if "ia-"+row.get("identifier","") in known:
                continue
            try:
                entry = piano_reference(row, bounded, today)
            except (ValueError, KeyError, TypeError):
                continue
            references.append(entry)
            known.add(entry["editionId"])
    except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
        print("Piano metadata unavailable:", type(exc).__name__)


def main():
    core, raw, current = [json.loads(p.read_bytes())["items"] for p in (ROOT/"data/repertoire.json", ROOT/"data/repertoire_archive.json", CATALOG)]
    state = json.loads(AUDIT.read_bytes()) if AUDIT.exists() else {}
    today = datetime.now(timezone.utc).date().isoformat()
    references = json.loads(CATALOG.read_bytes()).get("references", [])
    fetch = Fetch()
    if state.get("run") != today:
        refresh_piano(references, fetch, today)
    daily(core, raw, current, state, fetch, today)
    save(CATALOG, {"items": current, "references": references})
    save(AUDIT, state)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        a = state["archive"]
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            print("### 声乐曲库", state["run"], file=out)
            print(f"核对 {state['library_rows']} 条目录记录，本批新增 {len(state['added'])} 份，馆藏清单现有 {len(current)} 份。", file=out)
            print(f"归档共 {a['total']} 条。独立乐谱 {len(a['edition'])}，仅关联全剧 {len(a['related_opera'])}，"
                  f"有待核线索 {len(a['review'])}，未匹配 {a['unresolved']}。", file=out)
            print(f"异常来源 {len(state['sources_failed'])}，暂停展示 {len(state['held'])} 份。", file=out)


if __name__ == "__main__":
    main()
