# OperaLab opportunity discovery pilot — 2026-12-11

## Status

Isolated pilot on `pilot/opportunity-discovery-ux`, tracked by [PR #232](https://github.com/OperaLirico/Opera-Lirico/pull/232). Not merged to `main`; not deployed to GitHub Pages. Production HTML, CSS, data and user-facing behavior remain unchanged until review.

## Scope

- Add a dedicated `assets/opportunity-discovery.css` layer scoped to `#open-calls`.
- Load the stylesheet only on the homepage.
- Change the public freshness message: hide internal exact verification timestamps; show a concise reminder only when the verification is older than seven days.
- Preserve existing natural-language search, type/voice filters, official evidence, announcement, application and PDF links.
- Extend the existing Playwright gate to capture desktop/mobile screenshots and exercise natural-language recognition.
- No scraper, source registry, data schema, publishing rule, newsletter, Cloudflare Worker, server or paid API changes.

## Before / after evidence

Screenshots are retained as 14-day GitHub Actions artifacts.

| Capture | Workflow run | Artifact |
|---|---|---|
| Before — desktop and mobile | [Run 48759198163](https://github.com/OperaLirico/Opera-Lirico/actions/runs/48759198163) | `operalab-opportunity-discovery-5fb899a40b051e746a458015d3bd81e0b1641e59` |
| After — desktop and mobile | [Run 48759938783](https://github.com/OperaLirico/Opera-Lirico/actions/runs/48759938783) | `operalab-opportunity-discovery-94e9af42e2b087d213e151d11d9a3a26ce13204b` |

Screenshot filenames in both artifacts:
- `opportunity-discovery-desktop.png`
- `opportunity-discovery-mobile.png`

## Visual findings

### Before
- Desktop showed three narrow cards per row, making long opportunity titles and Chinese descriptions dense.
- Mobile filter labels and controls wrapped awkwardly.
- Deadline text relied on a low-emphasis gold treatment.
- Exact “最近核验” timestamps exposed internal audit metadata rather than a clear user action.

### After
- Desktop uses two columns; tablet/mobile collapse to one column.
- Search is the primary first control; type and voice filters have clear individual labels and touch-friendly control heights.
- Deadline and category labels use the burgundy visual system with stronger contrast.
- Long descriptions, evidence blocks and official links have clearer spacing.
- Internal verification timestamps are removed; only stale records show an actionable re-check reminder.

## Verification

Latest head: `1678affe307f2a509813dba808021e9b0067b972`

- Source quality tests: passed — 266 tests.
- Copy/syntax workflow: passed.
- Secret history scan: passed.
- Responsive browser smoke: passed.
  - 5 pages × 5 viewport widths.
  - 6 existing key interactions.
  - Natural-language opportunity query `30岁 男高音 免费 比赛` recognized as tenor + vocal competition + age 30 + free.
  - No internal verification timestamp shown.
  - Desktop and mobile screenshots uploaded successfully.

An earlier run failed because a legacy test asserted that the old “最近核验” timestamp must be visible. The test was updated to assert the new stale-only public reminder and the pilot's scoped CSS. The latest run is green.

## Next review

Review the screenshots and verify the information hierarchy with real users before deciding whether to merge. Keep the current search/filter semantics and official source links. Do not expand this pilot into schema or crawler changes.
