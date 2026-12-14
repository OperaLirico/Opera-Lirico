#!/usr/bin/env python3
"""Automatically publish announced vocal events from verified organiser-owned pages."""
from __future__ import annotations
import hashlib, json, re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from discover_masterclasses import canonical_url, has_future_date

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
OPPORTUNITY=re.compile(r"\b(audizion\w*|selezion\w*|concorso|competizion\w*|competition|competitions|bando|call for|young artist|academy|ruolo|ruoli|cantanti esterni)\b",re.I)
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

def masterclass(c,today,stamp):
    url=canonical_url(c.get("source_url","")); title=clean(c.get("title_hint"),240)
    excerpt=clean(c.get("evidence_excerpt"),2000)
    context=[clean(x,500) for x in c.get("date_context",[]) if clean(x)]
    signals=[clean(x,100) for x in c.get("date_signals",[]) if clean(x)]
    blob=" ".join([title,excerpt,*context])
    if c.get("publisher_status")!="official" or c.get("source_type")!="organizer": return None
    if not https(url) or len(title)<8 or len(excerpt)<80 or not context: return None
    if not MASTERCLASS.search(blob) or not VOICE.search(blob): return None
    if not has_future_date(" ".join([title,*signals,*context]),today=today): return None
    name=clean(c.get("source_name"),180); cid=clean(c.get("candidate_id"),40)
    if not name or not cid: return None
    return {"id":ident("auto-masterclass",cid,url),"title":title,"source_name":name,"source_url":url,
      "publisher_status":"official","review_status":"verified","publication_status":"published",
      "checked_at":clean(c.get("checked_at")) or stamp,"last_verified_at":stamp,
      "evidence":[{"url":url,"excerpt":excerpt,"checked_at":stamp}],
      "title_zh":title,"description_zh":"主办方官方页面已公布该声乐大师班/课程信息，系统据此自动收录。日期与课程安排线索："+ "；".join(context[:4])+"。费用、资格、教师及报名方式等未明确字段，请以主办方公告为准。",
      "date_label_zh":"；".join(context[:3])[:600],"focus_zh":"声乐大师班 / 课程信息","fee_label_zh":"以主办方官方公告为准"}

def classify_type(blob):
    """Classify the event itself, not the institution named in the announcement.

    Conservatorio is often the organiser of an opera audition; its presence alone
    must never turn a casting call into an admissions notice.
    """
    text = clean(blob, 5000)
    if re.search(r"\b(concorso|competition|competizione)\b", text, re.I):
        return "vocal_competition"
    if re.search(r"\b(choir|coro|corale)\b", text, re.I):
        return "choir"

    admission = re.search(
        r"\b(ammission\w*|admission\w*|iscrizion\w*|enrolment|enrollment|"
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
    if admission:
        return "conservatory_admission"
    if audition:
        return "opera_role"
    if re.search(r"\b(young artist|academy|accademia)\b", text, re.I):
        return "young_artist"
    return "other_vocal"
def opportunity(p,domains,today,stamp):
    url=clean(p.get("final_url") or p.get("url"),2000); domain=host(url)
    title=clean(p.get("title"),300); excerpt=clean(p.get("content_excerpt"),2000); blob=title+" "+excerpt
    if REFERENCE_ONLY_PAGE.search(url) or REFERENCE_ONLY_PAGE.search(title): return None
    if p.get("fetch_status")!="ok" or p.get("classification")!="potential_vocal_opportunity": return None
    if not https(url) or domain not in domains or len(excerpt)<120: return None
    if not OPPORTUNITY.search(blob) or not VOICE.search(blob): return None
    # Some conservatory pages append related announcements or site-wide news to
    # their extracted text. Do not let a vocal notice in that unrelated text turn
    # an instrument-specific course/admission page into a singer opportunity.
    if INSTRUMENTAL_TITLE.search(title) and not VOICE.search(title): return None
    deadlines=future(p.get("application_deadline_candidates",[]),today)
    events=future(p.get("classified_event_date_candidates",[]),today)
    if not deadlines and not events: return None
    names=p.get("source_names") or []; name=clean(names[0] if names else domain,180)
    voices=[v for pat,v in VOICE_MAP if pat.search(blob)] or ["unspecified"]
    if re.search(r"\ball voices|tutte le vocalità|tutte le voci\b",blob,re.I): voices=["all_voices"]
    item={"id":ident("auto-official-opportunity",url,title),"title":title or clean(urlsplit(url).path.rsplit("/",1)[-1],240),
      "opportunity_type":classify_type(blob),"voice_types":sorted(set(voices)),
      "location":", ".join(p.get("regions") or []) or "意大利（具体地点见官方公告）",
      "source_name":name,"source_url":url,"announcement_url":url,
      "publisher_status":"official","review_status":"verified","publication_status":"published",
      "checked_at":clean(p.get("extracted_at")) or stamp,"last_verified_at":stamp,
      "evidence":[{"url":url,"excerpt":excerpt,"checked_at":stamp}],
      "title_zh":title or name,
      "notes":"官方机构页面明确发布了声乐相关机会，系统自动收录。申请截止日期："+("、".join(deadlines) if deadlines else "官方页面未明确")+"；活动日期："+("、".join(events) if events else "官方页面未明确")+"。年龄、费用、申请材料及具体安排以官方公告为准。"}
    if urlsplit(url).path.lower().endswith(".pdf"):
        item["official_pdf_url"] = url
    else:
        item["application_url"] = url
    if deadlines: item["application_deadline_date"]=deadlines[0]
    return item

def merge(path,incoming,keyfn):
    doc=json.loads(path.read_text(encoding="utf-8")); items=doc.get("items",[])
    index={keyfn(x):i for i,x in enumerate(items)}
    added=updated=0
    for new in incoming:
        key=keyfn(new)
        if key in index:
            i=index[key]; old=items[i]; merged={**new,**old}
            merged["last_verified_at"]=new["last_verified_at"]
            evidence_by_key = {
                (canonical_url(row.get("url", "")), clean(row.get("excerpt"), 2000)): row
                for row in old.get("evidence", []) + new.get("evidence", [])
                if row.get("url")
            }
            merged["evidence"] = list(evidence_by_key.values())
            if old.get("publication_status")=="archived": merged["publication_status"]="archived"
            items[i]=merged; updated+=1
        else: items.append(new); index[key]=len(items)-1; added+=1
    if added or updated:
        doc["items"]=items; doc["updated_at"]=now()
        path.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return added,updated

def official_domains():
    endpoints=json.loads(ENDPOINTS.read_text(encoding="utf-8"))
    domains={clean(x.get("domain")).lower().removeprefix("www.") for x in endpoints.get("sources",[]) if x.get("domain")}
    if OPPORTUNITY_SEED_FILE.exists():
        seed_doc=json.loads(OPPORTUNITY_SEED_FILE.read_text(encoding="utf-8"))
        domains.update(clean(x.get("domain")).lower().removeprefix("www.") for x in seed_doc.get("sources",[]) if x.get("domain"))
    return domains


def run(today=None):
    today=today or datetime.now(ROME).date(); stamp=now()
    mcd=json.loads(MC_CANDIDATES.read_text(encoding="utf-8"))
    mcs=[r for c in mcd.get("items",[]) if (r:=masterclass(c,today,stamp))]
    reviews=json.loads(PAGE_REVIEWS.read_text(encoding="utf-8"))
    domains=official_domains()
    opps=[r for p in reviews.get("pages",[]) if (r:=opportunity(p,domains,today,stamp))]
    ma,mu=merge(MASTERCLASSES,mcs,lambda x:(canonical_url(x.get("source_url","")),clean(x.get("title")).casefold()))
    oa,ou=merge(OPPORTUNITIES,opps,lambda x:(canonical_url(x.get("source_url","")),clean(x.get("title")).casefold()))
    result={"eligible_masterclasses":len(mcs),"masterclasses_added":ma,"masterclasses_refreshed":mu,
      "eligible_opportunities":len(opps),"opportunities_added":oa,"opportunities_refreshed":ou,"checked_at":stamp}
    print(json.dumps(result,ensure_ascii=False,indent=2)); return result

if __name__=="__main__": run()
