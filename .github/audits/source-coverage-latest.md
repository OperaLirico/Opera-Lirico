# Weekly source coverage audit

- Cycle: 2026-W51
- Started: 2026-12-14T18:35:14+01:00
- Last updated: 2026-12-14T18:37:40+01:00
- Status: **in_progress**
- Coverage: **36/49** checked; 13 remaining
- Failed/restricted/extraction errors: 2 (restricted: 0)
- Change comparison: first baseline; no previous complete weekly scan exists yet
- Sources with anomalies: 0
- Registered sources: 31; candidate queue entries: 5
- Source review classifications: auto_approved_official=19, auto_approved_third_party=4, duplicate_candidate=1, irrelevant_candidate=7, needs_review=2, pending_manual_review=3
- Official + relevant: 18
- Third-party + relevant: 3
- Needs review / irrelevant / unclassified: 9
- Duplicate candidates (registered): 1
- Inventory SHA-256: eb5923824dd7ade9c7b980d93abe2fbb84adb24b9f1d98f96564f64a768068dd (inventory identity only)

This scan checks page access and normalized text changes. A successful HTTP response is not proof of official identity, opportunity validity, or complete announcement capture. Text hashes are not publisher signatures.
Keyword/vocal signals are discovery clues only. Source identity and relevance are reported separately from HTTP reachability; source-level approval does not approve every notice on a mixed-purpose page.

## Exceptions and changes

### Accademia d'Arte Lirica di Osimo (source-18)
- URL: https://www.accademialiricaosimo.com/
- Status: error / HTTP None
- Last success: not yet successful
- Anomalies: none
- Error: Timeout: Failed to perform, curl: (28) Operation timed out after 25001 milliseconds with 0 bytes received. See https://curl.se/libcurl/c/libcurl-errors.html first for more details.

### Teatro Carlo Felice (source-2)
- URL: https://carlofelice.it/audizioni-e-concorsi/
- Status: error / HTTP None
- Last success: not yet successful
- Anomalies: none
- Error: Timeout: Failed to perform, curl: (28) Connection timed out after 25000 milliseconds. See https://curl.se/libcurl/c/libcurl-errors.html first for more details.

## Coverage limitations

- Pending candidates are monitored separately and are not promoted to approved sources by this scan.
- 403/429, login walls, CAPTCHA and unavailable pages are recorded as monitoring blind spots; no bypass is attempted.
- A page with no vocal keyword signal is an anomaly clue, not proof that the institution has no current opportunity.
- A vocal keyword signal does not establish that a page or individual notice is relevant to classical singers.
