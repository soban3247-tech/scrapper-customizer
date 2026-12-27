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
        cv-customizer/             CV preview and export UI (planned Phase 5)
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
        customizer/                CV tailoring (planned Phase 5)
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
- The pair `(search_id, stack)` is the planned Phase 4 to Phase 5 handoff.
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

Phase 5 will keep drafts in browser state and return DOCX downloads without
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

Planned Phase 4 and 5 endpoints:

```text
POST   /jobs/rank                        rank jobs from a user-owned search_id
GET    /jobs/results/{search_id}/csv     export displayed ranked results
GET    /resumes/templates                list templates and LLM availability
POST   /resumes/customize                create an editable structured draft
POST   /resumes/export                   validate and return a DOCX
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

## Planned Customization

Rules mode is the default and must work without an AI service. It selects and
reorders existing CV content based on common requirements in the selected group.
Count each skill once per posting. Flag missing skills and use only verified CV
facts. Each group gets one editable draft and download. Each job keeps its link.

An optional LLM mode may reword existing content when a server-side API key is
configured. LLM output is untrusted and must be checked against source facts,
must not introduce unsupported skills or numerical claims, and must be shown in
an editable preview before export. API keys never enter browser state or logs.

Two version-controlled DOCX templates are planned. Template rendering is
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
