# Isolated PDF parser evaluation

This directory is deliberately isolated from the production opportunity pipeline.

## Current state

- Production mirrors selected official admission PDFs into data/pdfs/.
- audit_pdf_integrity.py records local file size, PDF magic bytes and SHA-256.
- SHA-256 establishes byte consistency only. It does not prove who published a PDF.
- No publisher digital signature is currently marked as verified.
- Docling is pinned only in this isolated experiment; it is not part of production requirements.
- The evaluation workflow is limited to this experiment branch or manual dispatch and uploads a report artifact only.

## Local control · 2026-12-28

Run `PYTHONPATH=. OMP_THREAD_LIMIT=1 python experiments/pdf-parser/scan_control.py` from the root with Poppler and Tesseract English data. No installation or network needed on the test machine. This is a localization check, not an automatic release test. Count each case-insensitive alphanumeric token once on the same page, within 25/1000 on each axis. The notice uses box origins from the text layer and is a positive control. The facsimile uses provisional visual marks. Times exclude preparing the page images. PDF extraction reads all pages, OCR reads only the tested pages.

| File and target | Poppler 25.03.0 | Tesseract 5.5.0, PSM 11 |
|---|---|---|
| Bologna 2026/27 notice p. 2, three date tokens | 3/3 in 0.09 s | 3/3 in 1.57 s |
| Millard 1874, 12 marks over four pages | 0/12 in 0.02 s | 4/12 in 5.71 s |

**PARTIAL**. OCR found p, pp and smorz. on p. 3 and p on p. 4. Single letters may be incidental. Keep the existing text-first path and manual review of the scans. No new OCR deployment. MinerU, Surya and Docling have no comparable run on this pair. Do not rank them using the November conversion counts.

## Docling pilot

The isolated pin moves from 2.148.0 to 2.154.0 for [GHSA-73f3-fm24-hwwp](https://github.com/docling-project/docling/security/advisories/GHSA-73f3-fm24-hwwp). Our PDF pilot uses Python rather than the affected CLI. On 2026-12-28, checked both MIT wheels against PyPI digests, the matching docling-slim version and the four imported classes statically. Full model conversion on this pin remains unverified. Keep this isolated from daily tasks.

Run the evaluation script after installing requirements.txt, or run the isolated GitHub Actions workflow. It checks each selected local mirror against the existing SHA-256 manifest before parsing.

The report records Docling version, file hash, conversion status and runtime; page count, text-provenance coverage, table count and low-text page flags; and page-numbered snippets for dates, voice types, deadlines, fees, eligibility, application terms and repertoire.

Low-text pages are review flags only. They do not prove that a page is scanned. All extraction remains pending_manual_review, is_verified=false, and ineligible for publication.

## Safe evaluation sequence

1. Keep the original file, official URL, retrieval timestamp, byte size and SHA-256 unchanged.
2. Run Docling only in this isolated experiment; do not connect it to production data writes.
3. Compare extracted text and fields against manually checked page-level evidence.
4. Record page numbers, short evidence excerpts, confidence and parser version.
5. Only consider a production integration after repeatable tests show acceptable precision and recall on representative real samples.

## Explicit non-goals

- No OCR result is automatically published.
- No signature status is inferred from SHA-256, filename, domain, or a successful HTTP response.
- No proxy, stealth, login session, paid parser service or access-control bypass is used.


## First real-sample result (10 November 2026)

Docling 2.148.0 converted all 5 selected local PDFs successfully. All 5 SHA-256 values matched the existing integrity manifest. The sample set covered 61 pages in total; all 61 pages had text provenance, no page was flagged as low-text, and 5 tables were detected in one document. Runtime was approximately 210 seconds for the five conversions.

This is a parser execution result, not an accuracy certification:
- The sample set includes non-vocal controls and historical/administrative documents, not five current vocal opportunities.
- A keyword hit such as “basso” can refer to an instrument (for example “basso tuba”), not a singer voice. The report therefore calls these “voice term candidates” and separately reports vocal and instrument context; it never assigns voice types automatically.
- No scanned/image-only sample has yet been confirmed, so OCR recall on genuinely scanned pages remains untested.
- No publisher digital signature was verified.
- Extracted evidence is not written to opportunities.json and is never publication-eligible without human review.
