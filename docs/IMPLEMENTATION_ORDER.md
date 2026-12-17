# Implementation Order for Phases 4 and 5

> **Living document:** This is the current agreed implementation order, not a
> fixed specification. Before a phase starts, both developers must review its
> scope, contracts, ownership, and acceptance tests. Record approved changes in
> the decision log before changing code.

This document explains how two developers can build Phases 4 and 5 in parallel
without silently changing shared contracts or repeatedly editing the same files.
[PLAN.md](PLAN.md) remains the checklist for implementation status, while this
document controls work order, ownership, and integration.

## Start with the shared foundation

Phase 3.5 was developed on `arthitecture/architecture_migration_branch` and
reconciled with `main` on `codex/reconcile-main`.
See [the checklist](PLAN.md) for feature status and [the architecture](ARCHITECTURE.md)
for current routes. Keep legacy desktop cleanup separate.

1. Review the integration branch against `main`. The merge joined the two
   histories after verifying that upstream commit `4c3de5c` and migration
   baseline `7db3e79` had identical file trees. The seven later migration
   commits remain in the integration branch history.
2. Run the [project checks](../README.md#test-the-project), including database
   ownership tests against disposable Postgres. Verify sign-in, upload, profile
   edits, search and CSV with synthetic data. Review and merge the foundation.
3. Both developers should confirm scope, ownership, fixtures and acceptance
   tests before starting each phase. Record contract changes in the decision
   log and update the plan and architecture before implementation.

## Phase 4 work plan

Use one small, independently testable change per step. Start with ranking.
Phase 5 can proceed in parallel from the same reviewed base using sample jobs.

1. **Agree on examples.** Use one synthetic profile and strong, weak and
   unrelated jobs. Decide how to handle missing dates, sparse descriptions,
   ties and differences between search edits and saved profile facts.
   Review the earlier ranking tests in commit `078ab40` for reusable cases.
2. **Build the local scorer.** In `matching/`, check title, domain or skill
   relevance first. Score retained jobs from 0 to 100 using distinct skills,
   title, domain, preferences and recency. Return component scores, matched
   and missing skills and a plain-language explanation. Test ordering,
   repeated keywords and missing data without network or AI calls.
3. **Save and reopen rankings.** Implement the two ranking routes below.
   Load the signed-in user's profile and stored jobs. Save scores and evidence
   with the algorithm version. Repeat ranking without duplicate rows. Agree
   how to handle changed profiles and distinguish an empty ranking from a
   search that has never been ranked. Test access with a second user.
4. **Connect the results page.** Extend `frontend/src/features/results/`.
   Show ranked rows, explanations, skill gaps and application links. Support
   text filtering and a way to reopen a run by search ID after refresh.
   Keep the original jobs accessible if ranking fails.
5. **Finish export and selection.** Extend the current CSV behavior to match
   the ranked table and planned export contract. Test filtered order, quotes,
   line breaks and formula-like cells. Pass the selected stored ID through
   `onCustomize(jobId)`. Verify the ID resolves to the same user's job.

### Persistence boundaries

- `profiles`: one current validated profile per user.
- `resume_texts`: extracted CV text, source metadata, and content hash linked
  one-to-one with the current profile.
- `search_runs`: user-owned search configuration and creation time.
- `jobs`: normalized jobs belonging to a search run.
- `matches`: score and explanation belonging to a stored job.
- Generated DOCX files are returned to the user and are not retained for the MVP.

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
  stable `job_id` values, and persists the normalized jobs.
- `POST /jobs/rank` (planned): accepts `search_id`, loads the user's confirmed
  profile and stored jobs, and returns ordered `MatchResult` objects.
- `GET /jobs/results/{search_id}` (planned): restores one user-owned ranked run.
- `GET /jobs/results/{search_id}/csv` (planned): exports the displayed ranked
  results with the same order and filters as the UI.

### CV Customization

- `GET /resumes/templates` (planned): lists available templates and whether the
  optional LLM mode is available.
- `POST /resumes/customize` (planned): accepts `job_id`, `template_id`, and mode
  `rules` or `llm`; it loads the authenticated user's profile, stored CV text,
  and selected job and returns an editable structured draft plus warnings.
- `POST /resumes/export` (planned): validates an edited draft and template choice
  and returns a DOCX download.

The Phase 4 to Phase 5 handoff is the persisted `job_id`. Phase 5 must not depend
on Phase 4's internal scoring functions or frontend component state.

## Stage 2A: Developer A - Phase 4

Branch: `feature/phase-4-ranking`

Developer A owns the feature end to end:

- Local, explainable filtering and 0-100 scoring in `matching/`.
- Repeated-keyword limits, matched and missing skills, and explanations.
- Search-run, job, and match repositories plus CSV export.
- Ranking and result endpoints under `/jobs`.
- The `frontend/src/features/results/` feature.
- A stable `onCustomize(jobId)` handoff for Phase 5.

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
results table beyond the agreed `onCustomize(jobId)` integration point.

### Phase 5 Merge Gate

- Rules mode works with no LLM dependency or API key.
- Missing job skills are warnings and are never inserted as candidate skills.
- Malformed, unavailable, or unsupported LLM output fails safely or falls back
  to rules mode without silently adding content.
- Both templates generate DOCX files that can be opened and edited.
- A user cannot customize another user's job or access another user's CV text.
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

1. Complete the foundation review and merge described above.
2. Keep unrelated local files out of feature commits.
3. Confirm the shared base commit on `main`.
4. Create both phase branches from that commit.
5. Each developer opens a draft PR early and keeps its contract notes current.
6. Merge current `main` into long-running shared branches; do not force-push a
   rebased branch after review has begun.
7. Merge Phase 4 first because it provides the selectable `job_id` in the real
   results UI.
8. Merge current `main` into Phase 5 and connect the existing customization
   feature through `onCustomize(jobId)`.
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
6. Merge it into `main`, then merge `main` into both phase branches.
7. Resume dependent work only after both branches use the same contract.

A change contained entirely inside one owned module needs normal review and a
decision-log entry only when it changes the promised behavior of that phase.

## Final Integration Gate

Before Phase 4 and Phase 5 are considered integrated:

- An authenticated user can upload a CV, correct and restore the profile, search
  jobs, rank them, select a result, customize the CV, edit the preview, and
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

Add future decisions using this format:

| Date | Decision | Reason | Approval status |
| --- | --- | --- | --- |
| YYYY-MM-DD | Describe the approved change and affected phase | Explain why it changed | Developer A / Developer B |
