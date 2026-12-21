# IMSLP absorption — OperaLab adapter
2026-12-21. Proposal only. ERA evidence: https://github.com/wl19971007-lgtm/ERA/pull/32.
Reuse data/repertoire-score.schema.json and docs/repertoire-score-viewer-implementation.md; do not add a second score schema or viewer.
Existing contract already separates edition metadata, rights, territories and access mode. New value: resource purpose, completeness and stricter semantic validation. The schema requires fields for embedded_viewer but permits null file_url, rights_basis, rights_checked_at and viewer_engine, and empty territories. A schema-valid object is therefore not necessarily publishable. Verify whether existing application validation closes this gap before changing code.
## Minimal slice
One existing curated aria with two synthetic edition fixtures (not published records). Display language, vocal-score purpose, edition and completeness as known/unknown; external source link only unless independently cleared. Consider optional language, resource_kind, completeness_note only after inspecting current repertoire records. No new framework.
## Acceptance
- Existing canonical aria ID unchanged; full opera score not mislabelled as standalone aria.
- Unknown rights, null/blank evidence, empty territories or territory mismatch never permit embedding.
- External link distinct from viewer; missing pages and unknown completeness distinct.
- Valid cleared fixture may enter viewer only with nonempty verified rights basis, date, HTTPS file and compatible engine.
- 375px layout, keyboard focus, descriptive links and failed-load fallback tested.
- No copying scans or recording assets. No legal conclusion from IMSLP labels alone.
Rollback: remove optional display/validation additions from isolated branch, preserve existing record IDs and data. Tests proposed, not executed. No production changes.
