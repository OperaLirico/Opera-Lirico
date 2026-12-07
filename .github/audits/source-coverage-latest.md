# Weekly source coverage audit

- Cycle: 2026-W50
- Started: 2026-12-07T10:50:57+01:00
- Last updated: 2026-12-07T10:51:24+01:00
- Status: **in_progress**
- Coverage: **12/48** checked; 36 remaining
- Failed/restricted/extraction errors: 0 (restricted: 0)
- Changed normalized text hashes: 5
- Sources with anomalies: 5
- Registered sources: 8; candidate queue entries: 4
- Source review classifications: auto_approved_official=3, auto_approved_third_party=2, duplicate_candidate=1, irrelevant_candidate=3, pending_manual_review=3
- Official + relevant: 3
- Third-party + relevant: 1
- Needs review / irrelevant / unclassified: 3
- Duplicate candidates (registered): 1
- Inventory SHA-256: b790f41c8eb6aead51e38bd529617ee6565734d402a34b44783cafa1753cf684 (inventory identity only)

This scan checks page access and normalized text changes. A successful HTTP response is not proof of official identity, opportunity validity, or complete announcement capture. Text hashes are not publisher signatures.
Keyword/vocal signals are discovery clues only. Source identity and relevance are reported separately from HTTP reachability; source-level approval does not approve every notice on a mixed-purpose page.

## Exceptions and changes

### Provinispettacolo — Musica (candidate-1)
- URL: https://www.provinispettacolo.it/casting/musica/
- Status: ok / HTTP 200
- Last success: 2026-12-07T10:50:57+01:00
- Anomalies: normalized_page_text_changed

### Teatro alla Scala (source-1)
- URL: https://www.teatroallascala.org/it/il-teatro/lavora-con-noi/concorsi-e-audizioni-coro.html
- Status: ok / HTTP 200
- Last success: 2026-12-07T10:50:57+01:00
- Anomalies: normalized_page_text_changed

### Teatro Lirico Sperimentale di Spoleto (source-10)
- URL: https://www.tls-belli.it/
- Status: ok / HTTP 200
- Last success: 2026-12-07T10:50:57+01:00
- Anomalies: normalized_page_text_changed

### Audizioni - MusicalMusical (source-101)
- URL: https://www.musical.it/audizioni/
- Status: ok / HTTP 200
- Last success: 2026-12-07T10:50:57+01:00
- Anomalies: normalized_page_text_changed

### Audizioni Cantanti Lirici e Professori d'Orchestra a cura di Opera e L (source-102)
- URL: https://www.castingeprovini.com/audizioni-cantanti-lirici-professori-dorchestra-roma/
- Status: ok / HTTP 200
- Last success: 2026-12-07T10:50:57+01:00
- Anomalies: normalized_page_text_changed

## Coverage limitations

- Pending candidates are monitored separately and are not promoted to approved sources by this scan.
- 403/429, login walls, CAPTCHA and unavailable pages are recorded as monitoring blind spots; no bypass is attempted.
- A page with no vocal keyword signal is an anomaly clue, not proof that the institution has no current opportunity.
- A vocal keyword signal does not establish that a page or individual notice is relevant to classical singers.
