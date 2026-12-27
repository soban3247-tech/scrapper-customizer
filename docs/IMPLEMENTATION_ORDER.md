# Implementation Order for Phases 4 and 5

> **Living document:** This is the current agreed implementation order, not a
> fixed specification. Before a phase starts, both developers must review its
> scope, contracts, ownership, and acceptance tests. Record approved changes in
> the decision log before changing code.

This document explains how two developers can build Phases 4 and 5 in parallel
without silently changing shared contracts or repeatedly editing the same files.
[PLAN.md](PLAN.md) remains the checklist for implementation status, while this
document controls work order, ownership, and integration.

## CV and matching work order

1. Store ordered sections and links with the owner’s extracted CV. Recognize
   contact details, summary, skills, experience, projects, education and
   certifications. Preserve unfamiliar text. Let users review links.
2. Build stable groups from job evidence and reviewed skills. Support mixed
   stacks beyond AI + Cloud. Keep historical group identifiers for saved runs.
3. Compare each posting with the original and edited CV. Explain recognized
   skills, missing terms and coverage. Report unavailable evidence explicitly.
   These estimates describe keyword coverage, not employer screening outcomes.
4. Create one reusable draft per group. Prioritize supported skills and projects,
   preserve dates, employers, metrics and link targets. Keep downloadable Word
   files and provide a selectable-text, sans-serif PDF. Compare text extraction
   and link targets after export. Evaluate LaTeX against the supplied layout
   before adopting a compiler dependency.

## Phase 4 work plan

The shared foundation was merged into `dev` in PR #20. Use `dev` for integration.

**Implemented in search.** Each posting appears once. Title, tags and description
determine the stack. Title evidence, distinct terms and matched skills select
up to two disciplines in a stable order. Unrecognized disciplines fall back to
matched skills, posting tags and finally Other. Search skills account for
60 points and title word coverage for 40. With no skills the title gets all 100.
Each skill counts once. Ties favor recent postings, then title and URL. Groups
appear in order of their highest match. CSV follows the displayed order.

**Implemented in search history.** Automatic stack search uses the saved CV to
add up to four queries to the reviewed title. Results are deduplicated across
queries and ranked against the closest title. Each run stores a versioned
ranking snapshot. Users can reopen up to 20 recent runs in the workspace.
Older runs are scored with their original title and skills on read.

**Remaining work**

1. Add saved-profile ranking, skill gaps, relevance filtering and explanations.
   Test sparse descriptions, ties, missing dates and repeated terms.
2. Add text filtering and ranked CSV columns. Pass `onCustomize(searchId, stack)`
   from the group heading. Keep each application link on its own posting.
3. In Phase 5, load the owned group and count shared requirements once per
   posting. Highlight verified experience relevant to common requirements.
   Choose one of two templates, edit one draft and download a reusable DOCX.
   Test that ten postings in one group need only one draft and ten Apply links.

### Persistence boundaries

- `profiles`: one current validated profile per user.
- `resume_texts`: extracted CV text, sections, links, source metadata, and content hash linked
  one-to-one with the current profile.
- `search_runs`: user-owned search configuration and creation time.
- `jobs`: normalized jobs belonging to a search run.
- `matches`: score and explanation belonging to a stored job.
- Generated PDF and DOCX files are returned to the user and are not retained for the MVP.

The application uses one shared hosted Supabase project/database. The retention
policy targets 90 days for searches, jobs and matches. Verify expiry before release. CI uses a disposable PostgreSQL
service and does not use shared-project credentials.

Extracted CV text is sensitive personal data. Every read, write, update, export,
and delete must be scoped to the authenticated user. Supabase Row Level Security
provides defense in depth; FastAPI must still enforce ownership in its queries.

## API contracts

All routes listed below require a bearer token once implemented. Current routes
already require one.

### Profiles

- `POST /profiles/extract` (current): accepts a PDF or DOCX, extracts a
  `Profile`, and transactionally saves the extracted text and initial profile.
- `GET /profiles/current` (current): returns the authenticated user's saved
  profile, but never returns the stored raw CV text to the browser.
- `PUT /profiles/current` (current): validates and saves user corrections to the
  current profile without replacing the stored CV text.
- `DELETE /profiles/current` (current): deletes the user's profile and stored CV
  text plus dependent matches. Search history remains separate.

### Search and Ranking

- `POST /jobs/search` (current): runs selected scrapers, returns `search_id` and
  stable `job_id` values, and persists the normalized jobs. Each response row
  includes `match` with `stack`, `score`, `title_match` and `matched_skills`.
- `POST /jobs/rank` (planned): accepts `search_id`, loads the user's confirmed
  profile and stored jobs, and returns ordered `MatchResult` objects.
- `GET /jobs/results` (current): lists the user’s 20 latest searches.
- `GET /jobs/results/{search_id}` (current): restores one user-owned ranked run.
- `GET /jobs/results/{search_id}/csv` (planned): exports the displayed ranked
  results with the same order and filters as the UI.

### CV Customization

- `GET /resumes/templates` (current): lists Classic and Modern.
- `POST /resumes/customize` (current): accepts `search_id` and `stack`; it loads the authenticated user's profile, stored CV text,
  and all jobs in the selected group and returns an editable structured draft plus warnings.
- `POST /resumes/preview?page=1` (current) renders a PNG from the same PDF as
  the download. Page count and actual page number are returned in headers.
- `POST /resumes/export` (current): validates the group, edited draft and template choice
  and returns PDF or DOCX.

The Phase 4 to Phase 5 handoff is the pair `(search_id, stack)`. Phase 5 must not depend
on Phase 4's internal scoring functions or frontend component state.

## Stage 2A: Developer A - Phase 4

Branch: `feature/phase-4-ranking`

Developer A owns the feature end to end:

- Local, explainable filtering and 0-100 scoring in `matching/`.
- Repeated-keyword limits, matched and missing skills, and explanations.
- Search-run, job, and match repositories plus CSV export.
- Ranking and result endpoints under `/jobs`.
- The `frontend/src/features/results/` feature.
- A stable `onCustomize(searchId, stack)` handoff for Phase 5.

Developer A must not implement CV rewriting, template rendering, or customizer
UI. Any required change to a shared model or planned API contract follows the
contract-change process below.

### Phase 4 Merge Gate

- Strong matches rank above weak matches; unrelated jobs are removed.
- Scores remain within 0-100 and repeated terms cannot dominate a score.
- Missing descriptions and dates are handled predictably.
- Results contain matched skills, missing skills, and a useful explanation.
- Saved searches and CSV exports are accessible only to their owner.
- CSV ordering matches the displayed ordering and safely escapes text.
- Backend tests, frontend lint, and frontend build pass.

## Stage 2B: Developer B - Phase 5

Branch: `feature/phase-5-customization`

Developer B develops against fixed `Profile`, `Job`, and stored-CV fixtures, so
work can proceed without waiting for the Phase 4 ranking algorithm.

Developer B owns:

- Rule-based selection and ordering of existing CV content in `customizer/`.
- Optional LLM rewriting when the server has `OPENAI_API_KEY` configured.
- Unsupported-skill warnings and validation against stored CV facts.
- Template discovery, customization, and DOCX export endpoints.
- Two professional DOCX templates.
- The `frontend/src/features/cv-customizer/` preview and export feature.

Rules mode is always available and must not invent facts. LLM output is
untrusted: rewritten items must retain links to source content, numerical claims
must be preserved, newly claimed skills must be rejected, and the user must
review an editable preview before export. The LLM key remains server-side.

Developer B must not change ranking behavior, job-result persistence, or the
results table beyond the agreed `onCustomize(searchId, stack)` integration point.

### Phase 5 Merge Gate

- Rules mode works with no LLM dependency or API key.
- Missing job skills are warnings and are never inserted as candidate skills.
- Malformed, unavailable, or unsupported LLM output fails safely or falls back
  to rules mode without silently adding content.
- Both templates generate DOCX files that can be opened and edited.
- A user cannot customize another user's group or access another user's CV text.
- Backend tests, frontend lint, and frontend build pass.

## File Ownership and Conflict Prevention

| Area | Primary owner during parallel work |
| --- | --- |
| `backend/src/job_assistant/matching/` and Phase 4 tests | Developer A |
| Job-result storage/export and `/jobs` ranking routes | Developer A |
| `frontend/src/features/results/` | Developer A |
| `backend/src/job_assistant/customizer/` and Phase 5 tests | Developer B |
| `/resumes` routes, schemas, and DOCX templates | Developer B |
| `frontend/src/features/cv-customizer/` | Developer B |
| Shared models, API client, application bootstrap, migrations, dependency locks, global CSS | Protected shared files |

Protected shared files require advance notice and review from the other
developer. Prefer a small contract PR over including shared changes inside a
large feature PR.

## Git and Merge Order

1. Use the integrated foundation on `dev`.
2. Keep unrelated local files out of feature commits.
3. Confirm the shared base commit on `dev`.
4. Create both phase branches from that commit.
5. Each developer opens a draft PR early and keeps its contract notes current.
6. Merge current `dev` into long-running shared branches; do not force-push a
   rebased branch after review has begun.
7. Merge Phase 4 first because it provides the selectable stack group in the real
   results UI.
8. Merge current `dev` into Phase 5 and connect the existing customization
   feature through `onCustomize(searchId, stack)`.
9. Merge Phase 5, then use a small integration PR for cross-feature fixes and
   documentation updates. Do not hide new feature work in that PR.

Each PR must contain focused tests and must not include unrelated formatting,
generated files, real CVs, credentials, databases, or outputs.

## Contract-Change Process

When a proposed change affects authentication, shared models, database schema,
API requests or responses, or the Phase 4/5 handoff:

1. Pause only the work affected by the change.
2. Add a proposed entry to the decision log with impacted branches.
3. Both developers review and approve the new contract.
4. Update PLAN, ARCHITECTURE, and this document where applicable.
5. Implement the contract in a small separate PR with tests.
6. Merge it into `dev`, then merge `dev` into both phase branches.
7. Resume dependent work only after both branches use the same contract.

A change contained entirely inside one owned module needs normal review and a
decision-log entry only when it changes the promised behavior of that phase.

## Final Integration Gate

Before Phase 4 and Phase 5 are considered integrated:

- An authenticated user can upload a CV, correct and restore the profile, search
  jobs, rank them, select a group, customize the CV, edit the preview, and
  download either template.
- A second user cannot access the first user's profile, CV text, jobs, matches,
  CSV, draft, or export.
- Empty, loading, validation, source-failure, unavailable-LLM, and export-failure
  states are visible and recoverable.
- The backend test suite, frontend lint, and production frontend build pass.
- One complete browser workflow passes with synthetic CV data.
- Documentation describes actual behavior and planned behavior separately.

## Decision Log

The entries below preserve the original decisions and approval status. Record
new decisions separately.

| Date | Decision | Reason | Approval status |
| --- | --- | --- | --- |
| 2026-08-15 | Plan Supabase Postgres and Auth for hosted persistence | One service provides database identity and authenticated user ownership | Project owner accepted; team review required |
| 2026-08-15 | Store extracted CV text, not the uploaded file | Phase 5 needs original content while avoiding permanent raw-file retention | Project owner accepted; team review required |
| 2026-08-15 | Run Phase 4 and Phase 5 in parallel after a shared foundation | Stable IDs and contracts remove the algorithm dependency between the phases | Project owner accepted; team review required |
| 2026-08-15 | Make rules mode mandatory and LLM rewriting optional | The workflow remains usable without cost while allowing improved wording | Project owner accepted; team review required |
| 2026-08-21 | Use one shared Supabase project/database for the current MVP stage | Separate persistent environments are unnecessary at the current scale | Project owner accepted |
| 2026-08-21 | Use verified email/password and one current profile per user | Keeps the first authenticated workflow simple and ownership unambiguous | Working default accepted for implementation |
| 2026-08-21 | Retain search history for 90 days and retain no raw/generated files | Supports later sessions while minimizing sensitive and generated data | Working default accepted for implementation |
| 2026-12-28 | Generate one CV per selected stack group | Reuse a draft across similar jobs | Owner requested group workflow. Proposed key is search ID and stack label |

Add future decisions using this format:

| Date | Decision | Reason | Approval status |
| --- | --- | --- | --- |
| YYYY-MM-DD | Describe the approved change and affected phase | Explain why it changed | Developer A / Developer B |
