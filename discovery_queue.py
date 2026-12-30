"""Classify discovery backlog without deleting historic evidence or counting it as read."""
import re
from disciplines import specialist
from collections import Counter
from urllib.parse import urlsplit, unquote, parse_qsl, urlencode, urlunsplit

ARCHIVE = re.compile(r"(?:privacy[-_.]|cookie[-_]policy|note[-_]legali|informativa[-_]privacy|verbali[-_]|curriculum-vitae|graduatorie?|graduatoria|verbale|ammessi-alla|elenco-ammessi|esit[oi]-|bandi-di-gara|risultati-|vincitori-|commissione-giudicatrice|reclutamento-docenti|personale-docente|modulistica-docenti)",re.I)
INSTRUMENTAL = re.compile(r"\b(?:clarinetto|violino|violoncello|flauto|oboe|sassofono|tromba|trombone|percussioni|contrabbasso|basso-elettrico|chitarra|fagotto|pianoforte|violin|cello|flute|guitar|viola|piano-solo)\b",re.I)
VOCAL = re.compile(r"cantant|canto|sopran|tenor|basso\b|bariton|contralt|voci|coro\b|vocal|liric|opera.studio|singer|voice",re.I)
PRIORITY = re.compile(r"bando|scadenz|prorog|iscrizion|ammission|selezion|audition|audizion|casting|master.?class|premio|concors|competition|candidatur",re.I)


def identity(url):
    u=urlsplit(url)
    pairs=[(k,v) for k,v in parse_qsl(u.query,keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in ("fbclid","gclid")]
    return urlunsplit((u.scheme,u.netloc.lower(),u.path,urlencode(pairs),""))


def reason(row, year):
    if row.get("monitor_only") or row.get("evidence_type")=="manual_official_opportunity_seed":
        return ""
    text=unquote(urlsplit(row["url"]).path).replace("_","-")+" "+row.get("anchor_text","")
    if ARCHIVE.search(text) and not re.search("riapert|prorog|nuov[ao]-selezione",text,re.I):
        return "results_or_admin"
    if INSTRUMENTAL.search(text) and not specialist(text) and not VOCAL.search(text.replace("basso-elettrico","")):
        return "instrumental"
    years=[int(y) for y in re.findall(r"(?<!\d)20\d\d(?!\d)",text)]
    updated=str(row.get("sitemap_lastmod") or "")[:4]
    if not years and updated.isdigit() and int(updated)<year-1 and not (VOCAL.search(text) or re.search(
            "ammission|audizion|bando|master.?class|casting|scholarship",text,re.I)):
        return "historic"
    if years and max(years)<year-1 and not (updated.isdigit() and int(updated)>=year):
        return "historic"
    return ""


def partition(rows, reviews, year):
    # Recompute each run so pages re-enter the active queue when new evidence appears.
    read={x["url"] for x in reviews if x.get("url") and x.get("fetch_status")=="ok"}
    keys={identity(u) for u in read}
    active, deferred, counts=[],[],Counter()
    for x in rows:
        key=identity(x["url"])
        why=reason(x,year)
        if x["url"] not in read and key in keys and not x.get("monitor_only"):
            why="duplicate"
        keys.add(key)
        if not why:
            active.append(x)
        elif why!="duplicate":
            deferred.append(x)
        if x["url"] not in read:
            counts[why or "active"]+=1
    return active, deferred, dict(counts)


def document_base(page, declared):
    """Use a publisher's first HTML base only within the original origin."""
    if not declared:
        return page
    try:
        from urllib.parse import urljoin
        base = urlsplit(urljoin(page, declared.strip()))
        original = urlsplit(page)
        if (base.scheme in ("https", "http") and base.scheme == original.scheme
                and base.netloc.lower() == original.netloc.lower()
                and base.username is None and "\\" not in declared):
            return base.geturl()
    except ValueError:
        pass
    return page
