#!/usr/bin/env python3
"""Discover and conservatively verify official websites from AIAM member profiles.

AIAM membership profiles are used as a discovery bridge. External links are not
promoted to official websites unless the destination responds as a website and
its visible identity matches the member name.
"""
from __future__ import annotations

from scripts.robots_evidence import InvalidPolicy, policy_text, require_complete

import argparse
from datetime import datetime
from html.parser import HTMLParser
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
NETWORK_FILE = ROOT / "data" / "italian_music_network_seeds.json"
AIAM_ROOT = "https://www.aiam-musica.it/"
USER_AGENT = "OperaLab-AIAM-WebsiteDiscovery/1.0"
BATCH_SIZE = 10
TIMEOUT = 5
MAX_BYTES = 1_000_000
REQUEST_DELAY = 0.25
PUBLIC_EMAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "hotmail.com", "outlook.com", "live.com",
    "live.it", "yahoo.com", "yahoo.it", "libero.it", "virgilio.it", "alice.it",
    "tin.it", "tiscali.it", "fastwebnet.it", "icloud.com", "me.com", "aol.com",
    "proton.me", "protonmail.com", "pec.it", "aruba.it",
}
EMAIL_DOMAIN_RE = re.compile(r"[A-Z0-9._%+-]+@([A-Z0-9.-]+\.[A-Z]{2,})", re.I)
SOCIAL_HOSTS = {
    "facebook.com", "instagram.com", "linkedin.com", "youtube.com", "youtu.be",
    "x.com", "twitter.com", "tiktok.com", "threads.net", "t.me", "wa.me",
    "whatsapp.com", "g.page",
}
GENERIC_NAME_TOKENS = {
    "associazione", "associazioni", "fondazione", "fondazioni", "societa",
    "società", "musica", "musicale", "musicali", "teatro", "teatrale",
    "festival", "ente", "istituto", "istituzione", "italiana", "italiano",
    "della", "delle", "degli", "dello", "dell", "di", "da", "del", "dei",
    "the", "and", "aps", "ets", "onlus",
}


def now_iso() -> str:
    return datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds")


def host_of(url: str) -> str:
    return (urllib.parse.urlsplit(url).hostname or "").casefold().removeprefix("www.")


def site_root(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme or "https", parts.netloc, "/", "", ""))


class ProfileParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict] = []
        self._anchor: dict | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.casefold() == "a":
            values = dict(attrs)
            self._anchor = {"href": values.get("href") or "", "text": []}

    def handle_data(self, data: str) -> None:
        if self._anchor is not None:
            self._anchor["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.casefold() == "a" and self._anchor is not None:
            self.links.append({
                "href": self._anchor["href"],
                "text": re.sub(r"\s+", " ", " ".join(self._anchor["text"])).strip(),
            })
            self._anchor = None


def extract_profile_links(html: str, profile_url: str) -> dict:
    parser = ProfileParser()
    parser.feed(html)
    profile_host = host_of(profile_url)
    websites: list[dict] = []
    socials: list[str] = []
    for link in parser.links:
        href = urllib.parse.urljoin(profile_url, link["href"])
        parts = urllib.parse.urlsplit(href)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            continue
        host = host_of(href)
        if host == profile_host or host.endswith("." + profile_host):
            continue
        if any(host == social or host.endswith("." + social) for social in SOCIAL_HOSTS):
            if href not in socials:
                socials.append(href)
            continue
        if href not in {row["url"] for row in websites}:
            websites.append({
                "url": href,
                "anchor_text": link["text"][:160],
                "discovery_basis": "member_profile_external_link",
            })
    existing_hosts = {host_of(row["url"]) for row in websites}
    for match in EMAIL_DOMAIN_RE.finditer(html):
        domain = match.group(1).casefold().removeprefix("www.")
        if domain == profile_host or domain in PUBLIC_EMAIL_DOMAINS or domain in existing_hosts:
            continue
        if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", domain):
            continue
        websites.append({
            "url": "https://" + domain + "/",
            "anchor_text": "机构联系邮箱域名",
            "discovery_basis": "contact_email_domain",
        })
        existing_hosts.add(domain)
    return {"website_candidates": websites[:8], "social_profiles": socials[:8]}


def identity_tokens(name: str) -> set[str]:
    normalized = unicodedata.normalize("NFKD", name.casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    tokens = re.findall(r"[a-z0-9]+", normalized)
    return {token for token in tokens if len(token) >= 4 and token not in GENERIC_NAME_TOKENS}


class VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.casefold() == "title":
            self.title = True

    def handle_endtag(self, tag: str) -> None:
        if tag.casefold() == "title":
            self.title = False

    def handle_data(self, data: str) -> None:
        if self.title:
            self.title_parts.append(data)
        self.text_parts.append(data)


def verify_website(url: str, organization_name: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            status = response.status
            content_type = response.headers.get("Content-Type", "").casefold()
            body = response.read(MAX_BYTES + 1)
            final_url = response.geturl()
    except Exception as exc:
        return {"verified": False, "reason": f"fetch_error:{type(exc).__name__}"}

    if status != 200 or len(body) > MAX_BYTES:
        return {"verified": False, "reason": "http_error_or_too_large"}
    if "html" not in content_type and not body.lstrip().lower().startswith((b"<!doctype html", b"<html")):
        return {"verified": False, "reason": "not_html"}

    parser = VisibleTextParser()
    parser.feed(body.decode("utf-8", errors="replace"))
    page_text = " ".join(parser.title_parts + parser.text_parts).casefold()
    host = host_of(final_url)
    tokens = identity_tokens(organization_name)
    matched = sorted(token for token in tokens if token in page_text or token in host)
    verified = len(matched) >= 2 or any(len(token) >= 9 and token in host for token in tokens)
    return {
        "verified": verified,
        "reason": "organization_identity_match" if verified else "organization_identity_not_found",
        "matched_name_tokens": matched,
        "final_url": final_url,
    }


def get_aiam_robots() -> tuple[urllib.robotparser.RobotFileParser | None, str]:
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(urllib.parse.urljoin(AIAM_ROOT, "robots.txt"))
    request = urllib.request.Request(parser.url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            if response.status != 200:
                return None, f"http_{response.status}"
            raw = response.read(500_001)
            if len(raw) > 500_000:
                return None, "oversize_robots"
            require_complete(raw, getattr(response, "headers", {}))
            text = policy_text(raw.decode("utf-8", errors="replace"))
        parser.parse(text.splitlines())
        return parser, "loaded"
    except InvalidPolicy as exc:
        return None, str(exc)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            parser.parse([])
            return parser, "missing_assume_allowed"
        return None, f"http_{exc.code}"
    except Exception as exc:
        return None, f"error_{type(exc).__name__}"


def fetch_profile(url: str) -> tuple[str, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("AIAM member profile exceeds size limit")
        return body.decode("utf-8", errors="replace"), response.geturl()


def run_discovery(path: Path = NETWORK_FILE, html_by_url: dict[str, str] | None = None) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    organizations = document.get("organizations", [])
    pending = [
        index for index, row in enumerate(organizations)
        if row.get("directory_profile_url")
        and row.get("website_discovery_status") not in {"scanned", "no_profile", "robots_blocked"}
    ]
    if not pending:
        return {"profiles_available": 0, "profiles_checked": 0, "websites_verified": 0, "errors": []}

    start = int(document.get("website_discovery_next_index", 0) or 0) % len(pending)
    selected_indices = [pending[(start + offset) % len(pending)] for offset in range(min(BATCH_SIZE, len(pending)))]
    robots, robots_status = (None, "fixture") if html_by_url is not None else get_aiam_robots()
    checked_at = now_iso()
    verified_count = 0
    errors: list[dict] = []

    for offset, index in enumerate(selected_indices):
        row = organizations[index]
        profile_url = row["directory_profile_url"]
        if html_by_url is not None:
            html = html_by_url.get(profile_url, "")
            final_profile_url = profile_url
        else:
            if robots is None or not robots.can_fetch(USER_AGENT, profile_url):
                row["website_discovery_status"] = "robots_blocked"
                row["website_discovered_at"] = checked_at
                continue
            try:
                html, final_profile_url = fetch_profile(profile_url)
            except Exception as exc:
                row["website_discovery_status"] = "error"
                row["website_discovery_error"] = f"{type(exc).__name__}: {exc}"[:240]
                errors.append({"profile_url": profile_url, "error": row["website_discovery_error"]})
                continue

        extracted = extract_profile_links(html, final_profile_url)
        row["website_candidates"] = extracted["website_candidates"]
        row["social_profiles"] = extracted["social_profiles"]
        row["website_discovery_status"] = "scanned"
        row["website_discovered_at"] = checked_at
        row.pop("website_discovery_error", None)

        if not row.get("official_website"):
            for candidate in extracted["website_candidates"][:2]:
                verification = verify_website(candidate["url"], row["name"]) if html_by_url is None else {
                    "verified": False, "reason": "verification_skipped_in_fixture"
                }
                candidate["verification"] = verification
                if verification.get("verified"):
                    row["official_website"] = site_root(verification.get("final_url") or candidate["url"])
                    row["official_website_evidence_url"] = final_profile_url
                    row["official_website_verified_at"] = checked_at
                    row["official_website_verification_method"] = (
                        "AIAM profile contact email domain plus organization identity match"
                        if candidate.get("discovery_basis") == "contact_email_domain"
                        else "AIAM member profile link plus organization identity match"
                    )
                    row["official_website_status"] = "verified_from_AIAM_profile"
                    verified_count += 1
                    break
        if offset < len(selected_indices) - 1 and html_by_url is None:
            time.sleep(REQUEST_DELAY)

    document["website_discovery_next_index"] = (start + len(selected_indices)) % max(1, len(pending))
    document["website_discovery_updated_at"] = checked_at
    document["website_discovery_runs"] = ([{
        "checked_at": checked_at,
        "profiles_available": len(pending),
        "profiles_checked": len(selected_indices),
        "websites_verified": verified_count,
        "robots_status": robots_status,
        "errors": errors[:20],
    }] + document.get("website_discovery_runs", []))[:90]
    document["organization_count"] = len(organizations)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "profiles_available": len(pending),
        "profiles_checked": len(selected_indices),
        "websites_verified": verified_count,
        "robots_status": robots_status,
        "errors": errors[:20],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=NETWORK_FILE)
    args = parser.parse_args()
    print(json.dumps(run_discovery(args.file), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
