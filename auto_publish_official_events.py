#!/usr/bin/env python3
"""Automatically publish announced music events from verified organiser-owned pages."""
from __future__ import annotations
import hashlib, json, re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo
from discover_masterclasses import canonical_url, is_already_published, is_generic_candidate_title
from discover_italian_vocal_web import ITALIAN_MONTHS, extract_event_dates
from notice_dates import CANCELLED_RE as CANCELLED, APPLICATION_RE, NON_APPLICATION_RE, REFERENCE_DUE_RE, OPENING_RE
from social_sources import untrusted_publisher
from disciplines import disciplines, labels, specialist, last_deadline, past_local_day, notice_dates

ROOT=Path(__file__).resolve().parent
MC_CANDIDATES=ROOT/"data/masterclass_candidates.json"
MASTERCLASSES=ROOT/"data/masterclasses.json"
PAGE_REVIEWS=ROOT/"data/italy_official_page_reviews.json"
ENDPOINTS=ROOT/"data/italy_official_source_endpoints.json"
OPPORTUNITY_SEED_FILE=ROOT/"data/italy_official_opportunity_seeds.json"
OPPORTUNITIES=ROOT/"data/opportunities.json"
ROME=ZoneInfo("Europe/Rome")
VOICE=re.compile(r"\b(soprano|soprani|sopranos|mezzo[- ]soprano|mezzosoprano|mezzosoprani|contralto|contralti|countertenor|tenor|tenori|baritone|baritono|baritoni|bass|basso|bassi|cantante|cantanti|singer|singers|vocalist|vocalists|voice|vocal|singing|opera singer|canto lirico|canto)\b",re.I)
INSTRUMENTAL_TITLE=re.compile(r"\b(contrabbasso|double bass|pianoforte|piano|violino|violin|viola|violoncello|cello|flauto|flute|oboe|clarinetto|clarinet|sassofono|saxophone|tromba|trumpet|trombone|chitarra|guitar|arpa|harp|percussioni|percussion|organo|organ)\b",re.I)
MASTERCLASS=re.compile(r"\b(master.?class|masterclass|corso di perfezionamento|lezioni intensive)\b",re.I)
OPPORTUNITY=re.compile(r"\b(audizion\w*|selezion\w*|assunzione|concorso|competizion\w*|competition|competitions|bando|call for|young artist|academy|ruolo|ruoli|cantanti esterni)\b",re.I)
REFERENCE_ONLY_PAGE=re.compile(r"(?:/faq(?:/|$)|/domande-frequenti(?:/|$)|frequently[- ]asked[- ]questions|domande frequenti)",re.I)
VOICE_MAP=[(re.compile(p,re.I),v) for p,v in [(r"\bsoprano|\bsoprani","soprano"),(r"\bmezzo[- ]soprano|\bmezzosoprano|\bmezzosoprani","mezzo_soprano"),(r"\bcontralto|\bcontralti","contralto"),(r"\bcountertenor","countertenor"),(r"\btenor|tenore|tenori","tenor"),(r"\bbaritone|baritono|baritoni","baritone"),(r"\bbass|basso|bassi","bass")]]

def now():
    return datetime.now(ROME).isoformat(timespec="seconds")
def clean(v,n=2000):
    return re.sub(r"\s+"," ",str(v or "")).strip()[:n]
def host(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")
def https(url):
    try:
        p=urlsplit(url); return p.scheme=="https" and bool(p.hostname)
    except ValueError: return False
def ident(prefix,*parts):
    return prefix+"-"+hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]
def future(values,today):
    out=[]
    for v in values:
        try: d=date.fromisoformat(str(v)[:10])
        except ValueError: continue
        if d>=today: out.append(d.isoformat())
    return sorted(set(out))


def course_dates(context):
    """Require a dated session, never a footer year or application date alone."""
    for line in context:
        if (re.search(r"deadline|apply by|scadenza|entro", line, re.I) or APPLICATION_RE.search(line)
                or NON_APPLICATION_RE.search(line) or OPENING_RE.search(line)):
            continue
        dates = extract_event_dates(line)
        match = re.search(r"(\d{1,2})\s*[-–]\s*(\d{1,2})\s+([a-z]+)\s+(20\d{2})",line,re.I)
        if match and not dates:
            try:
                dates=[datetime.strptime(f"{day} {match[3]} {match[4]}", "%d %B %Y").date().isoformat()
                       for day in match.group(1,2)]
            except ValueError:
                continue
        if len(dates)==2 and dates[0] < dates[1] and re.search(r"\d\s*(?:al|[-–])\s*\d",line):
            return dates
    return []

def masterclass(c,today,stamp):
    # International pilots are checked against the original notice before release.
    # This legacy publisher assumes Rome and cannot infer foreign time zones.
    if c.get("country", "IT") != "IT" or c.get("timezone", "Europe/Rome") != "Europe/Rome": return None
    if untrusted_publisher(c) or c.get("review_status") in {"rejected","needs_re_review"}: return None
    url=canonical_url(c.get("source_url","")); title=clean(c.get("title_hint"),240)
    excerpt=clean(c.get("evidence_excerpt"),2000)
    context=[clean(x,500) for x in c.get("date_context",[]) if clean(x)]
    blob=" ".join([title,excerpt,*context])
    if c.get("publisher_status")!="official" or c.get("source_type")!="organizer": return None
    if is_generic_candidate_title(title, clean(c.get("source_name"),180)): return None
    if not https(url) or len(title)<8 or len(excerpt)<80 or not context: return None
    tags = disciplines(title, VOICE.search(blob))
    if not MASTERCLASS.search(blob) or not tags: return None
    if specialist(title) and (not set(tags).issubset(disciplines(excerpt,False)) or
            re.search(r"\b(jazz|pop|violino|violoncello|flauto|chitarra)\b",title,re.I)): return None
    dates=course_dates(context)
    if not dates or dates[-1]<today.isoformat() or CANCELLED.search(blob): return None
    stamp=c.get("checked_at") or stamp
    name=clean(c.get("source_name"),180); cid=clean(c.get("candidate_id"),40)
    if not name or not cid: return None
    return {"id":ident("auto-masterclass",cid,url),
      "disciplines":tags,"start_at":datetime.fromisoformat(dates[0]).replace(tzinfo=ROME).isoformat(),
      "end_at":datetime.fromisoformat(dates[1]).replace(hour=23,minute=59,second=59,tzinfo=ROME).isoformat(),"title":title,"source_name":name,"source_url":url,
      "publisher_status":"official","review_status":"verified","publication_status":"published",
      "checked_at":clean(c.get("checked_at")) or stamp,"last_verified_at":stamp,
      "evidence":[{"url":url,"excerpt":excerpt,"checked_at":stamp}],
      "title_zh":title,"description_zh":"课程安排："+ "；".join(context[:4])+"。费用、资格、教师及报名方式等未明确字段，请以主办方公告为准。",
      "date_label_zh":"；".join(context[:3])[:600],"focus_zh":labels(tags)+"大师班 / 课程信息","fee_label_zh":"以主办方官方公告为准"}

def publishable_masterclasses(candidates,published_items,today,stamp):
    """Reject generic organizer pages and events already represented by curated records."""
    results=[]
    for candidate in candidates:
        if is_already_published(candidate,published_items):
            continue
        record=masterclass(candidate,today,stamp)
        if record:
            results.append(record)
    return results


def classify_type(blob):
    """Classify the event itself, not the institution named in the announcement.

    Conservatorio is often the organiser of an opera audition; its presence alone
    must never turn a casting call into an admissions notice.
    """
    text = clean(blob, 5000)
    if re.search(r"\b(artisti del coro|choir audition)\b",text,re.I):
        return "choir"
    if re.search(r"\b(young artists? program(?:me)?|yap)\b",text,re.I):
        return "young_artist"
    if re.search(r"opera gala concerts|concert performance opportunities",text,re.I):
        return "concert_performance"
    if re.search(r"opera theatre recruitment|assunzione.{0,30}cantanti",text,re.I):
        return "theatre_recruitment"
    if re.search(r"\b(concorso|competition|competizione)\b", text, re.I):
        return "vocal_competition"
    # A solo-role list may include a smaller chorus participation option.
    # Standalone choir calls above still take precedence.
    if (re.search(r"\b(?:ruoli a bando|ruoli solistici|principal roles)\b", text, re.I)
            and re.search(r"\b(?:cast|casting)\b", text, re.I)
            and re.search(r"\b(?:soprano|tenore?|baritono|baritone|mezzosoprano)\b", text, re.I)):
        return "opera_role"
    if re.search(r"\b(choir|coro|corale)\b", text, re.I):
        return "choir"

    admission = re.search(
        r"\b(ammission\w*|admission\w*|enrolment|enrollment|"
        r"entrance\s+exam|entry\s+exam|esame\s+di\s+ammissione|"
        r"prove?\s+di\s+ammissione)\b",
        text,
        re.I,
    )
    role_specific = re.search(
        r"\b(ruol[io]|roles?|casting|cantanti(?:\s+\w+){0,2}\s+esterni|external\s+singers?)\b",
        text,
        re.I,
    )
    audition = re.search(r"\b(audizion\w*|audition\w*|selezion\w*)\b", text, re.I)

    # Explicit casting/role language wins over the organiser's name. If the
    # announcement explicitly describes an admission process, keep that type.
    if role_specific:
        return "opera_role"
    # Vocal career academies can describe their intake as admissions. Require
    # both the training programme and its target singers, not just its name.
    if (re.search(r"\b(?:accademia|academy)\b", text, re.I)
            and re.search(r"\b(?:alto perfezionamento|advanced training|professional placement)\b", text, re.I)
            and re.search(r"\b(?:cantanti lirici|opera singers)\b", text, re.I)
            and not re.search(r"\b(?:conservator\w+|laurea|diploma accademico)\b", text, re.I)):
        return "young_artist"
    if admission:
        return "conservatory_admission"
    if audition:
        return "opera_role"
    if re.search(r"\b(young artist|academy|accademia)\b", text, re.I):
        return "academy"
    # An opera-studio call with a residency and staged performances. A season
    # calendar or a residency on its own supplies no evidence of recruitment.
    if (re.search(r"\bopera\s*studio\b", text, re.I)
            and re.search(r"\b(?:bando|call for applications)\b", text, re.I)
            and re.search(r"\b(?:recite|staged performances)\b", text, re.I)
            and re.search(r"\b(?:residenza|residency)\b", text, re.I)
            and not re.search(r"\b(?:orchestra|pianist\w*|direttor\w*|regist[ai]|technicians?)\b", text, re.I)):
        return "opera_role"
    return "other_vocal"


# The date classifier can recognize just the end of "dal 30 maggio al 5 giugno 2027".
# Only complete a competition range when that same end date was independently classified.
_MONTH = "|".join(ITALIAN_MONTHS)
COMPETITION_PERIOD = re.compile(
    rf"\b(?:competizione|concorso)\s+dal\s+(\d{{1,2}})\s+({_MONTH})\s+al\s+"
    rf"(\d{{1,2}})\s+({_MONTH})\s+(20\d{{2}})\b", re.I)


def competition_period(text, dates):
    if len(dates) != 1:
        return dates
    matches = COMPETITION_PERIOD.findall(text)
    if not matches:
        return dates
    if len(matches) != 1:
        return None
    d1, m1, d2, m2, year = matches[0]
    try:
        start = date(int(year), ITALIAN_MONTHS[m1.casefold()], int(d1)).isoformat()
        end = date(int(year), ITALIAN_MONTHS[m2.casefold()], int(d2)).isoformat()
    except ValueError:
        return None
    if start > end or dates[0] != end:
        return None
    return [start, end]


def opportunity(p,domains,today,stamp):
    if p.get("country", "IT") != "IT" or p.get("timezone", "Europe/Rome") != "Europe/Rome": return None
    if untrusted_publisher(p): return None
    url=clean(p.get("final_url") or p.get("url"),2000); domain=host(url)
    title=clean(p.get("title"),300); excerpt=clean(p.get("content_excerpt"),2000); blob=title+" "+excerpt
    if REFERENCE_ONLY_PAGE.search(url) or REFERENCE_ONLY_PAGE.search(title): return None
    if p.get("fetch_status")!="ok" or p.get("classification") not in {"potential_vocal_opportunity","potential_music_opportunity"}: return None
    if p.get("monitor_only") or not https(url) or not urlsplit(url).path.strip("/"): return None
    if p.get("source_domain") and p["source_domain"].removeprefix("www.") != domain: return None
    years = re.findall(r"(?<!\d)(20\d{2})\s*[/–-]\s*(20\d{2}|\d{2})(?!\d)", title)
    if any(int(year) + 1 < today.year and int(end[-2:]) == (int(year)+1) % 100 for year, end in years):
        return None
    if p.get("extractor_version") and p["extractor_version"] < 6 and p.get("application_deadline_candidates") and p.get("review_status") != "verified":
        # Old parsers also treated notification dates as deadlines.
        return None
    if p.get("extraction_status","").startswith("pdf_ocr"): return None
    if not https(url) or domain not in domains or len(excerpt)<120: return None
    tags = disciplines(title, VOICE.search(blob))
    if not OPPORTUNITY.search(blob) or not tags: return None
    if MASTERCLASS.search(title) and specialist(title): return None
    if specialist(title):
        # Require the same discipline in organizer copy, an explicit call and a proven deadline.
        if (p.get("extractor_version", 0) < 6
                or not OPPORTUNITY.search(title) or not set(tags).issubset(disciplines(excerpt, False))
                or re.search(r"\b(?:violino|violin|cello|violoncello|flauto|oboe|clarinetto|chitarra|jazz|pop|graduatoria|risultati|vincitori|recital|closed|scaduto)\b", title, re.I)):
            return None
    elif p.get("classification")=="potential_music_opportunity": return None
    # Some conservatory pages append related announcements or site-wide news to
    # their extracted text. Do not let a vocal notice in that unrelated text turn
    # an instrument-specific course/admission page into a singer opportunity.
    if re.search(r"\b(?:basso elettrico|electric bass|bass guitar)\b", title, re.I): return None
    # A student-assistant job can mention singing in a list of supported classes.
    if re.search(r"\bcollaborazion[ei]\s+studentesch[ea]\b", title+" "+excerpt[:250], re.I):
        return None
    if INSTRUMENTAL_TITLE.search(title) and not VOICE.search(title) and not specialist(title): return None
    if len(re.findall(r"20\d\d-\d\d-\d\dT\d\d:\d\d", excerpt)) > 1: return None
    if CANCELLED.search(blob) or p.get("review_status") in {"rejected","needs_re_review"}: return None
    if len(set(p.get("application_deadline_candidates",[])))>1: return None
    stamp=p.get("extracted_at") or stamp
    deadlines=future(p.get("application_deadline_candidates",[]),today)
    events=future(p.get("classified_event_date_candidates",[]),today)
    if p.get("application_deadline_candidates") and not deadlines: return None
    if p.get("classified_event_date_candidates") and not events: return None
    kind = classify_type(blob)
    if specialist(title):
        if re.search(r"assunzione|posto di|recruitment|staff pianist",title,re.I):
            kind = "theatre_recruitment"
        elif kind == "vocal_competition":
            kind = "music_competition"
        elif kind in {"opera_role","other_vocal"}:
            kind = "music_call"
    if kind in {"vocal_competition","music_competition"}:
        events = competition_period(excerpt, events)
        if events is None or (events and deadlines and deadlines[0] > events[0]):
            return None
    if len(events)>2 or (events and deadlines and deadlines[0]>events[-1]): return None
    if not deadlines and not events: return None
    if p.get("extractor_version", 0) >= 6:
        if not deadlines or (events and deadlines[0] > events[0]): return None
        # The excerpt may end before the application instructions. Keep the actual evidence.
        proof = next((clean(m.get("evidence"), 220) for m in p.get("date_mentions", [])
                      if m.get("date") == deadlines[0] and m.get("role") == "application_deadline"), "")
        if not proof: return None
        # A cached pre-fix recommendation cutoff must not re-open an expired call.
        if REFERENCE_DUE_RE.search(proof):
            from extract_official_opportunity_pages import classify_date_mentions
            if not any(m["date"] == deadlines[0] and m["role"] == "application_deadline"
                       for m in classify_date_mentions(proof)):
                return None
        if proof not in excerpt: excerpt = excerpt + " … " + proof
    names=p.get("source_names") or []; name=clean(names[0] if names else domain,180)
    voices=[v for pat,v in VOICE_MAP if pat.search(blob)] or ["unspecified"]
    if re.search(r"\ball voices|tutte le vocalità|tutte le voci\b",blob,re.I): voices=["all_voices"]
    item={"id":ident("auto-official-opportunity",url,title),"title":title or clean(urlsplit(url).path.rsplit("/",1)[-1],240),
      "opportunity_type":kind,"disciplines":tags,"voice_types":sorted(set(voices)) if "vocal" in tags else [],
      "location":", ".join(p.get("regions") or []) or "意大利（具体地点见官方公告）",
      "source_name":name,"source_url":url,"announcement_url":url,
      "publisher_status":"official","review_status":"verified","publication_status":"published",
      "checked_at":clean(p.get("extracted_at")) or stamp,"last_verified_at":stamp,
      "evidence":[{"url":url,"excerpt":excerpt,"checked_at":stamp}],
      "title_zh":title or name,
      "notes":"申请截止日期："+("、".join(deadlines) if deadlines else "官方页面未明确")+"；活动日期："+("、".join(events) if events else "官方页面未明确")+"。年龄、费用、申请材料及具体安排以官方公告为准。"}
    if urlsplit(url).path.lower().endswith(".pdf"):
        item["official_pdf_url"] = url
    else:
        item["application_url"] = url
    if events:
        item["audition_start_at"]=datetime.fromisoformat(events[0]).replace(tzinfo=ROME).isoformat()
        item["audition_end_at"]=datetime.fromisoformat(events[-1]).replace(hour=23,minute=59,second=59,tzinfo=ROME).isoformat()
    if specialist(title):
        kind_zh = {"theatre_recruitment":"招聘", "music_competition":"比赛", "academy":"研修",
                   "conservatory_admission":"招生", "young_artist":"青年艺术家计划"}.get(kind, "招募")
        item["title_zh"] = name+" · "+labels(tags)+kind_zh+"（"+title+"）"
    if deadlines: item["application_deadline_date"]=deadlines[0]
    return item

# Match event-specific notice URLs, never a publisher homepage or listing route.
NOTICE_TOKEN = re.compile(r"(?:audizion\w*|selezion\w*|concors\w*|competition\w*|band[oi]|recruitment|premio|bando)", re.I)
NOTICE_INDEX_TOKENS = set("i il le gli avvisi bandi bando concorsi concorso audizioni audizione selezioni selezione competition competitions auditions recruitment open current closed opportunita opportunities lavori lavoro vacancies jobs di e ed per and or all archive archivio index html htm vocal opera".split())


def notice_identity(url):
    parts = urlsplit(canonical_url(url))
    pairs = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
             if not key.lower().startswith("utm_")]
    return urlunsplit(parts._replace(query=urlencode(pairs)))


def opportunity_notice_keys(item, fields=("source_url", "official_pdf_url", "announcement_url")):
    keys = set()
    for field in fields:
        url = clean(item.get(field))
        if not https(url):
            continue
        path = urlsplit(url).path.lower().rstrip("/")
        leaf = path.rsplit("/", 1)[-1]
        tokens = set(re.findall(r"[a-z0-9]+", leaf))
        if path.endswith(".pdf") or (
            len(tokens) >= 2
            and tokens - NOTICE_INDEX_TOKENS
            and any(NOTICE_TOKEN.fullmatch(token) for token in tokens)
        ):
            keys.add(notice_identity(url))
    return keys


def competition_form_key(key):
    """Unify localized routes for the same specific form, retaining its section and query."""
    parts = urlsplit(key)
    path = parts.path.rstrip("/")
    if path.startswith("/en/"):
        # Italian organizers also mark the English slug with -ing (inglese).
        path = re.sub(r"-(?:ing|eng|en)$", "", path[3:])
    elif path.startswith("/it/"):
        path = path[3:]
    return urlunsplit(parts._replace(path=path))


def exclude_curated_opportunities(candidates, published_items):
    """Do not publish a second listing or overwrite curated deadlines from extraction."""
    curated = set()
    directions = {(canonical_url(url), day)
                  for x in published_items if x.get("tracks") and x.get("review_status")=="verified"
                  for day in notice_dates(x)
                  for url in [x.get("source_url"), x.get("official_pdf_url"),
                              *(e.get("url") for e in x.get("evidence",[]) if not e.get("alternate_announcement")),
                              *(t.get("source_url") for t in x.get("tracks",[]))] if url}
    competition_forms = set()
    translations = set()
    for item in published_items:
        if (item.get("id", "").startswith("auto-") or item.get("publisher_status") != "official"
                or item.get("review_status") != "verified"
                or item.get("publication_status") not in {"published", "archived"}):
            continue
        kind = item.get("opportunity_type")
        curated.update((kind, key) for key in opportunity_notice_keys(item))
        deadline = item.get("application_deadline_date") or (item.get("application_deadline_at") or "")[:10]
        if kind in {"vocal_competition", "music_competition"} and deadline:
            # A translated slug can be unrelated to the primary path. Only an
            # explicitly checked alternate, not a shared regulation or FAQ, qualifies.
            source = clean(item.get("source_url"))
            if not item.get("tracks") and https(source):
                for proof in item.get("evidence", []):
                    url, title = clean(proof.get("url")), clean(proof.get("page_title"))
                    if (proof.get("alternate_announcement") is True and title and https(url)
                            and urlsplit(url).netloc == urlsplit(source).netloc and urlsplit(url).path.strip("/")
                            and proof.get("verified_deadline_date") == deadline
                            and re.fullmatch(r"[a-f0-9]{64}", proof.get("content_sha256") or "")):
                        translations.add((kind, notice_identity(url), deadline, title))
            for key in opportunity_notice_keys(item, ("application_url",)):
                if re.search(r"(?:domanda-di-ammissione|entry-form|application-form|modulo-di-iscrizione)",
                             urlsplit(key).path, re.I):
                    competition_forms.add((kind, competition_form_key(key), deadline))

    def is_duplicate(item):
        if (canonical_url(item["source_url"]),item.get("application_deadline_date")) in directions:
            return True
        if (item.get("opportunity_type"), notice_identity(item["source_url"]),
                item.get("application_deadline_date"), clean(item.get("title"))) in translations:
            return True
        # The candidate primary URL is its identity. A linked regulation can
        # be shared by distinct notices, roles or voice-specific forms.
        keys = opportunity_notice_keys(item, ("source_url",))
        # A specific entry form is not a second competition. Generic sign-up
        # pages, shared forms for different sections and later editions stay independent.
        if any((item.get("opportunity_type"), competition_form_key(key),
                item.get("application_deadline_date")) in competition_forms for key in keys):
            return True
        primary = clean(item.get("source_url"))
        if keys and urlsplit(primary).path.lower().endswith(".pdf"):
            for field in ("announcement_url", "application_url"):
                link = clean(item.get(field))
                if (https(link) and notice_identity(link) not in keys
                        and not urlsplit(link).path.lower().endswith(".pdf")
                        and (field == "application_url" or opportunity_notice_keys(item, (field,)))):
                    return False
        return any((item.get("opportunity_type"), key) in curated for key in keys)

    return [item for item in candidates if not is_duplicate(item)]


def merge(path,incoming,keyfn,today=None,cancelled=()):
    doc=json.loads(path.read_text(encoding="utf-8")); items=doc.get("items",[])
    index={keyfn(x):i for i,x in enumerate(items)}
    added=updated=0
    for new in incoming:
        key=keyfn(new)
        if key in index:
            i=index[key]; old=items[i]; merged={**new,**old}
            if old.get("publication_status")=="archived" or old.get("deadline_conflict") or old.get("tracks"): continue
            if old.get("checked_at","") > new.get("checked_at",""): continue
            if not old.get("id","").startswith("auto-") and old.get("review_status")=="verified":
                # Preserve curated title, eligibility and time precision.
                merged=dict(old)
                if new.get("application_deadline_date") and (old.get("application_deadline_date") or (old.get("application_deadline_at") or "")[:10]) != new["application_deadline_date"]:
                    continue
            if old.get("id","").startswith("auto-"):
                if new.get("disciplines") and not old.get("tracks"):
                    merged["disciplines"]=new["disciplines"]
                for k in ("application_deadline_date","start_at","end_at","audition_start_at","audition_end_at"):
                    if k in new and not (k=="application_deadline_date" and old.get("application_deadline_at")):
                        merged[k]=new[k]
            evidence_by_key = {
                (canonical_url(row.get("url", "")), clean(row.get("excerpt"), 2000)): row
                for row in old.get("evidence", []) + new.get("evidence", [])
                if row.get("url")
            }
            merged["evidence"] = list(evidence_by_key.values())
            if len(evidence_by_key)==len(old.get("evidence",[])):
                merged["evidence"]=old["evidence"]
            if old.get("application_deadline_at"):
                merged.pop("application_deadline_date",None)
            if merged==old: continue
            merged["last_verified_at"]=new["last_verified_at"]
            if new.get("checked_at"): merged["checked_at"]=new["checked_at"]
            items[i]=merged; updated+=1
        else: items.append(new); index[key]=len(items)-1; added+=1
    if today:
        for row in items:
            if row.get("publication_status")!="published": continue
            end=row.get("end_at") or row.get("performance_end_at") or row.get("performance_end_date") or row.get("audition_end_at")
            deadline=last_deadline(row)
            if "opportunity_type" not in row:
                # A dated course remains visible after registration closes.
                # Without a session date, the application deadline is the only known cutoff.
                end = end or row.get("start_at")
                if end: deadline = None
            auto_cancelled = row.get("id","").startswith("auto-") and keyfn(row) in cancelled
            if auto_cancelled or any(past_local_day(row,v,today) for v in (end,deadline)):
                row["publication_status"]="archived"
                updated+=1
    if added or updated:
        doc["items"]=items; doc["updated_at"]=now()
        path.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return added,updated

def official_domains():
    endpoints=json.loads(ENDPOINTS.read_text(encoding="utf-8"))
    domains={clean(x.get("domain")).lower().removeprefix("www.") for x in endpoints.get("sources",[]) if x.get("domain")}
    if OPPORTUNITY_SEED_FILE.exists():
        seed_doc=json.loads(OPPORTUNITY_SEED_FILE.read_text(encoding="utf-8"))
        # A registered directory enables discovery only, even if a crawler also lists its domain.
        monitor_only = set()
        for source in seed_doc.get("sources", []):
            domain = clean(source.get("domain")).lower().removeprefix("www.")
            if not domain:
                continue
            if source.get("monitor_only"):
                monitor_only.add(domain)
            else:
                domains.add(domain)
        domains.difference_update(monitor_only)
    return domains


def run(today=None):
    today=today or datetime.now(ROME).date(); stamp=now()
    mcd=json.loads(MC_CANDIDATES.read_text(encoding="utf-8"))
    existing_courses=json.loads(MASTERCLASSES.read_text(encoding="utf-8")).get("items",[])
    mcs=publishable_masterclasses(mcd.get("items",[]),existing_courses,today,stamp)
    reviews=json.loads(PAGE_REVIEWS.read_text(encoding="utf-8"))
    domains=official_domains()
    existing_opportunities=json.loads(OPPORTUNITIES.read_text(encoding="utf-8")).get("items",[])
    watch = PAGE_REVIEWS.with_name("italy_catalog_watch.json")
    alerts = json.loads(watch.read_text(encoding="utf-8")).get("records",[]) if watch.exists() else []
    held_urls = {canonical_url(url) for row in alerts if row.get("hold") or row.get("needs_confirmation") for url in row.get("urls",[])}
    # Ambiguous evidence is a review task, not authorization to rewrite or cancel a listing.
    mcs = [row for row in mcs if canonical_url(row["source_url"]) not in held_urls]
    extracted=[r for p in reviews.get("pages",[]) if (r:=opportunity(p,domains,today,stamp))]
    opps=exclude_curated_opportunities(
        [x for x in extracted if canonical_url(x["source_url"]) not in held_urls], existing_opportunities)
    def key(x):
        return canonical_url(x.get("source_url","")),clean(x.get("title")).casefold()
    cancelled={(canonical_url(p.get("final_url") or p["url"]),clean(p.get("title")).casefold())
               for p in reviews["pages"] if p.get("fetch_status")=="ok" and
               canonical_url(p.get("final_url") or p["url"]) not in held_urls and
               not p.get("monitor_only") and not p.get("extraction_status","").startswith("pdf_ocr") and
               p.get("review_status") not in {"rejected","needs_re_review"} and
               host(p.get("final_url") or p["url"]) in domains and CANCELLED.search(p.get("content_excerpt","")[:300])}
    courses=existing_courses
    linked={canonical_url(e["url"]) for x in courses if not x["id"].startswith("auto-") for e in x["evidence"]}
    mcs=[x for x in mcs if canonical_url(x["source_url"]) not in linked]
    ma,mu=merge(MASTERCLASSES,mcs,key,today)
    oa,ou=merge(OPPORTUNITIES,opps,key,today,cancelled)
    result={"eligible_masterclasses":len(mcs),"masterclasses_added":ma,"masterclasses_refreshed":mu,
      "eligible_opportunities":len(opps),"opportunities_added":oa,"opportunities_refreshed":ou,"checked_at":stamp}
    print(json.dumps(result,ensure_ascii=False,indent=2)); return result

if __name__=="__main__": run()
