#!/usr/bin/env python3
"""Discover new Italian vocal-opportunity leads through public search-index RSS.

This is a discovery layer, not a publisher-verification or auto-publication path.
It deliberately stores leads separately from the production opportunity database.
"""
from __future__ import annotations

import argparse
import unicodedata
from collections import Counter
import social_sources
from disciplines import identify, specialist
from email.utils import parsedate_to_datetime
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, date, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "data" / "italy_discovery_leads.json"
SEED_FILE = ROOT / "data" / "italian_conservatory_seeds.json"
MUSIC_NETWORK_SEED_FILE = ROOT / "data" / "italian_music_network_seeds.json"
BASE_URL = "https://news.google.com/rss/search"
TIMEOUT = 25
DELAY_SECONDS = 1.0
REGION_BATCH_SIZE = 7
INSTITUTION_BATCH_SIZE = 4
MUSIC_NETWORK_BATCH_SIZE = 10
RECENCY_DAYS = 365
MAX_LEADS = 2500

REGIONS = [
    "Abruzzo", "Basilicata", "Calabria", "Campania", "Emilia-Romagna",
    "Friuli-Venezia Giulia", "Lazio", "Liguria", "Lombardia", "Marche",
    "Molise", "Piemonte", "Puglia", "Sardegna", "Sicilia", "Toscana",
    "Trentino-Alto Adige", "Umbria", "Valle d'Aosta", "Veneto",
]
REGION_ALIASES = {
    "Abruzzo": ["Abruzzo", "L'Aquila", "Pescara", "Teramo", "Chieti"],
    "Basilicata": ["Basilicata", "Potenza", "Matera"],
    "Calabria": ["Calabria", "Catanzaro", "Cosenza", "Reggio Calabria", "Crotone", "Vibo Valentia"],
    "Campania": ["Campania", "Napoli", "Avellino", "Benevento", "Caserta", "Salerno"],
    "Emilia-Romagna": ["Emilia-Romagna", "Bologna", "Parma", "Modena", "Ferrara", "Ravenna", "Rimini", "Piacenza", "Reggio Emilia", "Forlì", "Cesena"],
    "Friuli-Venezia Giulia": ["Friuli-Venezia Giulia", "Trieste", "Udine", "Gorizia", "Pordenone"],
    "Lazio": ["Lazio", "Roma", "Latina", "Frosinone", "Viterbo", "Rieti"],
    "Liguria": ["Liguria", "Genova", "La Spezia", "Savona", "Imperia"],
    "Lombardia": ["Lombardia", "Milano", "Brescia", "Bergamo", "Como", "Cremona", "Mantova", "Pavia", "Monza", "Varese"],
    "Marche": ["Marche", "Ancona", "Pesaro", "Urbino", "Macerata", "Fermo", "Ascoli Piceno"],
    "Molise": ["Molise", "Campobasso", "Isernia"],
    "Piemonte": ["Piemonte", "Torino", "Alessandria", "Cuneo", "Novara", "Asti", "Vercelli"],
    "Puglia": ["Puglia", "Bari", "Lecce", "Foggia", "Taranto", "Brindisi", "Andria"],
    "Sardegna": ["Sardegna", "Cagliari", "Sassari", "Nuoro", "Oristano", "Olbia"],
    "Sicilia": ["Sicilia", "Palermo", "Catania", "Messina", "Trapani", "Siracusa", "Agrigento", "Ragusa", "Alcamo"],
    "Toscana": ["Toscana", "Firenze", "Siena", "Pisa", "Lucca", "Arezzo", "Livorno", "Grosseto", "Prato", "Pistoia", "Massa", "Carrara", "Maremma", "Amiata"],
    "Trentino-Alto Adige": ["Trentino-Alto Adige", "Trentino", "Alto Adige", "Südtirol", "Trento", "Bolzano", "Rovereto", "Merano"],
    "Umbria": ["Umbria", "Perugia", "Terni", "Spoleto", "Assisi"],
    "Valle d'Aosta": ["Valle d'Aosta", "Val d'Aosta", "Aosta"],
    "Veneto": ["Veneto", "Venezia", "Mestre", "Verona", "Padova", "Vicenza", "Treviso", "Rovigo", "Belluno"],
}
VOCAL_TERMS = (
    '"masterclass canto" OR "masterclass canto lirico" OR "corso di canto" '
    'OR "canto lirico" OR "cantanti lirici" OR "audizione canto" '
    'OR "audizioni cantanti" OR "opera studio" OR "accademia lirica" '
    'OR "cantante lirico"'
)
SOCIAL_TERMS = (
    'site:instagram.com ("masterclass canto" OR "canto lirico" OR '
    '"cantanti lirici" OR "audizioni" OR "opera studio") Italia'
)
NATIONAL_TERMS = (
    '"masterclass canto lirico" OR "masterclass internazionale di canto" '
    'OR "corso di perfezionamento vocale" OR "audizioni cantanti lirici" '
    'OR "opera studio" OR "accademia lirica"'
)
VOCAL_RE = re.compile(
    r"canto|cantant|soprano|mezzosoprano|contralto|tenore|baritono|basso|"
    r"artisti del coro|audizioni coro|vocal|voice|opera studio|accademia lirica|opera singer|cantante liric",
    re.I,
)
EXPLICIT_VOICE_RE = re.compile(
    r"canto|cantant|soprano|mezzosoprano|contralto|tenore|baritono|basso|"
    r"artisti del coro|audizioni coro|vocal|voice|opera singer|cantante liric|opera studio|accademia lirica", re.I,
)
INSTRUMENTAL_ONLY_RE = re.compile(
    r"violino|violin|viola(?!ce)|violoncello|cello|pianoforte|piano|flauto|"
    r"clarinetto|oboe|fagotto|tromba|trombone|corno|arpa|chitarra|percussioni", re.I,
)
MASTERCLASS_RE = re.compile(r"master.?class|corso di canto|perfezionamento|vocal course|voice intensive|workshop|stage di canto|laboratorio vocale", re.I)
AUDITION_RE = re.compile(r"ricerca cantanti|sostituzione urgente|audizion|audition|casting|selezion|concorso|competition|open call", re.I)
OPPORTUNITY_SIGNAL_RE = re.compile(r"ricerca cantanti|sostituzione urgente|assunzione|bando|ammission|iscrizion|audizion|audition|casting|selezion|concorso|competition|open call|master.?class|master on line|workshop|stage di canto|laboratorio vocale|vocal workshop|borsa|premio|prova di ammissione|esame di ammissione", re.I)
ITALIAN_MONTHS = {name: index for index, name in enumerate(("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"), start=1)}
FACULTY_ADMIN_RE = re.compile(r"graduatoria d[’\u0027]istituto|docenza|incarico di insegnamento|personale docente|bando docenti|concorso pubblico.{0,100}docent|docente AFAM|profilo di docente|reclutamento.{0,80}docent|posti?.{0,40}docent", re.I)
SOCIAL_HOST_RE = re.compile(r"(^|\.)instagram\.com$|(^|\.)facebook\.com$|(^|\.)tiktok\.com$", re.I)
BROADCAST_TV_RE = re.compile(
    r"x\s*factor|italia['’]s got talent|the voice (?:of italy|italia)|"
    r"talent show|reality show|audizioni televisive|xfactorrewatch",
    re.I,
)


def now_iso() -> str:
    return datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds")


def with_recency(query: str, days: int = RECENCY_DAYS, today: date | None = None) -> str:
    if days < 1:
        raise ValueError("days must be positive")
    reference_day = today or datetime.now(ZoneInfo("Europe/Rome")).date()
    cutoff = (reference_day - timedelta(days=days)).isoformat()
    return f"{query} after:{cutoff}"


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def host_of(url: str) -> str:
    try:
        return (urllib.parse.urlparse(url).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def resolve_region(title: str, description: str) -> tuple[str, str]:
    """Assign a region only when the result itself contains a regional/city clue."""
    text = f" {title} {description} ".casefold()
    matches = []
    for region, aliases in REGION_ALIASES.items():
        for alias in aliases:
            pattern = rf"(?<!\w){re.escape(alias.casefold())}(?!\w)"
            if re.search(pattern, text):
                matches.append(region)
                break
    if len(matches) == 1:
        return matches[0], "title_or_description_match"
    if len(matches) > 1:
        return "unverified", "multiple_region_matches"
    return "unverified", "no_location_match"


def classify(title: str, description: str, source_url: str) -> tuple[str, str]:
    text = f"{title} {description}"
    host = host_of(source_url)
    publisher_type = "social_media" if SOCIAL_HOST_RE.search(host) else "web"
    if MASTERCLASS_RE.search(text):
        return "masterclass", publisher_type
    if AUDITION_RE.search(text):
        return "audition_or_competition", publisher_type
    return "vocal_opportunity_or_event", publisher_type


def freshness_status(published_at: str) -> str:
    if not published_at:
        return "unknown"
    try:
        published = parsedate_to_datetime(published_at)
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - published.astimezone(timezone.utc)
        return "stale" if age > timedelta(days=365) else "recent"
    except (TypeError, ValueError, OverflowError):
        return "unknown"


def extract_event_dates(text: str) -> list[str]:
    """Extract explicit Italian/numeric dates from a result title and snippet."""
    found: set[str] = set()
    for match in re.finditer(r"(?<!\d)(20\d{2})-(0?[1-9]|1[0-2])-([0-2]?\d|3[01])(?!\d)", text or ""):
        try:
            found.add(date(int(match.group(1)), int(match.group(2)), int(match.group(3))).isoformat())
        except ValueError:
            continue
    for match in re.finditer(r"(?<!\d)([0-3]?\d)[./-]([01]?\d)[./-](20\d{2})(?!\d)", text or ""):
        try:
            found.add(date(int(match.group(3)), int(match.group(2)), int(match.group(1))).isoformat())
        except ValueError:
            continue
    month_pattern = "|".join(ITALIAN_MONTHS)
    pattern = rf"(?<!\d)([0-3]?\d)(?:\s*(?:e|al|,|/|–|-)\s*([0-3]?\d))?\s+(?:di\s+)?({month_pattern})\s+(20\d{{2}})(?!\d)"
    for match in re.finditer(pattern, text or "", re.I):
        month = ITALIAN_MONTHS[match.group(3).casefold()]
        year = int(match.group(4))
        for day_value in (match.group(1), match.group(2)):
            if not day_value:
                continue
            try:
                found.add(date(year, month, int(day_value)).isoformat())
            except ValueError:
                continue
    return sorted(found)


def event_date_status(event_dates: list[str], today: date | None = None) -> str:
    if not event_dates:
        return "unknown"
    reference_day = today or datetime.now(ZoneInfo("Europe/Rome")).date()
    parsed = []
    for value in event_dates:
        try:
            parsed.append(date.fromisoformat(value))
        except (TypeError, ValueError):
            continue
    if not parsed:
        return "unknown"
    return "contains_future_date" if any(value >= reference_day for value in parsed) else "past_dates_only"


def parse_feed(xml_text: str, region: str, query_label: str, discovered_at: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    items: list[dict] = []
    for node in root.findall("./channel/item"):
        title = clean(node.findtext("title", default=""))
        description = clean(re.sub(r"<[^>]+>", " ", node.findtext("description", default="")))
        source_node = node.find("source")
        source_name = clean(source_node.text if source_node is not None and source_node.text else "")
        source_url = source_node.attrib.get("url", "") if source_node is not None else ""
        article_url = clean(node.findtext("link", default=""))
        published = clean(node.findtext("pubDate", default=""))
        platform = social_sources.network(host_of(source_url))
        if query_label.startswith("social:") and not platform:
            continue
        if platform:
            title = unicodedata.normalize("NFKC", title)
            description = unicodedata.normalize("NFKC", description)
        combined_text = f"{title} {description}"
        target = specialist(title)
        if not title or not article_url or not (target or VOCAL_RE.search(combined_text)):
            continue
        # Exclude entertainment-show clips and generic hearings misread as singer auditions.
        if BROADCAST_TV_RE.search(combined_text):
            continue
        if AUDITION_RE.search(combined_text) and not target and not EXPLICIT_VOICE_RE.search(combined_text):
            continue
        # A generic masterclass label must not pull in instrumental-only courses.
        if INSTRUMENTAL_ONLY_RE.search(combined_text) and not target and not EXPLICIT_VOICE_RE.search(combined_text):
            continue
        category, publisher_type = classify(title, description, source_url)
        if target and category == "vocal_opportunity_or_event":
            category = "music_opportunity_or_event"
        has_opportunity_signal = bool(OPPORTUNITY_SIGNAL_RE.search(combined_text))
        is_institution_query = query_label.startswith(("institution:", "music_network:"))
        if FACULTY_ADMIN_RE.search(combined_text):
            if is_institution_query:
                category = "institutional_vocal_reference"
            else:
                continue
        elif not has_opportunity_signal:
            if is_institution_query:
                category = "institutional_vocal_reference"
            else:
                # A vocal biography, profile or generic news item is not an application opportunity.
                continue
        event_region, region_confidence = resolve_region(title, description)
        event_dates = extract_event_dates(combined_text)
        items.append({
            "disciplines": identify(title),
            "title": title,
            "description": description[:1200],
            "region": event_region,
            "region_confidence": region_confidence,
            "query_region": region,
            "query_regions": [region],
            "category": category,
            "publisher_name": source_name,
            "publisher_url": source_url,
            "publisher_domain": host_of(source_url),
            "publisher_type": publisher_type,
            "article_url": article_url,
            "published_at_source": published,
            "freshness_status": freshness_status(published),
            "event_date_candidates": event_dates,
            "event_date_status": event_date_status(event_dates),
            "discovered_at": discovered_at,
            "discovered_by": "google_news_rss",
            "discovery_query": query_label,
            "review_status": "pending_source_verification",
            "publication_status": "not_publishable",
        })
    return items


def fetch_feed(query: str) -> str:
    params = urllib.parse.urlencode({"q": query, "hl": "it", "gl": "IT", "ceid": "IT:it"})
    request = urllib.request.Request(
        f"{BASE_URL}?{params}",
        headers={"User-Agent": "OperaLab-Discovery/1.0 (+https://operalirico.github.io/Opera-Lirico/)"},
    )
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return response.read().decode("utf-8", errors="replace")
        except Exception as exc:
            last_error = exc
            if getattr(exc, "code", None) == 429 and attempt < 2:
                time.sleep(12 * (attempt + 1))
                continue
            if attempt < 2 and getattr(exc, "code", None) in (500, 502, 503, 504):
                time.sleep(4 * (attempt + 1))
                continue
            raise
    raise last_error


def merge_leads(existing: list[dict], incoming: list[dict]) -> tuple[list[dict], int]:
    by_url = {item.get("article_url"): item for item in existing if item.get("article_url")}
    added = 0
    for item in incoming:
        key = item["article_url"]
        previous = by_url.get(key)
        if previous:
            # Preserve human review decisions and original discovery timestamp.
            for field in ("review_status", "publication_status", "review_notes", "verified_official_url"):
                if field in previous:
                    item[field] = previous[field]
            item["first_discovered_at"] = previous.get("first_discovered_at", previous.get("discovered_at"))
            item["last_seen_at"] = item["discovered_at"]
            item["query_regions"] = sorted(set(previous.get("query_regions", [previous.get("query_region", "Italia")]) + item.get("query_regions", [])))
            previous_queries = previous.get("discovery_queries") or [previous.get("discovery_query", "")]
            incoming_queries = item.get("discovery_queries") or [item.get("discovery_query", "")]
            item["discovery_queries"] = sorted(set(previous_queries + incoming_queries) - {""})
            if previous.get("region") != "unverified" and item.get("region") == "unverified":
                item["region"] = previous["region"]
                item["region_confidence"] = previous.get("region_confidence", "title_or_description_match")
            elif previous.get("region") != "unverified" and item.get("region") != "unverified" and previous.get("region") != item.get("region"):
                item["region"] = "unverified"
                item["region_confidence"] = "multiple_region_matches"
        else:
            item["first_discovered_at"] = item["discovered_at"]
            item["last_seen_at"] = item["discovered_at"]
            added += 1
        by_url[key] = item
    merged = sorted(by_url.values(), key=lambda x: x.get("last_seen_at", ""), reverse=True)
    return merged[:MAX_LEADS], added


def load_output() -> dict:
    if not OUTPUT.exists():
        return {"schema_version": 1, "updated_at": None, "regions": REGIONS, "items": [], "runs": []}
    try:
        data = json.loads(OUTPUT.read_text(encoding="utf-8"))
        if not isinstance(data.get("items"), list):
            raise ValueError("items must be a list")
        for item in data["items"]:
            text_value = f"{item.get('title', '')} {item.get('description', '')}"
            dates = item.get("event_date_candidates")
            if not isinstance(dates, list):
                dates = extract_event_dates(text_value)
                item["event_date_candidates"] = dates
            if not item.get("event_date_status"):
                item["event_date_status"] = event_date_status(dates)
            if not item.get("freshness_status"):
                item["freshness_status"] = freshness_status(item.get("published_at_source", ""))
        return data
    except (OSError, json.JSONDecodeError, ValueError):
        raise RuntimeError(f"Refusing to overwrite unreadable discovery file: {OUTPUT}")


def select_region_batch(start_index: int, batch_size: int = REGION_BATCH_SIZE) -> list[str]:
    """Rotate through all regions; three daily runs cover all 20 regions."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    start = start_index % len(REGIONS)
    count = min(batch_size, len(REGIONS) - start)
    return [REGIONS[(start + offset) % len(REGIONS)] for offset in range(count)]


def load_institution_seeds() -> list[dict]:
    try:
        data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
        institutions = data.get("institutions")
        if not isinstance(institutions, list) or not institutions:
            raise ValueError("institutions must be a non-empty list")
        if any(not row.get("name") or not row.get("region") or not row.get("official_website") for row in institutions):
            raise ValueError("each institution needs name, region and official_website")
        return institutions
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"Invalid official institution seed file: {SEED_FILE}: {exc}") from exc


def select_institution_batch(start_index: int, batch_size: int = INSTITUTION_BATCH_SIZE) -> list[dict]:
    institutions = load_institution_seeds()
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    start = start_index % len(institutions)
    count = min(batch_size, len(institutions) - start)
    return institutions[start:start + count]


def load_music_network_seeds() -> list[dict]:
    try:
        data = json.loads(MUSIC_NETWORK_SEED_FILE.read_text(encoding="utf-8"))
        organizations = data.get("organizations")
        if not isinstance(organizations, list) or not organizations:
            raise ValueError("organizations must be a non-empty list")
        if any(not row.get("name") or row.get("region") not in REGIONS for row in organizations):
            raise ValueError("each organization needs a name, recognized region and city")
        return organizations
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"Invalid music network seed file: {MUSIC_NETWORK_SEED_FILE}: {exc}") from exc


def select_music_network_batch(start_index: int, batch_size: int = MUSIC_NETWORK_BATCH_SIZE) -> list[dict]:
    organizations = load_music_network_seeds()
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    start = start_index % len(organizations)
    count = min(batch_size, len(organizations) - start)
    return organizations[start:start + count]


def music_network_query(organization: dict) -> str:
    """Search both the named organization and its official domain when known."""
    terms = "(canto OR lirica OR opera OR masterclass OR audizioni OR audizione OR concorso OR selezione)"
    name_query = f'"{organization["name"]}" {terms}'
    domain = host_of(organization.get("official_website", ""))
    if domain:
        return f'({name_query}) OR (site:{domain} {terms})'
    return name_query


def run_discovery() -> dict:
    discovered_at = now_iso()
    data = load_output()
    start_index = int(data.get("next_region_index", 0) or 0)
    selected_regions = select_region_batch(start_index)
    next_region_index = (start_index + len(selected_regions)) % len(REGIONS)
    institution_seeds = load_institution_seeds()
    institution_start = int(data.get("next_institution_index", 0) or 0)
    selected_institutions = select_institution_batch(institution_start)
    next_institution_index = (institution_start + len(selected_institutions)) % len(institution_seeds)
    music_network_seeds = load_music_network_seeds()
    music_network_start = int(data.get("next_music_network_index", 0) or 0)
    selected_music_network = select_music_network_batch(music_network_start)
    next_music_network_index = (music_network_start + len(selected_music_network)) % len(music_network_seeds)
    queries = [(region, f"{VOCAL_TERMS} {region} Italia", f"region:{region}") for region in selected_regions]
    for institution in selected_institutions:
        domain = host_of(institution["official_website"])
        query = f'site:{domain} ("canto" OR "scuola di canto" OR "masterclass" OR "audizioni" OR "ammissioni")'
        queries.append((institution["region"], query, f'institution:{institution["name"]}'))
    for organization in selected_music_network:
        query = music_network_query(organization)
        queries.append((organization["region"], query, f'music_network:{organization["name"]}'))
    queries.extend([
        ("Italia", '("maestro collaboratore" OR "maestro sostituto" OR "maestro preparatore" OR "pianista accompagnatore" OR "accompagnamento pianistico" OR "collaboratore pianistico" OR "collaborative pianist" OR "répétiteur") (bando OR selezione OR accademia) Italia', "national:coaching"),
        ("Italia", '("concorso pianistico" OR "masterclass di pianoforte" OR "perfezionamento pianistico" OR "pianista solista" OR "piano competition" OR "accademia pianistica") Italia', "national:piano"),
        ("Italia", NATIONAL_TERMS, "national:vocal-opportunities"),
        ("Italia", SOCIAL_TERMS, "social:public-instagram-index"),
    ])
    seeds = ROOT / "data/italy_official_opportunity_seeds.json"
    organizers = json.loads(seeds.read_text(encoding="utf-8"))["sources"]
    profiles = social_sources.accounts(music_network_seeds + [
        {**x, "name":x["source_names"][0]} for x in organizers if x.get("social_profiles")])
    cursor = data.get("social_cursor",0)
    queries.extend(social_sources.searches(profiles, cursor))
    social_results = []
    incoming: list[dict] = []
    errors: list[dict] = []
    for index, (region, query, label) in enumerate(queries):
        try:
            xml_text = fetch_feed(with_recency(query))
            found = parse_feed(xml_text, region, label, discovered_at)
            incoming.extend(found)
            if label.startswith("social:"):
                social_results.append({"query":label, "found":len(found)})
        except Exception as exc:  # retain failures as observable coverage data
            errors.append({"query": label, "error": f"{type(exc).__name__}: {exc}"[:500]})
        if index < len(queries) - 1:
            time.sleep(DELAY_SECONDS)

    merged, added = merge_leads(data.get("items", []), incoming)
    run = {
        "started_at": discovered_at,
        "queries_attempted": len(queries),
        "social_results":social_results,
        "profile_counts":dict(Counter(x["platform"] for x in profiles)),
        "regions_queried": len(selected_regions),
        "regions_selected": selected_regions,
        "next_region_index": next_region_index,
        "institutions_queried": len(selected_institutions),
        "institution_names_queried": [row["name"] for row in selected_institutions],
        "next_institution_index": next_institution_index,
        "music_network_queried": len(selected_music_network),
        "music_network_names_queried": [row["name"] for row in selected_music_network],
        "next_music_network_index": next_music_network_index,
        "leads_seen": len(incoming),
        "new_leads": added,
        "query_errors": errors,
        "engine": "google_news_rss",
    }
    data.update({
        "schema_version": 1,
        "updated_at": now_iso(),
        "social_cursor":cursor+1,
        "regions": REGIONS,
        "next_region_index": next_region_index,
        "next_institution_index": next_institution_index,
        "next_music_network_index": next_music_network_index,
        "items": merged,
    })
    data["runs"] = ([run] + data.get("runs", []))[:90]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Fetch and report without writing the queue")
    args = parser.parse_args()
    if args.dry_run:
        original = OUTPUT.read_bytes() if OUTPUT.exists() else None
        run = run_discovery()
        if original is None:
            OUTPUT.unlink(missing_ok=True)
        else:
            OUTPUT.write_bytes(original)
    else:
        run = run_discovery()
    print(json.dumps(run, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
