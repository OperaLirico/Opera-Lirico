"""Applicant disciplines. A performer supplied by the organizer is not an applicant."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo
import unicodedata

LABELS = {"vocal": "声乐", "opera_coaching": "艺术指导", "collaborative_piano": "合作钢琴", "piano": "钢琴"}
# Prefer the specific title/role to page-wide mentions of repertoire, staff or prerequisites.
RULES = {
    "opera_coaching": r"maestr[ae] (?:collaboratric[ei](?! pianistic)|sostitut[ae]|preparatric[ei])|maestr[oi] (?:collaborator[ei](?! pianistic)|sostitut[oi])|repetiteurs?|(?:opera|vocal) coach(?:es|ing)?|maestr[oi] preparator[ei]",
    "collaborative_piano": r"pianist[aei] (?:accompagnator[ei]|collaborator[ei]|accompagnatric[ei]|collaboratric[ei])|collaboratric[ei] pianistic(?:a|he)|pianist[aei] di accompagnamento|collaborator[ei] pianistic[oi]|accompagnamento pianistico|accompagnator[ei] al pianoforte|collaborative pianist[s]?|collaborative piano|accompanists?|staff pianists?|pianoforte (?:a )?(?:4|quattro) mani",
    "piano": r"pianoforte|pianist[aei] solist[aei]|recital pianistic[oi]|cors[oi] pianistic[oi]|piano intensive|concors[oi] (?:internazional[ei] )?pianistic[oi]|perfezionamento pianistico|accademia pianistica|piano (?:solo|competition|master ?class|academy|festival|program(?:me)?|performance)|young pianist[s]? program(?:me)?|solo piano|master ?class (?:for |di )?piano",
    "vocal": r"cantant[ei]|singers?|canto(?: lirico)?|singing|vocal(?:ists?)?|voice|artisti del coro|sopran[oi]s?|mezzosopran[oi]|contralt[oi]|tenor[ei]?s?|bariton[oe]s?|bass[oi]",
}
# Match the advertised role first. Korrepetition denotes coaching, while
# Liedbegleitung identifies a pianist working in a song duo.
RULES["opera_coaching"] += (
    r"|korrepetition|korrepetitor(?:in|en|innen)?|solorepetitor(?:in|en|innen)?|"
    r"chef(?:fe|·fe)?s? de chant|vocal coaching|opera repetiteurs?|rehearsal pianists?")
RULES["collaborative_piano"] += (
    r"|klavier ?kammermusik|piano chamber music|musique de chambre (?:profil recherche )?pianiste|liedbegleitung|liedbegleiter(?:in|innen)?|klavierbegleiter(?:in|innen)?|"
    r"chant piano|liedduos?|gesang und klavier im duo|pianistes? accompagnat(?:eurs?|rices?)|"
    r"accompagnement (?:au piano|pianistique)|piano accompaniment|accompanying pianists?")
RULES["piano"] += (
    r"|klavier|klaviersolo|klaviermeisterkurs(?:e)?|klavierwettbewerb(?:e)?|"
    r"(?:master ?class|stage|concours|cours|academie)(?: international[e]?)? (?:de |pour )?piano|"
    r"piano (?:summer school|course|concerto competition)|summer school for pianists")
RULES["vocal"] += (
    r"|gesang|gesangs(?:kurs|wettbewerb|meisterkurs)|opern?gesang|sanger(?:in|innen)?|sanger[:*]innen|"
    r"chant(?: lyrique| baroque)?|chanteu(?:rs?|ses?)|artistes? (?:lyriques?|des ch(?:œ|oe)urs)|barytons?|song recital")
COURSE_TERMS = r"meisterkurse?|meisterklasse[n]?|sommerakademie|klaviermeisterkurs|gesangsmeisterkurs|stage de (?:piano|chant)|cours de ma[iî]tre|acad[eé]mie de (?:chant|piano)|(?:piano )?summer school"
CALL_TERMS = r"bewerbungsfrist|professorship|vorsingen|wettbewerb|ausschreibung|bewerbungsschluss|anmeldeschluss|concours|candidatures?|inscriptions?|auditions?"
SUPPLIED = re.compile(
    r"\b(?:mit (?:klavierbegleitung|korrepetition)|avec (?:un[e]? )?(?:pianiste accompagnat(?:eur|rice)|accompagnement au piano)|"
    r"(?:klavierbegleiter(?:in)?|korrepetitor(?:in)?|korrepetition) (?:wird gestellt|vorhanden|steht zur verfugung)|"
    r"pianiste accompagnat(?:eur|rice) (?:est |sera )?(?:fourni[e]?|mis[e]? a disposition)|"
    r"(?:collaborative|accompanying) pianist (?:will be |is )?(?:provided|available))\b")
PATTERNS = {key: re.compile(r"\b(?:" + rule + r")\b") for key, rule in RULES.items()}
SUPPORT = re.compile(r"\b(?:con|incluso|compreso|fornito|disponibile|previsto|a disposizione) (?:un[ao]? )?(?:pianist[aei] accompagnat(?:or[ei]|ric[ei])|accompagnamento pianistico)\b|"
                     r"\b(?:pianist[aei] accompagnat(?:or[ei]|ric[ei])|accompagnamento pianistico) (?:e |sara |viene )?(?:fornit[oa]|mess[oa] a disposizione|a disposizione|inclus[oa]|compres[oa]|disponibile|su richiesta)\b|"
                     r"\b(?:with|con|including) (?:an? |un )?(?:pianista accompagnatore|accompanist|pianoforte)|"
                     r"\b(?:staff pianist|accompanist|pianista accompagnatore|pianoforte) (?:will be |is )?(?:provided|available|a disposizione|fornito)|"
                     r"\b(?:classe di maestro collaboratore|diploma (?:in|di) pianoforte|pianoforte jazz|basso elettrico|contrabbasso)\b")


def identify(label):
    text = ''.join(c for c in unicodedata.normalize("NFKD", label.casefold()) if not unicodedata.combining(c))
    text = SUPPORT.sub(" ", SUPPLIED.sub(" ", re.sub(r"[-–—_\s]+", " ", text)))
    text = re.sub(r"\b(liedduos? aus gesang und )klavier\b", r"\1", text)
    if re.search(r"\bcantanti esterni\b",text) and "supporto della didattica" in text:
        return ["vocal"]
    # Chant-piano names both members of the duo. Consume the phrase
    # before the piano rule sees the instrument as a solo opening.
    found = {"vocal"} if re.search(r"\bchant piano\b", text) else set()
    for key, pattern in PATTERNS.items():
        if pattern.search(text):
            found.add(key)
            text = pattern.sub(" ", text)
            # Do not count the instrument inside the name of a position twice.
            if key == "opera_coaching":
                text = re.sub(r"\bal pianoforte\b", "", text)
    return [key for key in LABELS if key in found]


def specialist(label):
    return any(d != "vocal" for d in identify(label))


def disciplines(title, vocal_signal):
    ids = identify(title)
    return ids or (["vocal"] if vocal_signal else [])


def labels(ids):
    return "、".join(LABELS[d] for d in ids)


def last_deadline(record):
    common = record.get("application_deadline_at") or record.get("application_deadline_date")
    return max((t.get("application_deadline_at") or t.get("application_deadline_date") or common or ""
                for t in record.get("tracks", [])), default=common)


def notice_dates(record):
    """Match both the displayed local day and explicit time zones in primary evidence."""
    days = set()
    quotes = " ".join(e.get("excerpt", "") for e in record.get("evidence", []))
    for entry in [record, *record.get("tracks", [])]:
        cutoff = entry.get("application_deadline_at") or entry.get("application_deadline_date")
        if not cutoff:
            continue
        days.add(cutoff[:10])
        if "T" not in cutoff:
            continue
        value = datetime.fromisoformat(cutoff)
        for label, zone in (("GMT", "UTC"), ("UTC", "UTC"), ("PDT", "America/Los_Angeles")):
            if value.tzinfo and re.search(r"\b" + label + r"\b", quotes):
                days.add(value.astimezone(ZoneInfo(zone)).date().isoformat())
    return days


def past_local_day(record, value, today):
    if not value:
        return False
    if not record.get("timezone"):
        return value[:10] < today.isoformat()
    zone = ZoneInfo(record["timezone"])
    local = datetime.now(zone).date() if today == datetime.now(ZoneInfo("Europe/Rome")).date() else today
    cutoff = datetime.fromisoformat(value)
    return (cutoff.astimezone(zone) if cutoff.tzinfo else cutoff).date() < local
