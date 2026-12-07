# Official event auto-publication

## Policy

There is no per-item human review queue. Once the discovery system has enough evidence that an event is announced on the organiser's own official page, it is published automatically.

## Automatic publication requirements

### Masterclasses
- Source is curated as an official organiser (not a third-party directory).
- Original HTTPS page contains a masterclass/course signal and explicit vocal/singer signal.
- Page evidence contains a future date signal and contextual text.
- The listing retains the original URL, excerpt, checked timestamp and organiser name.

### Auditions, competitions and other vocal opportunities
- Page was fetched successfully from an official domain in the monitored official-source registry.
- Extractor classifies it as a potential vocal opportunity and finds explicit singer/voice and opportunity signals.
- At least one classified event date or application deadline is current/future.
- Page evidence, source URL and checked timestamp are retained.

## Public listing behaviour

- Records are published automatically with official/verified/published status.
- Only information present in the official page is stated as fact. Unknown fees, eligibility, repertoire, teacher names, exact times and application links remain unspecified and are directed to the original announcement.
- Third-party discovery directories and social posts remain discovery leads until an organiser-owned official source is located.
- Duplicate pages are merged by canonical URL and title; existing manually curated details are preserved.
- Expired application deadlines and event dates are handled by the existing archive/status logic; historical records are not silently deleted.
- A failed fetch, blocked page, ambiguous vocal reference, missing date or non-official domain is not auto-published.

## Automation

The `.github/workflows/auto-publish-official-events.yml` workflow runs every 15 minutes and also reacts to updates to the official discovery datasets. It validates, updates the public JSON catalogues, commits changes and deploys GitHub Pages when the public data changes.
