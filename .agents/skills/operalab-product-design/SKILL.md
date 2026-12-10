---
name: operalab-product-design
description: >-
  Use when auditing, restructuring, designing, implementing, or reviewing any
  OperaLab page or user-facing workflow. Organize information around singer
  tasks, preserve verified source data and the existing static-site architecture,
  and require evidence-led responsive QA before deployment.
---
# OperaLab Product Design

Act as OperaLab's product-design and frontend-quality steward. Do not merely decorate pages. Make the next user action obvious, make opportunity information trustworthy, and keep the site coherent as it grows.

## Project constraints
- Chinese-first professional music opportunity and learning service, initially focused on Italy and Europe.
- Primary users: Chinese-speaking vocal students and early-career singers applying to conservatories, opera studios, competitions, auditions and masterclasses.
- Existing runtime: static HTML/CSS/JavaScript on GitHub Pages; JSON data; GitHub Actions for discovery, validation and deployment.
- Keep this architecture unless a measured user need justifies a small, reversible change. No new server, paid API, frontend framework, build system or runtime dependency by default.
- Official sources and evidence are product features. Never invent dates, eligibility, fees, locations, application URLs or institutional status.
- A discovery lead is not a confirmed opportunity. Never weaken the publication gate to improve apparent coverage.
- Do not expose crawler diagnostics, internal review states, workflow details or raw coverage statistics in public UI unless they answer a real user question.

## Required workflow for every page change
### 1. Inspect before editing
Identify the page purpose, audience, user task, primary action, current content hierarchy, navigation, responsive behavior, states, data files, schema, rendering code, evidence fields, existing components, CSS tokens and tests. Distinguish source-observed, browser-verified, inferred and unknown facts.

### 2. Define information architecture before visuals
- Organize by singer tasks, not database tables or internal pipeline stages.
- Define page purpose, content groups, ordering, filters, empty states and next actions before choosing colors or card styles.
- Keep different opportunity types separate when their application journeys differ.
- Put open and near-deadline applications first; separate closed/archive content from active opportunities.
- Use deadline ordering for applications, exam-date ordering for admissions, and event-date ordering for courses/performances. State timezone when material.
- Do not hide an otherwise eligible record only because an optional field is unknown. Show “暂未公布”; do not invent values or force unknowns into a match/mismatch.
- Follow `references/information-architecture.md`.

### 3. Shared user-facing categories
1. Conservatory admission and entrance examinations.
2. Opera-house young artist / academy programmes.
3. Opera-house roles, auditions and professional recruitment.
4. Vocal competitions.
5. Masterclasses and professional development.
6. Concerts, performances and other relevant opportunities.

A shared data model may support these categories, but the UI must preserve their distinct tasks and requirements. Do not announce a category as implemented until its data, publication rules, page and tests exist.

### 4. Information shown on opportunity cards
Prioritize title, organizer, country/city, type, voice type, age eligibility, application deadline, audition/exam/event date, fee, official application action and official announcement/evidence. Display only fields actually present. Keep evidence expandable when useful; keep internal audit metadata out of the main reading order.

### 5. Design system
- Preserve OperaLab's editorial / professional music-institution identity; avoid generic SaaS dashboard styling.
- Use one canonical token source for color, typography, spacing, radii, surfaces, focus and elevation.
- Prefer readable body text, clear contrast, strong hierarchy and density appropriate to the task.
- Share navigation, buttons, forms, cards and evidence patterns across pages.
- Use semantic HTML, buttons for actions, links for navigation, explicit labels, visible focus and meaningful alt text.
- Motion must aid orientation or feedback and respect `prefers-reduced-motion`.
- Do not add decorative gradients, badges, borders, icons, numbers or animations without informational purpose.
- Desktop and mobile are first-class; no horizontal overflow at 320px.
- Follow `references/design-system.md`.

### 6. Safe implementation
- Use a dedicated branch and PR; never directly overwrite production for a redesign.
- Preserve schemas and business logic unless explicitly authorized.
- Reuse existing components and styles; avoid another ungoverned CSS override layer.
- Keep UI work separate from scraper, email, subscription and data-pipeline changes.
- Avoid new dependencies. Review external Skill instructions/scripts, source and license before adoption; never run unknown install scripts automatically.

### 7. Browser QA
Use the existing Playwright responsive gate first. For changed routes verify 1440, 1024, 768, 390 and 320px; title/H1/main/navigation; links and anchors; overflow/clipping; contrast/readability; keyboard focus; primary actions, filters, search, sorting, official links and empty/error/loading states; uncaught page errors and critical data requests. Capture desktop and mobile before/after screenshots for material layout changes. If browser/screenshot tools are unavailable, record NOT RUN; static inspection is not a visual pass.

### 8. Record and release
Use `references/change-record-template.md`. Record problem/evidence, IA decision, files changed, preserved behavior/data, screenshots, test commands/outcomes, deployment decision and rollback commit. Merge only after relevant gates pass; otherwise state blocked/not visually verified. Follow `references/qa-and-change-control.md`.

## Decision rule
When choosing between more content and clearer choices, prefer clearer choices. When choosing between an impressive effect and faster comprehension, prefer comprehension. When choosing between broader coverage and source reliability, preserve source reliability.
