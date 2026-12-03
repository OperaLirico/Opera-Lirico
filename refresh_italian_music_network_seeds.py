#!/usr/bin/env python3
"""Refresh the AIAM institutional discovery seeds from its public member directory.

Membership is used only to discover possible source websites and announcements.
It is not evidence that a member currently offers a singer opportunity.
"""
from __future__ import annotations

import argparse
from datetime import datetime
from html.parser import HTMLParser
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "data" / "italian_music_network_seeds.json"
AIAM_URL = "https://www.aiam-musica.it/soci-elenco"
MIN_EXPECTED_MEMBERS = 100
REGION_MAP = {
    "abruzzo": "Abruzzo",
    "basilicata": "Basilicata",
    "calabria": "Calabria",
    "campania": "Campania",
    "emilia romagna": "Emilia-Romagna",
    "emilia-romagna": "Emilia-Romagna",
    "friuli venezia giulia": "Friuli-Venezia Giulia",
    "friuli-venezia giulia": "Friuli-Venezia Giulia",
    "lazio": "Lazio",
    "liguria": "Liguria",
    "lombardia": "Lombardia",
    "marche": "Marche",
    "molise": "Molise",
    "piemonte": "Piemonte",
    "puglia": "Puglia",
    "sardegna": "Sardegna",
    "sicilia": "Sicilia",
    "toscana": "Toscana",
    "umbria": "Umbria",
    "trentino alto adige": "Trentino-Alto Adige",
    "trentino-alto adige": "Trentino-Alto Adige",
    "valle d'aosta": "Valle d'Aosta",
    "valle d’aosta": "Valle d'Aosta",
    "veneto": "Veneto",
}


class AnchorCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[tuple[str, bool, str]] = []
        self._inside = False
        self._inside_h6 = False
        self._parts: list[str] = []
        self._href = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "h6":
            self._inside_h6 = True
        if tag.lower() == "a":
            self._inside = True
            self._parts = []
            self._href = dict(attrs).get("href") or ""

    def handle_data(self, data: str) -> None:
        if self._inside:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._inside:
            value = re.sub(r"\s+", " ", " ".join(self._parts)).strip()
            if value:
                self.anchors.append((value, self._inside_h6, self._href))
            self._inside = False
            self._parts = []
            self._href = ""
        if tag.lower() == "h6":
            self._inside_h6 = False


def parse_aiam_directory(html: str) -> list[dict]:
    parser = AnchorCollector()
    parser.feed(html)
    members: list[dict] = []
    current_region: str | None = None
    seen: set[tuple[str, str]] = set()
    for anchor, is_member_heading, href in parser.anchors:
        if not is_member_heading:
            normalized_region = REGION_MAP.get(anchor.casefold().strip())
            if normalized_region:
                current_region = normalized_region
            continue
        if not current_region:
            continue
        name = re.sub(r"\s+", " ", anchor).strip(" ·")
        if not is_plausible_member_name(name):
            continue
        key = (name.casefold(), current_region)
        if key in seen:
            continue
        seen.add(key)
        city = ""
        if ", " in name:
            name, city = name.rsplit(", ", 1)
            name = name.strip()
            city = city.strip()
        member = {
            "name": name,
            "region": current_region,
            "city": city,
            "directory": "AIAM",
            "source_directory_url": AIAM_URL,
            "discovery_status": "seeded_not_yet_queried",
        }
        profile_url = urllib.parse.urljoin(AIAM_URL, href)
        if urllib.parse.urlsplit(profile_url).hostname == "www.aiam-musica.it" and "/socio/" in urllib.parse.urlsplit(profile_url).path:
            member["directory_profile_url"] = profile_url
        members.append(member)
    if len(members) < MIN_EXPECTED_MEMBERS:
        raise ValueError(
            f"AIAM directory parser found only {len(members)} members; "
            "refusing to overwrite the existing seed inventory"
        )
    return members


def is_plausible_member_name(value: str) -> bool:
    name = re.sub(r"\s+", " ", value or "").strip()
    if len(name) < 3 or len(name) > 160 or "@" in name or re.search(r"[{}<>]", name):
        return False
    if re.search(r"\b\d+\s+(?:east|west|north|south|street|road|avenue|via|viale|piazza)\b", name, re.I):
        return False
    if re.match(r"^(?:via|viale|piazza|corso|strada|street|road)\b", name, re.I):
        return False
    lowered = name.casefold()
    if lowered in {region.casefold() for region in REGION_MAP.values()}:
        return False
    if lowered.startswith(("per saperne di più", "personalizza consenso", "leggi di più", "scopri di più")):
        return False
    if "stagione concertistica" in lowered and not any(token in lowered for token in ("associazione", "fondazione", "teatro")):
        return False
    if lowered in {"contact address", "general inquiries", "social media", "personalizza", "privacy", "cookie", "contatti", "home"}:
        return False
    return True


def merge_members(existing: list[dict], discovered: list[dict]) -> list[dict]:
    merged: dict[tuple[str, str], dict] = {}
    for row in existing:
        if not is_plausible_member_name(row.get("name", "")):
            continue
        key = (re.sub(r"\W+", "", row.get("name", "").casefold()), row.get("region", ""))
        if key[0]:
            item = dict(row)
            item["directories"] = sorted(set(item.get("directories", []) + ([item["directory"]] if item.get("directory") else [])))
            item["source_directory_urls"] = sorted(set(item.get("source_directory_urls", []) + ([item["source_directory_url"]] if item.get("source_directory_url") else [])))
            merged[key] = item
    for row in discovered:
        key = (re.sub(r"\W+", "", row["name"].casefold()), row["region"])
        prior = merged.get(key, {})
        item = {**prior, **row}
        directories = set(prior.get("directories", [])) | set(row.get("directories", []))
        if prior.get("directory"):
            directories.add(prior["directory"])
        if row.get("directory"):
            directories.add(row["directory"])
        urls = set(prior.get("source_directory_urls", [])) | set(row.get("source_directory_urls", []))
        if prior.get("source_directory_url"):
            urls.add(prior["source_directory_url"])
        if row.get("source_directory_url"):
            urls.add(row["source_directory_url"])
        item["directories"] = sorted(directories)
        item["source_directory_urls"] = sorted(urls)
        if prior.get("discovery_status") == "queried":
            item["discovery_status"] = "queried"
        merged[key] = item
    return sorted(merged.values(), key=lambda row: (row["region"], row["name"].casefold()))


def now_iso() -> str:
    return datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds")


def fetch_directory() -> str:
    request = urllib.request.Request(
        AIAM_URL,
        headers={"User-Agent": "OperaLab-SourceDiscovery/1.0 (+https://operalirico.github.io/Opera-Lirico/)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def refresh(output: Path = OUTPUT, html: str | None = None) -> dict:
    document = json.loads(output.read_text(encoding="utf-8"))
    existing = document.get("organizations", [])
    checked_at = now_iso()
    try:
        discovered = parse_aiam_directory(fetch_directory() if html is None else html)
    except Exception as exc:
        previous_refresh = document.get("aiam_directory_refresh", {})
        error = f"{type(exc).__name__}: {exc}"[:300]
        document["aiam_directory_refresh"] = {
            **previous_refresh,
            "last_attempt_at": checked_at,
            "status": "stale_cache_retained",
            "cached_aiam_members": sum(
                "AIAM" in (row.get("directories") or [row.get("directory")])
                for row in existing
            ),
            "error": error,
        }
        output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {
            "refresh_status": "stale_cache_retained",
            "aiam_members_parsed": 0,
            "combined_organizations": len(existing),
            "error": error,
        }
    merged = merge_members(existing, discovered)
    document["aiam_directory_refresh"] = {
        "last_attempt_at": checked_at,
        "last_success_at": checked_at,
        "status": "success",
        "parsed_members": len(discovered),
        "error": None,
    }
    document["schema_version"] = 2
    document["source_name"] = "AIAM – Associazione Italiana Attività Musicali; Confederazione Italiana per la Lirica"
    document["source_urls"] = sorted(set(document.get("source_urls", []) + [AIAM_URL]))
    document["notes"] = (
        "AIAM member entries are refreshed from its public directory. The directory's "
        "membership total changes over time; do not hardcode a historic count. The existing "
        "curated Confederazione Italiana per la Lirica and AGIS ATIT entries are retained. Multiple directory memberships are preserved. Membership is "
        "only a source-discovery lead, not proof of singer-specific opportunities."
    )
    document["organization_count"] = len(merged)
    document["organizations"] = merged
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"refresh_status": "success", "aiam_members_parsed": len(discovered), "combined_organizations": len(merged)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    print(json.dumps(refresh(args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
