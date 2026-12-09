# OperaLab Italy-wide active discovery

## Purpose

This layer broadens discovery beyond the manually curated source registry. It searches public search-index RSS results for vocal masterclasses, courses, auditions, competitions and opera-studio opportunities across all 20 Italian regions, plus national and publicly indexed Instagram-focused queries.

## Schedule

GitHub Actions runs at 05:15, 13:15 and 21:15 UTC (06:15, 14:15 and 22:15 Europe/Rome in winter; 07:15, 15:15 and 23:15 in summer). Each run queries a rotating batch of 7 regional names, 4 institution-specific official-domain queries, one national query and one public-Instagram-index query. Three runs rotate through all 20 regions within roughly 24 hours; 18 runs rotate through the 72 MUR-listed public conservatories/institutions. The two rotations advance independently.

## Data safety

Results are written to `data/italy_discovery_leads.json`, separately from the existing production opportunity and masterclass databases. Every result starts with `review_status=pending_source_verification` and `publication_status=not_publishable`. The process preserves human review decisions when a result is seen again. It never automatically publishes an opportunity or promotes a publisher to official status.

## What this first version does not guarantee

- Search-index RSS is a discovery channel, not the whole public internet.
- A public Instagram-focused query only finds content indexed and exposed by the search provider. It does not crawl private accounts, logged-in-only content, stories, or every public post.
- A search result is a lead, not proof that the organizer has confirmed the event.
- Results can be noisy, duplicated, stale, region-misclassified, or missing dates.

## Next stages

1. Add more independent public discovery providers where access is permitted and operationally sustainable.
2. Seed and reconcile the 72 public music conservatories/institutions listed by MUR (official website links copied from the MUR register). Four official institution domains are queried per run; this is a discovery seed list, not proof that every institution has a current vocal opportunity.
3. Query a rotating subset of 30 curated organizations from AIAM and the Confederazione Italiana per la Lirica directories. Four organization names are queried per run with explicit vocal/opera opportunity terms. Membership is a source-discovery clue, not evidence that an organization currently offers singer opportunities.
4. Add source-level monitoring for RSS, sitemaps, announcements, PDFs and public event calendars.
5. Add a review dashboard with lead age, region coverage, provider errors, duplicates and unresolved leads.
6. Add notification rules for newly verified, time-sensitive opportunities.

The success metric is not the number of URLs checked. Track newly discovered publishers, new event leads, verified leads, regional coverage, time-to-detection, and false-positive/duplicate rates.

## First live-search validation (2026-12-03)

The first run attempted 22 queries (20 regional, one national and one Instagram-focused), saw 1,037 feed entries and produced 188 unique lead records, including 61 Instagram-hosted results. Four requests returned HTTP 429. A second run saw 1,128 feed entries and 55 new unique leads, including two 429 responses. These counts are search diagnostics, not verified opportunities.

The first run exposed an attribution bug: results were initially labelled with the region of the search query, even when the event itself named a different place. All existing first-batch region values have been reset to `unverified`. The current parser assigns a region only when the event title or description contains a recognized regional/city clue; it stores the query region separately. Ambiguous or absent location evidence remains `unverified`. Search terms are restricted to explicit vocal signals. The parser now rejects broad generic hearings without a voice/opera context and filters entertainment-TV audition clips such as X Factor from the new lead stream. Institution-domain pages that describe evergreen courses or departments without a concrete call, application, audition, competition or masterclass signal are labelled `institutional_vocal_reference`, not as opportunities. Faculty rankings, teaching appointments and staff notices are also kept out of the singer-opportunity stream. Source dates are labelled `recent`, `stale` (older than 365 days), or `unknown`. Historical records remain in the queue for audit and are not silently deleted.


## Official institution seed inventory

`data/italian_conservatory_seeds.json` contains the 72 public music conservatories/institutions listed on the MUR public conservatories page, including their official website links and region. MUR states that these public institutions are present in all 20 regions and that the list was updated on 20 October 2026. Each discovery run checks four institution domains in rotation for voice-related admissions, auditions, masterclasses and singing-course notices. A full pass takes 18 successful runs; at three scheduled runs per day this is approximately six days. The source remains a seed inventory: private teachers, independent academies, opera houses and festivals require separate discovery layers.


## Second-stage validation (2026-12-03)

The expanded engine now checks 7 rotating regions, 4 MUR institution domains, one national query and one public-Instagram-index query per full run (12 queries when the final regional batch contains 6 regions). The latest successful run attempted 13 queries, searched 7 regions and 4 institution domains, saw 302 feed entries, added 36 unique leads and recorded zero query errors. The immediately preceding expanded runs also completed without query errors.

The retained queue contains 353 unique article URLs, with no duplicate URLs, missing required fields or invalid region labels in the current audit. 156 items are marked recent and 197 stale (source publication date older than 365 days). 116 items are social-media-hosted leads. All 353 remain pending source verification and not publishable. These are discovery records, not 353 confirmed opportunities.

A concurrent manual update exposed a persistence race during rebase. The workflow now aborts a conflicting rebase, resets to the latest main, reruns discovery against the newest queue and retries the save. The recovery path has been exercised successfully. The discovery test suite currently contains 16 passing tests.


## Music-network organization discovery (2026-12-03)

Added `data/italian_music_network_seeds.json`, a curated 30-organization subset from the AIAM member directory and the Confederazione Italiana per la Lirica member directory. It prioritizes opera/vocal, academy, festival and music-presenting organizations across multiple regions. Four organization names are searched per run using explicit voice/opera terms; the 30-name list completes in 8 successful runs. These are organization-discovery seeds, not verified opportunities and not a complete copy of either association's membership.

Directory references:
- AIAM member list: https://www.aiam-musica.it/soci-elenco
- Confederazione Italiana per la Lirica: https://www.confederazioneperlalirica.it/associati/

The parser labels results from these directory-based queries as institutional references unless a concrete opportunity signal is present. A new relevance gate excludes generic singer biographies and news profiles from regional/national/social opportunity leads unless the result explicitly signals an application, audition, competition, masterclass, workshop or similar opportunity. Faculty recruitment notices are not classified as singer auditions. All results remain pending source verification and not publishable.


## Relevance-gate regression audit (2026-12-03)

The 17-query live run passed all 18 tests, returned 383 feed entries, added 96 unique leads and recorded zero query errors. Of the 96 new records, 74 were institutional references and 22 were classified as opportunity/event leads (6 auditions/competitions, 11 vocal opportunities/events, 5 masterclasses). 71 of the new records had source dates older than 365 days; 25 were recent. The queue audit found 0 duplicate URLs, 0 invalid region labels and 0 records missing required fields. All records remain pending verification and not publishable.

Manual review found two false-positive patterns: singer biographies without an actual opportunity, and conservatory recruitment notices for teaching staff. The parser now requires an explicit opportunity signal for regional/national/social leads and excludes faculty recruitment from singer-opportunity categories. Regression tests cover both cases. A follow-up live run is required to measure the effect on precision.


## Search-window control

All discovery-provider queries now include a rolling `after:YYYY-MM-DD` cutoff set to 365 days before the Italy-local run date. This reduces repeated retrieval of long-expired notices at source-query time; the existing per-record freshness label remains as a second check. Older records already in the queue are retained for audit and source-history purposes.


## Event-date extraction and source-query attribution

Each lead now stores `event_date_candidates` extracted from explicit ISO, numeric and Italian-language dates in its title/snippet, plus `event_date_status` (`contains_future_date`, `past_dates_only`, or `unknown`). This is a review aid, not a definitive deadline parser: dates can refer to auditions, event sessions, publication text or application deadlines, so a human still needs to confirm their meaning on the organizer's page. Existing queue records are backfilled during the next discovery run.

Duplicate records now retain the full set of discovery query labels as well as query regions, so the same item found by multiple regional, institution or network searches does not lose its discovery trail.


## Latest run and queue audit (2026-12-03, 19:59 Europe/Rome)

The rolling-365-day query run completed successfully: 17 queries, 7 regions, 4 MUR institution domains, 4 AIAM/opera-network organizations, 170 feed entries, 5 new unique leads and zero provider errors. All 23 focused discovery tests passed.

The queue now contains 534 unique article URLs. Audit results: zero duplicate URLs, zero invalid region values, zero missing required fields, and all 534 records remain pending source verification / not publishable. Source publication freshness: 214 recent and 320 stale. Event-date extraction found 31 records with explicit date candidates: 29 marked `past_dates_only`, 2 `contains_future_date`, and 503 `unknown`. These date labels are only review hints; a past date in a snippet does not prove an application deadline has passed, and unknown does not mean the event has no date.

## Regional coverage snapshot (2026-12-03)

The discovery workflow now builds `data/italy_discovery_coverage.json` after each discovery run using `build_italy_discovery_coverage.py`. The report has one row for each of the 20 Italian regions and separates:
- MUR public conservatory seed counts;
- curated AIAM / opera-network seed counts;
- leads whose event location was actually resolved to that region;
- institutional-reference leads versus opportunity candidates;
- leads with unverified locations;
- publisher-domain distribution, review states, publication states and source freshness.

The report deliberately does not convert seed counts into a percentage of all Italian organizations, nor does it call located search leads verified opportunities. A region with a seed is not necessarily fully monitored, and a lead with an unverified location is not necessarily irrelevant. The snapshot is a measurement baseline for future source discovery and monitoring, not a completeness certificate.

The workflow runs the two dependency-free regression suites for the Italian vocal discovery parser and coverage report. It does not run the entire repository test suite in this workflow because unrelated test modules require optional packages (including lxml and Scrapling) that are not installed in this lightweight job.

## AIAM directory expansion

The workflow refreshes `data/italian_music_network_seeds.json` from the public AIAM member directory before each discovery cycle. The parser is deliberately dependency-free (Python standard library), checks that a substantial directory was parsed before replacing the inventory, normalizes regional names, merges with the curated Confederazione Italiana per la Lirica entries, and preserves existing query progress. It does not assign official websites or claim that all members are vocal organizations.

AIAM membership figures differ across the association's current public pages and older AGIS/AIAM materials (the current AIAM "Chi siamo" page reports 255 members; the current member directory is the operational roster). Therefore the workflow does not hardcode a historic total. Every member is a potential discovery lead only; the vocal query terms and opportunity filters remain mandatory before a result can enter the candidate queue.

The music-network batch has increased from 4 to 10 organizations per run. At three scheduled runs per day, the refreshed roster is progressively queried rather than fully queried in a single expensive run. This increases discovery breadth while keeping the request load bounded.

## Live institutional network and official-site monitoring (2026-12-03)

The AIAM refresh now extracts member entries only from the directory's member-heading links, not footer links. It preserves source provenance when an organization appears in more than one directory and filters contact emails/address text from the persistent seed list. The latest refresh retained 267 AIAM directory entries, 5 Confederazione Lirica entries and 15 AGIS ATIT theatre entries (286 unique organization records after de-duplication).

Important source-quality note: AIAM's current "Chi siamo" page reports 255 members, while the public member directory parser currently extracts 267 distinct heading entries. This discrepancy is not resolved. The system therefore treats these as directory-derived discovery seeds, not a certified member count. Membership is never treated as proof of a current singer opportunity.

The official endpoint monitor builds a deduplicated registry from the 72 MUR institution websites and the 15 AGIS theatre websites that have an official URL. The registry currently contains 87 domains. It reads robots.txt, checks sitemap declarations or common sitemap paths, discovers RSS/Atom links when no sitemap is found, and records candidate page URLs separately from opportunities. It runs in a rotating batch of four domains per discovery cycle, with bounded request timeouts and a small delay. The latest completed run has checked 8 of 87 domains across two cycles, found 3 sitemaps and 186 URL candidates. Two domains in the latest cycle had network/timeout errors; those are recorded as source-health issues, not treated as empty sites.

The coverage report now includes official websites checked, sitemaps found, RSS feeds discovered, candidate pages, and source errors. The latest report shows 20/20 regions with at least one institution seed, 286 unique music-network records, 593 unique discovery leads, and 186 official sitemap candidate pages. All 593 opportunity leads remain `pending_source_verification` and `not_publishable`. These counts measure inventory and observed discovery activity, not complete coverage or verified opportunities.

The official endpoint monitor currently identifies candidate URLs only. A later extraction stage must fetch and interpret each candidate page (including PDFs) and attach field-level evidence before any candidate can enter the publishable queue.

## Source-network and extraction hardening (2026-12-03)

The AIAM directory refresh now retains each member's AIAM profile URL, not only its name and region. A separate rotating discovery step checks 12 member profiles per run, extracts outbound website and social links, and verifies a proposed official website only when the destination responds with HTML and its visible identity matches the member name. Social platforms are stored separately. Unverified external links remain candidates and are not added to the official source monitor. Pages disallowed by AIAM robots.txt are not retried on every run.

The official sitemap monitor now:
- preserves `lastmod` values from sitemap URL entries;
- prioritizes PDF URLs and singer-specific announcement URLs;
- prioritizes newer sitemap entries within the same relevance tier;
- excludes image, audio, video, archive and office-document assets from HTML page candidates.

The official-page extractor now discovers same-site PDF links embedded in official HTML announcements. Those PDF links are added to the separate official endpoint queue for extraction in a later rotation. The extractor version was incremented to 3 so previously reviewed pages are revisited and their PDF links can be collected. External PDF links and social links are not promoted into the official endpoint queue.

Coverage reporting now counts distinct official website domains from both the MUR conservatory registry and the music-network registry, rather than counting only the smaller music-network subset. It also reports AIAM profile coverage, pending member profiles, website candidates and websites verified from AIAM profile evidence. PDF attachment candidates are measured separately from PDFs successfully extracted.

The Italy-wide workflow's regression suite covers the parser, regional report, AIAM directory refresh, AIAM website identity checks, official sitemap parsing and official page/PDF extraction. Backend-only discovery code, tests and review queues are excluded from unnecessary public Pages deployments.

These changes improve discovery quality and reduce wasted review of media assets, but they do not prove complete coverage. AIAM member pages may not expose an official website, some sites may block automated access, and scanned PDFs still require OCR or manual review.


## Operational snapshot and throughput adjustment (2026-12-09)

Latest coverage snapshot (data/italy_discovery_coverage.json, generated 2026-12-09 01:08 Europe/Rome):
- 20/20 Italian regions have MUR and music-network seed coverage.
- 72 MUR institution seeds; 286 music-network seeds; 196 official website seeds, of which 102 have been discovered and checked.
- 3,695 official candidate pages are indexed; 361 pages are counted as reviewed in the national coverage report. 87 pages are classified as potential vocal-opportunity candidates, not as confirmed events.
- 55 reviewed pages contain application-deadline candidates; 93 contain classified event-date candidates; 182 still have unknown date roles.
- 129 official PDF pages have been extracted; 9 require OCR. There are 6 page-fetch errors and 13 source errors.
- The separate public-index queue contains 734 unique leads: 286 with resolved event regions and 448 with unverified regions. All 734 remain pending source verification and not publishable.

The extraction workflow previously processed 36 official pages per run, three times daily. A recent run completed 36 pages (including 18 PDF pages) in under two minutes with zero fetch errors. The configured batch is therefore increased to 72 per run, retaining the existing 25-minute job timeout and prioritization of singer-specific pages and official PDFs. At three successful runs per day this doubles the nominal processing capacity from 108 to 216 pages/day; this is a throughput estimate, not a guarantee of full coverage because new candidates continue to arrive and some pages require retries or OCR.

The key quality measures remain verified publishers, confirmed current calls, correctly assigned dates/regions, and duplicate/false-positive rates—not the raw number of indexed pages.
