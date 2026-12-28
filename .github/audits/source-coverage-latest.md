# Weekly source coverage audit

- Cycle: 2026-W53
- Started: 2026-12-28T20:18:56+01:00
- Last updated: 2026-12-28T20:20:02+01:00
- Status: **in_progress**
- Coverage: **24/49** checked; 25 remaining
- Failed/restricted/extraction errors: 1 (restricted: 0)
- Changed normalized text hashes: 8
- Sources with anomalies: 8
- Registered sources: 19; candidate queue entries: 5
- Source review classifications: auto_approved_official=8, auto_approved_third_party=3, duplicate_candidate=1, irrelevant_candidate=7, needs_review=2, pending_manual_review=3
- Official + relevant: 7
- Third-party + relevant: 2
- Needs review / irrelevant / unclassified: 9
- Duplicate candidates (registered): 1
- Inventory SHA-256: eb5923824dd7ade9c7b980d93abe2fbb84adb24b9f1d98f96564f64a768068dd (inventory identity only)

This scan checks page access and normalized text changes. A successful HTTP response is not proof of official identity, opportunity validity, or complete announcement capture. Text hashes are not publisher signatures.
Keyword/vocal signals are discovery clues only. Source identity and relevance are reported separately from HTTP reachability; source-level approval does not approve every notice on a mixed-purpose page.

## Exceptions and changes

### Provinispettacolo — Musica (candidate-1)
- URL: https://www.provinispettacolo.it/casting/musica/
- Status: ok / HTTP 200
- Last success: 2026-12-28T20:18:56+01:00
- Anomalies: normalized_page_text_changed

### Teatro Lirico Sperimentale di Spoleto — 81st International Singing Competition (candidate-2)
- URL: https://tls-belli.it/concorso-di-canto/
- Status: ok / HTTP 200
- Last success: 2026-12-28T20:18:56+01:00
- Anomalies: normalized_page_text_changed

### Teatro Lirico Sperimentale di Spoleto (source-10)
- URL: https://www.tls-belli.it/
- Status: ok / HTTP 200
- Last success: 2026-12-28T20:18:56+01:00
- Anomalies: normalized_page_text_changed

### Audizioni Cantanti Lirici e Professori d'Orchestra a cura di Opera e L (source-102)
- URL: https://www.castingeprovini.com/audizioni-cantanti-lirici-professori-dorchestra-roma/
- Status: ok / HTTP 200
- Last success: 2026-12-28T20:18:56+01:00
- Anomalies: normalized_page_text_changed

### Audizioni attori e attrici per la commedia brillante "Napule è" (source-117)
- URL: https://www.attoricasting.it/casting-teatro/audizioni-attori-e-attrici-per-la-commedia-brillante-napule-e/91421/
- Status: ok / HTTP 200
- Last success: 2026-12-28T20:19:30+01:00
- Anomalies: normalized_page_text_changed

### Ente Lirico Italiano - Premio E.L.I. (source-12)
- URL: https://www.enteliricoitaliano.it/premioeli/bando-concorso-2026/
- Status: ok / HTTP 200
- Last success: 2026-12-28T20:19:30+01:00
- Anomalies: normalized_page_text_changed

### Concorsi 2026 / Primo Oboe - Orchestra della Toscana (source-120)
- URL: https://www.orchestradellatoscana.it/concorsi-2026-primo-oboe/
- Status: http_error / HTTP 404
- Last success: 2026-12-14T18:35:47+01:00
- Anomalies: none

### Casting Robin Hood: cercasi attori, cantanti e ballerini per spettacol (source-121)
- URL: https://www.provinispettacolo.it/casting-robin-hood-prima-della-leggenda-piemonte/
- Status: ok / HTTP 200
- Last success: 2026-12-28T20:19:30+01:00
- Anomalies: normalized_page_text_changed

### Teatro La Fenice - 招募与选拔 (source-16)
- URL: https://www.teatrolafenice.it/fondazione-teatro-la-fenice/lavora-con-noi/
- Status: ok / HTTP 200
- Last success: 2026-12-28T20:19:30+01:00
- Anomalies: normalized_page_text_changed

## Coverage limitations

- Pending candidates are monitored separately and are not promoted to approved sources by this scan.
- 403/429, login walls, CAPTCHA and unavailable pages are recorded as monitoring blind spots; no bypass is attempted.
- A page with no vocal keyword signal is an anomaly clue, not proof that the institution has no current opportunity.
- A vocal keyword signal does not establish that a page or individual notice is relevant to classical singers.
