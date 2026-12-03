# OperaLab Italy-wide active discovery

## Purpose

This layer broadens discovery beyond the manually curated source registry. It searches public search-index RSS results for vocal masterclasses, courses, auditions, competitions and opera-studio opportunities across all 20 Italian regions, plus national and publicly indexed Instagram-focused queries.

## Schedule

GitHub Actions runs at 05:15, 13:15 and 21:15 UTC (06:15, 14:15 and 22:15 Europe/Rome in winter; 07:15, 15:15 and 23:15 in summer). Each run queries a rotating batch of 7 regional names, one national query and one public-Instagram-index query. Three runs rotate through all 20 regions within roughly 24 hours, while keeping each provider request batch smaller to reduce HTTP 429 throttling.

## Data safety

Results are written to `data/italy_discovery_leads.json`, separately from the existing production opportunity and masterclass databases. Every result starts with `review_status=pending_source_verification` and `publication_status=not_publishable`. The process preserves human review decisions when a result is seen again. It never automatically publishes an opportunity or promotes a publisher to official status.

## What this first version does not guarantee

- Search-index RSS is a discovery channel, not the whole public internet.
- A public Instagram-focused query only finds content indexed and exposed by the search provider. It does not crawl private accounts, logged-in-only content, stories, or every public post.
- A search result is a lead, not proof that the organizer has confirmed the event.
- Results can be noisy, duplicated, stale, region-misclassified, or missing dates.

## Next stages

1. Add more independent public discovery providers where access is permitted and operationally sustainable.
2. Seed and reconcile regional institution directories against official MUR/AFAM and regional cultural registers.
3. Add source-level monitoring for RSS, sitemaps, announcements, PDFs and public event calendars.
4. Add a review dashboard with lead age, region coverage, provider errors, duplicates and unresolved leads.
5. Add notification rules for newly verified, time-sensitive opportunities.

The success metric is not the number of URLs checked. Track newly discovered publishers, new event leads, verified leads, regional coverage, time-to-detection, and false-positive/duplicate rates.

## First live-search validation (2026-12-03)

The first run attempted 22 queries (20 regional, one national and one Instagram-focused), saw 1,037 feed entries and produced 188 unique lead records, including 61 Instagram-hosted results. Four requests returned HTTP 429. A second run saw 1,128 feed entries and 55 new unique leads, including two 429 responses. These counts are search diagnostics, not verified opportunities.

The first run exposed an attribution bug: results were initially labelled with the region of the search query, even when the event itself named a different place. All existing first-batch region values have been reset to `unverified`. The current parser assigns a region only when the event title or description contains a recognized regional/city clue; it stores the query region separately. Ambiguous or absent location evidence remains `unverified`. Search terms are restricted to explicit vocal signals to reduce unrelated performing-arts noise.
