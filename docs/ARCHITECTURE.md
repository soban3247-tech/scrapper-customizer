# Job Scraper and CV Customizer Architecture

## Goal

The application helps a job seeker upload a CV, confirm the extracted profile,
search selected job sources, understand ranked matches, and generate an honest
CV for each selected stack. It must never invent skills, education, or experience.

This document separates the **current implementation** from the **planned
architecture**. Planned decisions may change during the required phase review in
[IMPLEMENTATION_ORDER.md](IMPLEMENTATION_ORDER.md).

## Current Implementation

The Next.js workspace uses Supabase Auth. FastAPI validates the bearer token
for profile and search requests. SQLAlchemy writes user-owned data to Supabase
Postgres. Alembic manages the schema.

- Uploading a CV saves the extracted text and profile. The raw file is discarded.
- Profile settings load, update and delete the current profile.
- Search collects jobs from selected sources, removes duplicate links, applies
  date, location and remote filters, and saves the run and jobs with stable IDs.
- Search returns each job with a match containing its stack, score, title overlap
  and matched skills. The browser exports links in grouped display order.
  Searches can expand into CV-based stack queries. Versioned ranking snapshots
  are stored with each search run and restored from the workspace history.

Business modules must not depend on Next.js, FastAPI, or Supabase-specific HTTP
APIs. They consume shared models and repository interfaces so they remain
independently testable.

## Project Structure

```text
frontend/
    src/app/                       Next.js pages and layouts
    src/components/                Shared visual components
    src/features/
        cv-upload/                 Upload and profile review UI
        job-search/                Search configuration UI
        auth/                      Sign-in and session handling
        profile/                   Saved profile settings
        results/                   Current job list and browser CSV export
        cv-customizer/             CV editing, comparison and export
    src/lib/                       FastAPI client and frontend helpers

backend/
    src/job_assistant/
        api/
            main.py                FastAPI entry point
            routes/                Routes grouped by feature
        models/                    Profile, Job, SearchConfig, MatchResult
        resume/                    PDF/DOCX reading and profile extraction
        scrapers/                  One adapter per job source
        matching/                  Stack grouping and search scoring
        db/                        SQLAlchemy records and row-level security context
        persistence/               Profile and search services
        storage/                   Legacy SQLite compatibility
        customizer/                CV tailoring and rendering
    tests/                         Unit and integration tests
    UI.py                          Temporary Tkinter compatibility app
    requirements.txt              Core Python dependencies
    requirements-ai.txt           Optional AI dependencies

docs/                              Project documentation
templates/                         Template assets (DOCX planned)
data/                              Legacy local SQLite files
uploads/                           Private local uploads, not committed
outputs/                           Generated local files, not committed
```

## Module Contracts

- Every scraper accepts `SearchConfig` and returns normalized `Job` objects.
- The scraper registry isolates failures so one source cannot stop the others.
- CV parsing produces a validated `Profile` that the user can correct.
- Planned matching consumes a confirmed `Profile` and normalized `Job` and produces a
  `MatchResult`.
- Planned customization consumes confirmed CV facts, stored source text, and the jobs
  in one saved stack group.
- The pair `(search_id, stack)` is the Phase 4 to Phase 5 handoff.
- Persistence services handle database operations. The current CSV export runs in Next.js.
- API routes call services; they do not contain extraction, scraping, ranking, or
  customization algorithms.

Shared model or API changes require the contract-change process documented in
[IMPLEMENTATION_ORDER.md](IMPLEMENTATION_ORDER.md).

## Authentication and Data Ownership

Supabase Auth and Postgres are implemented by the Phase 3.5 foundation. The browser sends the
Supabase access token in the `Authorization` header. FastAPI validates the token
and derives the user ID from its subject; request bodies must never choose a user
ID.

The MVP uses one shared hosted Supabase project and database. Email/password
with verified email is the initial sign-in method. Local unit tests use synthetic
JWT keys and CI uses a disposable PostgreSQL service, so neither environment
requires or mutates the shared project.

Each user has one current profile and its extracted CV text. Deleting the
profile removes the text and associated matches. Search runs and jobs remain
separate. The retention target is 90 days. Automatic expiry still needs
verification. The matches table exists and Phase 4 will populate it.

The editor keeps drafts in browser state and returns PDF or DOCX downloads without
retaining generated files.

## Backend API Boundaries

Public endpoints:

```text
GET  /health
GET  /jobs/sources
```

Authenticated endpoints:

```text
POST   /profiles/extract                 save extracted text and initial profile
GET    /profiles/current                 load the confirmed profile
PUT    /profiles/current                 save profile corrections
DELETE /profiles/current                 remove profile and stored CV text
POST   /jobs/search                      return search_id and persist jobs
```

The authenticated `GET /jobs/results` lists recent searches and
`GET /jobs/results/{search_id}` restores one owned run.

The group CV editor uses six authenticated routes. The rank and CSV routes below remain planned.

```text
POST   /jobs/rank                        rank jobs from a user-owned search_id
GET    /jobs/results/{search_id}/csv     export displayed ranked results
GET    /resumes/templates                list Classic and Modern templates
POST   /resumes/customize                create an editable structured draft
POST   /resumes/tailor                   suggest a reviewed statement order
POST   /resumes/rewrite                  check group rewrites and return evidence and skill coverage
POST   /resumes/compare                  compare skill coverage per posting
POST   /resumes/preview                  render a page of the current PDF
POST   /resumes/export                   return PDF or DOCX
```

Long scraping and customization operations can remain synchronous for the MVP.
Background jobs should be introduced only when measured request duration makes
them necessary.

## Planned Ranking

Future profile ranking will consider title, domain, skills,
location, remote preference, and posting date. Repeated keywords have limited
influence. Each retained job includes a 0-100 score, matched skills, missing
skills, component scores, and a short explanation.

Ranking must work without an AI service. Stored results and CSV exports remain
scoped to the authenticated user and preserve the ordering displayed in the UI.

## Group CV Customization

Migration `20261228_0003` adds optional `resume_texts.structured_content`.
It holds ordered sections and link labels, occurrences and destinations. Legacy
uploads use their saved text until the owner uploads the source again. Hidden
destinations require that original file. Stored ranking snapshots retain their
group names. New runs use version 3 and combine up to two disciplines.

Comparison reports keyword coverage and a context estimate per posting.
Each requested skill can earn 60 for a mention plus its strongest bonus
(40 for an action sentence in experience, 30 in projects, 10 in summary).
Missing skills earn zero. No recognized requirements yields null.
Search ranking uses a separate calculation.
ReportLab writes text PDFs and python-docx writes Word documents. Both render
the edited draft and its remaining external links.

Rules mode works without an AI service. It keeps the extracted CV text and
highlights confirmed skills based on their frequency in the selected group.
Count each skill once per posting. Flag missing skills and use only verified CV
facts. Each group gets one editable draft and download. Each job keeps its link.

Rewriting matches the current summary and role-specific bullets to the stored
upload. Only unchanged, unlinked entries are eligible. Generation receives
group priorities. A separate request checks equivalence against the corresponding
source entry for each proposal. Local checks require exact supporting excerpts,
complete phrase coverage, and preserved numbers and recognized skills. Failed
checks leave the affected entries unchanged. The editor displays evidence and
current vs. proposed skill coverage before applying changes. AI checks can
misinterpret meaning, so human review remains necessary. Keys stay server-side.

Classic and Modern DOCX layouts are defined in code. Template rendering is
separate from content selection so templates can be added without modifying the
customization rules.

## Technology Decisions

- Next.js provides the browser interface.
- FastAPI exposes Python business modules without duplicating them in Next.js
  routes.
- Pydantic defines and validates module and API contracts.
- Requests and BeautifulSoup handle standard sources; Playwright is optional.
- PyMuPDF and python-docx read CV files.
- SQLite remains only for legacy compatibility tests.
- Supabase Postgres and Auth are the hosted persistence and identity services.
- SQLAlchemy repositories and Alembic migrations isolate database
  details and keep schema changes reviewable.
- Basic ranking and rules-based customization do not require an LLM.
- Optional AI dependencies remain separate from core requirements.
- pytest verifies backend modules and connected workflows.

LinkedIn remains optional and requires user-provided, approved API access.

## Migration and Change Rules

`backend/UI.py` and `backend/ui/` remain only until the Next.js and FastAPI flow
reaches feature parity. They receive maintenance fixes only; new product features
belong in the API and Next.js feature directories.

The Phase 3.5 foundation must be reviewed and merged before either parallel
phase begins. Any change
to authentication, persistence, shared models, database schema, public API, or
the group handoff must be documented and agreed before implementation.

The shared contracts are now frozen for Phase 3.5: one current `Profile` per
user, normalized `Job` records with stable persisted IDs, validated
`SearchConfig`, and explainable `MatchResult`. Phase 3.5 may extend API response
envelopes with persistence identifiers but must not change the business meaning
of those models.
