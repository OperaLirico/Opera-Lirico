#!/usr/bin/env python3
"""Build an evidence-based regional coverage snapshot for OperaLab discovery.

This report measures known seed inventory and discovered leads. It does not claim
that a region or the Italian opportunity ecosystem is completely covered.
"""
from __future__ import annotations

import argparse
import discovery_queue
from disciplines import LABELS, identify
import social_review
from watch_official_catalog import signals
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
import urllib.parse
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
REGIONS = [
    "Abruzzo", "Basilicata", "Calabria", "Campania", "Emilia-Romagna",
    "Friuli-Venezia Giulia", "Lazio", "Liguria", "Lombardia", "Marche",
    "Molise", "Piemonte", "Puglia", "Sardegna", "Sicilia", "Toscana",
    "Trentino-Alto Adige", "Umbria", "Valle d'Aosta", "Veneto",
]


def read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def website_domain(row: dict) -> str:
    return (urllib.parse.urlsplit(row.get("official_website", "")).hostname or "").casefold().removeprefix("www.")


def extraction_gaps(successful):
    """Diagnose missing payloads and cues without turning them into publication facts."""
    gaps = []
    for row in successful:
        if not row.get("url") or row.get("monitor_only"):
            continue
        kind = row.get("extraction_status", "")
        text = (row.get("content_excerpt") or "").strip()
        reason = None
        if kind == "html" and not text and not (row.get("pdf_links") or row.get("related_announcement_links")):
            reason = "04_empty_html"
        elif kind.startswith(("pdf_parse_error", "pdf_no_text", "pdf_parser_unavailable",
                              "pdf_ocr_empty", "pdf_ocr_error")):
            reason = "05_unreadable_pdf"
        elif (kind in ("html", "pdf_text") and text and not row.get("application_deadline_candidates")
              and row.get("classification") in ("potential_vocal_opportunity", "vocal_reference")
              and signals(text)["deadlines"]):
            reason = "07_deadline_cue_only"
        if reason:
            gaps.append({"url": row["url"], "reason": reason})
    counts = dict(sorted(Counter(x["reason"] for x in gaps).items()))
    return {"counts": counts, "examples": {
        reason: sorted(x["url"] for x in gaps if x["reason"] == reason)[:5]
        for reason in counts
    }}


def build_report(conservatory_path: Path, network_path: Path, leads_path: Path, endpoints_path: Path | None = None, page_reviews_path: Path | None = None) -> dict:
    conservatories = read_json(conservatory_path).get("institutions", [])
    network_doc = read_json(network_path)
    organizations = network_doc.get("organizations", [])
    leads_doc = read_json(leads_path)
    endpoints_doc = read_json(endpoints_path) if endpoints_path and endpoints_path.exists() else {}
    endpoint_sources = endpoints_doc.get("sources", [])
    endpoint_items = endpoints_doc.get("items", [])
    page_reviews_doc = read_json(page_reviews_path) if page_reviews_path and page_reviews_path.exists() else {}
    page_reviews = page_reviews_doc.get("pages", [])
    monitored = {x["domain"] for x in endpoint_sources if x.get("domain")}
    successful = [x for x in page_reviews if x.get("fetch_status") == "ok"]
    successful_domains = {x.get("source_domain") for x in successful}
    read_urls = {x.get("url") for x in successful if x.get("url")}
    candidate_urls = {x.get("url") for x in endpoint_items if x.get("url")}
    year = datetime.now(ZoneInfo("Europe/Rome")).year
    _, _, queue_counts = discovery_queue.partition([x for x in endpoint_items if x.get("url")], page_reviews, year)
    with_details = {x.get("source_domain") for x in successful
                    if x.get("url") in candidate_urls and not x.get("monitor_only")}
    watch_path = page_reviews_path.with_name("italy_catalog_watch.json") if page_reviews_path else None
    watch = read_json(watch_path) if watch_path and watch_path.exists() else {}
    watch_checks = watch.get("checks",{})
    watch_rows = []
    confirmed_scans = {}
    pending_scans = set()
    for row in watch.get("records",[]):
        verified = row.get("verified_scans", {})
        for url in row.get("urls", []):
            if url in verified:
                confirmed_scans[url] = verified[url]["digest"]
            elif watch_checks.get(url, {}).get("scan"):
                pending_scans.add(url)
        watch_rows.append({**row, "evidence":[
            {"url":u, "error":watch_checks[u].get("error"),
             "scan":watch_checks[u].get("scan",False), "verified_page":verified.get(u,{}).get("page"),
             "dates":[verified[u]["date"]] if u in verified else watch_checks[u].get("signals",{}).get("deadlines",[]),
             "fees":watch_checks[u].get("signals",{}).get("fees",[])}
            for u in row.get("urls",[]) if u in watch_checks]})
    last_run = (page_reviews_doc.get("runs") or [{}])[0]
    leads = leads_doc.get("items", leads_doc.get("leads", [])) if isinstance(leads_doc, dict) else leads_doc
    # Count distinct URLs, not keyword hits. The denominator is tracked endpoints only.
    totals = {key: {"tracked": set(), "leads": set(), "publishers": set(), "published": set()} for key in LABELS}
    for row in endpoint_items:
        url = row.get("url","")
        for key in identify(url+" "+row.get("anchor_text","")):
            if url:
                totals[key]["tracked"].add(url)
    for row in leads:
        for key in identify(row.get("title","")):
            if row.get("article_url"):
                totals[key]["leads"].add(row["article_url"])
    published_dates = {}
    if page_reviews_path:
        for name in ("opportunities.json","masterclasses.json"):
            catalog=page_reviews_path.with_name(name)
            if not catalog.exists():
                continue
            for record in read_json(catalog).get("items",[]):
                if (record.get("publication_status"),record.get("review_status"),record.get("publisher_status"))==("published","verified","official"):
                    for key in record.get("disciplines", ["vocal"]):
                        if key in totals:
                            totals[key]["published"].add(record["id"])
                            totals[key]["publishers"].add(website_domain({"official_website":record["source_url"]}))
                date = record.get("application_deadline_at") or record.get("application_deadline_date")
                if date and record.get("publication_status")=="published" and record.get("review_status")=="verified":
                    for url in (record.get("source_url"),record.get("official_pdf_url")):
                        if url:
                            published_dates.setdefault(url,set()).add(date[:10])
    def scan_check(row):
        expected = published_dates.get(row.get("url"))
        found = set(row.get("application_deadline_candidates",[]))
        if not expected or not found:
            return "待核对"
        return "与收录日期相符" if found==expected else "与收录日期有出入"
    scan_rows = [x for x in successful if x.get("extraction_status","").startswith("pdf_ocr")
                 or x.get("extraction_status")=="pdf_no_text_requires_ocr"]
    scan_to_review = [x for x in scan_rows if x.get("classification")=="potential_vocal_opportunity"
                      or discovery_queue.VOCAL.search(x.get("url",""))]
    scan_to_review = [x for x in scan_to_review if x["url"] in pending_scans
                      or not x.get("content_sha256") or x["content_sha256"] != confirmed_scans.get(x["url"])]
    if not isinstance(leads, list):
        raise ValueError("discovery leads must be a JSON list in the items field")

    region_rows = []
    for region in REGIONS:
        institutions = [row for row in conservatories if row.get("region") == region]
        network_orgs = [row for row in organizations if row.get("region") == region]
        located_leads = [row for row in leads if row.get("region") == region]
        def has_directory(row: dict, directory: str) -> bool:
            return directory in (row.get("directories") or [row.get("directory")])

        regional_endpoints = [row for row in endpoint_sources if region in row.get("regions", [])]
        regional_endpoint_items = [row for row in endpoint_items if region in row.get("regions", [])]
        regional_page_reviews = [row for row in page_reviews if region in row.get("regions", [])]
        regional_official_domains = {
            website_domain(row)
            for row in institutions + network_orgs
            if website_domain(row)
        }
        regional_aiam_profiles = [
            row for row in network_orgs
            if row.get("directory_profile_url") and "AIAM" in (row.get("directories") or [row.get("directory")])
        ]
        region_rows.append({
            "region": region,
            "mur_institution_seeds": len(institutions),
            "music_network_seeds": len(network_orgs),
            "aiam_member_seeds": sum(has_directory(row, "AIAM") for row in network_orgs),
            "aiam_member_profiles_available": len(regional_aiam_profiles),
            "aiam_member_profiles_scanned": sum(row.get("website_discovery_status") == "scanned" for row in regional_aiam_profiles),
            "aiam_member_profiles_pending": sum(row.get("website_discovery_status") not in {"scanned", "no_profile", "robots_blocked"} for row in regional_aiam_profiles),
            "aiam_website_candidates": sum(len(row.get("website_candidates", [])) for row in regional_aiam_profiles),
            "aiam_official_websites_verified": sum(row.get("official_website_status") == "verified_from_AIAM_profile" for row in regional_aiam_profiles),
            "agis_atit_seeds": sum(has_directory(row, "AGIS_ATIT") for row in network_orgs),
            "confederazione_lirica_seeds": sum(has_directory(row, "Confederazione Lirica") for row in network_orgs),
            "official_website_seeds": len(regional_official_domains),
            "official_sites_monitored": sum(bool(row.get("checked_at")) for row in regional_endpoints),
            "official_sitemaps_found": sum(row.get("sitemap_status") in {"found", "rss_found"} for row in regional_endpoints),
            "official_rss_feeds_found": sum(len(row.get("rss_feeds", [])) for row in regional_endpoints),
            "official_candidate_pages": len(regional_endpoint_items),
            "official_pdf_link_candidates": sum(row.get("evidence_type") == "official_page_pdf_link" for row in regional_endpoint_items),
            "official_related_announcement_candidates": sum(row.get("evidence_type") == "official_related_announcement_link" for row in regional_endpoint_items),
            "official_pages_reviewed": sum(row.get("fetch_status") == "ok" for row in regional_page_reviews),
            "official_vocal_opportunity_candidates": sum(row.get("classification") == "potential_vocal_opportunity" for row in regional_page_reviews),
            "official_pages_with_application_deadline": sum(bool(row.get("application_deadline_candidates")) for row in regional_page_reviews),
            "official_pages_with_classified_event_dates": sum(bool(row.get("classified_event_date_candidates")) for row in regional_page_reviews),
            "official_pdf_pages_extracted": sum(row.get("extraction_status") == "pdf_text" for row in regional_page_reviews),
            "official_pdf_needs_ocr": sum(row.get("extraction_status") == "pdf_no_text_requires_ocr" for row in regional_page_reviews),
            "located_discovery_leads": len(located_leads),
            "institutional_reference_leads": sum(row.get("category") == "institutional_vocal_reference" for row in located_leads),
            "opportunity_candidate_leads": sum(row.get("category") != "institutional_vocal_reference" for row in located_leads),
        })

    domains = Counter(
        row.get("publisher_domain")
        for row in leads
        if row.get("publisher_domain")
    )
    review_states = Counter(row.get("review_status", "unknown") for row in leads)
    publication_states = Counter(row.get("publication_status", "unknown") for row in leads)
    freshness = Counter(row.get("freshness_status", "unknown") for row in leads)
    located = sum(row.get("region") in REGIONS for row in leads)

    return {
        "schema_version": 1,
        "generated_at": datetime.now(ZoneInfo("Europe/Rome")).isoformat(timespec="seconds"),
        "measurement_note": (
            "Inventory and discovery diagnostics only. Seed counts are not the total number "
            "of Italian organizations; located leads are not verified opportunities; "
            "unverified location does not mean the lead is irrelevant."
        ),
        "discipline_coverage": {key:{**{field:len(values) for field,values in fields.items()},
            "tracked_read":len(fields["tracked"] & read_urls)} for key,fields in totals.items()},
        "social": social_review.report(leads_doc, leads_path.parent, watch, page_reviews, endpoint_sources),
        "watch": {"generated_at":watch.get("generated_at"),"records":watch_rows},
        "queue": {"pending":queue_counts, "last_batch":{k:last_run.get(k,0) for k in (
            "pages_checked","pages_read","text_pending","new_reads","directory_reads","access_limited","fetch_errors")},
            "errors":last_run.get("errors",[])[:15],
            "scans":[{"url":x.get("url",""), "domain":x.get("source_domain",""),
                      "ocr":x.get("extraction_status")=="pdf_ocr_pending","comparison":scan_check(x),
                      "dates":x.get("application_deadline_candidates",[])} for x in scan_to_review[:25]]},
        "national_summary": {
            "regions_tracked": len(REGIONS),
            "regions_with_mur_seed": sum(row["mur_institution_seeds"] > 0 for row in region_rows),
            "regions_with_music_network_seed": sum(row["music_network_seeds"] > 0 for row in region_rows),
            "mur_institution_seeds": len(conservatories),
            "music_network_seeds": len(organizations),
            "aiam_directory_refresh_status": network_doc.get("aiam_directory_refresh", {}).get("status", "unknown"),
            "aiam_directory_last_success_at": network_doc.get("aiam_directory_refresh", {}).get("last_success_at"),
            "aiam_directory_last_attempt_at": network_doc.get("aiam_directory_refresh", {}).get("last_attempt_at"),
            "aiam_member_seeds": sum("AIAM" in (row.get("directories") or [row.get("directory")]) for row in organizations),
            "aiam_member_profiles_available": sum(bool(row.get("directory_profile_url")) for row in organizations),
            "aiam_member_profiles_scanned": sum(row.get("website_discovery_status") == "scanned" for row in organizations),
            "aiam_member_profiles_pending": sum(
                bool(row.get("directory_profile_url")) and row.get("website_discovery_status") not in {"scanned", "no_profile", "robots_blocked"}
                for row in organizations
            ),
            "aiam_website_candidates": sum(len(row.get("website_candidates", [])) for row in organizations),
            "aiam_official_websites_verified": sum(row.get("official_website_status") == "verified_from_AIAM_profile" for row in organizations),
            "agis_atit_seeds": sum("AGIS_ATIT" in (row.get("directories") or [row.get("directory")]) for row in organizations),
            "confederazione_lirica_seeds": sum("Confederazione Lirica" in (row.get("directories") or [row.get("directory")]) for row in organizations),
            "official_website_seeds": len({
                website_domain(row)
                for row in conservatories + organizations
                if website_domain(row)
            }),
            "official_sites_discovered": len(endpoint_sources),
            "official_sites_checked": sum(bool(row.get("checked_at")) for row in endpoint_sources),
            "official_sitemaps_found": sum(row.get("sitemap_status") in {"found", "rss_found"} for row in endpoint_sources),
            "official_rss_feeds_found": sum(len(row.get("rss_feeds", [])) for row in endpoint_sources),
            "official_candidate_pages": len(endpoint_items),
            "monitored_domains_read": len(monitored & successful_domains),
            "monitored_domains_with_details": len(monitored & with_details),
            "directory_only_domains": sorted((monitored & successful_domains) - with_details),
            "ocr_pending_review": len(scan_to_review),
            "monitored_domains_without_reads": sorted(monitored - successful_domains),
            "candidate_urls_read": len(candidate_urls & read_urls),
            "candidate_urls_pending": len(candidate_urls - read_urls),
            "official_pdf_link_candidates": sum(row.get("evidence_type") == "official_page_pdf_link" for row in endpoint_items),
            "official_related_announcement_candidates": sum(row.get("evidence_type") == "official_related_announcement_link" for row in endpoint_items),
            "source_check_interval_hours_counts": dict(sorted(Counter(
                str(row.get("check_interval_hours", "legacy")) for row in endpoint_sources
            ).items())),
            "official_pages_reviewed": sum(row.get("fetch_status") == "ok" for row in page_reviews),
            "extraction_gaps": extraction_gaps(successful),
            "official_vocal_opportunity_candidates": sum(row.get("classification") == "potential_vocal_opportunity" for row in page_reviews),
            "official_pages_with_application_deadline": sum(bool(row.get("application_deadline_candidates")) for row in page_reviews),
            "official_pages_with_classified_event_dates": sum(bool(row.get("classified_event_date_candidates")) for row in page_reviews),
            "official_pages_with_unknown_date_roles": sum(
                any(mention.get("role") == "unknown" for mention in row.get("date_mentions", []))
                for row in page_reviews
            ),
            "official_vocal_references": sum(row.get("classification") == "vocal_reference" for row in page_reviews),
            "official_pdf_pages_extracted": sum(row.get("extraction_status") == "pdf_text" for row in page_reviews),
            "official_pdf_needs_ocr": sum(row.get("extraction_status") == "pdf_no_text_requires_ocr" for row in page_reviews),
            "official_page_fetch_errors": sum(row.get("fetch_status") == "fetch_error" for row in page_reviews),
            "official_source_errors": sum(bool(row.get("errors")) for row in endpoint_sources),
            "unique_discovery_leads": len(leads),
            "leads_with_resolved_region": located,
            "leads_with_unverified_region": len(leads) - located,
            "distinct_publisher_domains_in_leads": len(domains),
            "top_publisher_domains": [
                {"domain": domain, "lead_count": count}
                for domain, count in domains.most_common(20)
            ],
            "review_status_counts": dict(sorted(review_states.items())),
            "publication_status_counts": dict(sorted(publication_states.items())),
            "source_freshness_counts": dict(sorted(freshness.items())),
        },
        "regions": region_rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--conservatories", type=Path, default=ROOT / "data/italian_conservatory_seeds.json")
    parser.add_argument("--network", type=Path, default=ROOT / "data/italian_music_network_seeds.json")
    parser.add_argument("--leads", type=Path, default=ROOT / "data/italy_discovery_leads.json")
    parser.add_argument("--endpoints", type=Path, default=ROOT / "data/italy_official_source_endpoints.json")
    parser.add_argument("--page-reviews", type=Path, default=ROOT / "data/italy_official_page_reviews.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data/italy_discovery_coverage.json")
    args = parser.parse_args()
    report = build_report(args.conservatories, args.network, args.leads, args.endpoints, args.page_reviews)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = report["national_summary"]
    print("Extraction diagnostics:", summary["extraction_gaps"]["counts"])
    print(
        "Coverage snapshot: "
        f"{summary['regions_with_mur_seed']}/20 regions with MUR seeds; "
        f"{summary['regions_with_music_network_seed']}/20 with music-network seeds; "
        f"{summary['unique_discovery_leads']} leads; "
        f"{summary['leads_with_resolved_region']} with resolved event region."
    )


if __name__ == "__main__":
    main()
