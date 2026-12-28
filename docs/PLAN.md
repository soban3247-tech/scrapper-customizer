# Development Plan

This plan turns the existing scraper into the Next.js and FastAPI MVP described
in [ARCHITECTURE.md](ARCHITECTURE.md). Check an item when it is implemented and
tested. Review the detailed [implementation order](IMPLEMENTATION_ORDER.md)
before starting Phase 3.5, Phase 4, or Phase 5.

## Phase 0: Project Setup

- [x] Write the project proposal and architecture
- [x] Document setup and run commands
- [x] Create the initial dependency list for `uv`
- [x] Add `.gitignore` for `.venv`, generated CVs, databases, and secrets
- [x] Add `.env.example` for optional API keys
- [x] Create the planned package and test directories
- [x] Move backend code and tests into `backend/`
- [x] Move project documentation into `docs/`
- [x] Create the feature-oriented `frontend/` scaffold
- [x] Add the FastAPI application and health endpoint

**Outcome:** A new developer can install and understand the project.

## Phase 1: Core Models and Scraper Refactor

- [x] Define Pydantic models for `Profile`, `Job`, `SearchConfig`, and `MatchResult`
- [x] Define a shared scraper interface with source-specific settings and runtime selection
- [x] Move each scraper from `UI.py` into its own file
  - [x] Create the Remotive adapter
  - [x] Create the Arbeitnow adapter
  - [x] Create the Remote OK adapter
  - [x] Create the Greenhouse adapter
  - [x] Create the Lever adapter
  - [x] Create the Ashby adapter
  - [x] Create the HiringCafe adapter
  - [x] Route the application through the registry and remove legacy scraper functions
- [x] Add a scraper registry so the UI can enable sources by name
- [x] Keep HiringCafe, Remotive, Arbeitnow, Remote OK, Greenhouse, Lever, and Ashby
- [ ] Keep LinkedIn as an optional adapter for approved user credentials
- [x] Move normalization, date filtering, and deduplication into core services
- [x] Add tests for job normalization, dates, and duplicate removal

**Outcome:** Every source produces the same `Job` model and can be tested alone.

## Phase 2: CV Upload and Profile Extraction

- [x] Read text from PDF CVs with PyMuPDF
- [x] Read text from DOCX CVs with python-docx
- [x] Extract skills, job titles, experience, education, and likely domain
- [x] Start with a local skill dictionary and explainable matching rules
- [x] Show the extracted profile in an editable form
- [x] Validate the corrected profile with Pydantic
- [x] Implement the legacy SQLite profile repository (web storage is in Phase 3.5)
- [x] Add parser and extraction tests using sample CVs

**Outcome:** The user can upload a CV and confirm an accurate profile.

## Phase 3: FastAPI and Next.js Interface

- [x] Create the FastAPI application entry point and health route
- [x] Add the CV profile extraction API route
- [x] Add the job source discovery and search API routes
- [x] Initialize the Next.js application in `frontend/`
- [x] Build the CV upload and editable search profile feature
- [x] Prefill search fields from the extracted profile
- [x] Allow job title, skills, location, date, and page limits to be edited
- [x] Allow sources to be selected independently
- [x] Collect source-specific board names
- [ ] Collect approved API credentials when an approved adapter is enabled
- [x] Show an overall search loading state and source errors after completion
- [ ] Show source-level progress while scrapers run
- [ ] Remove compatibility UI code after the web flow reaches feature parity

**Outcome:** The user can configure and run a multi-source job search.

## Phase 3.5: Authenticated Persistence Foundation

- [x] Add Supabase Auth to Next.js and authenticated FastAPI requests
- [x] Validate Supabase access tokens and scope all stored data to the user
- [x] Add Supabase Postgres with SQLAlchemy and Alembic migrations
- [x] Store the confirmed profile and extracted CV text as user-owned data
- [x] Add authenticated load, update, and delete routes for the current profile
- [x] Add persistence boundaries for search runs, normalized jobs, and matches
- [x] Separate the combined frontend workflow into feature-owned components
- [x] Freeze the shared models and planned Phase 4/5 API contracts
- [x] Add authentication, ownership, persistence, and migration tests

**Outcome:** Both developers can start Phases 4 and 5 from the same secure,
tested contracts and persistence foundation.

Phase 3.5 uses one shared hosted Supabase project and database. The MVP supports
verified email/password sign-in, one current profile per user, extracted CV text
retained with that profile, and saved searches. Raw uploads and generated
documents are not retained. CI uses a disposable PostgreSQL service and must
never connect to the shared Supabase project.

After this phase is merged, Phase 4 and Phase 5 may be developed in parallel as
described in [IMPLEMENTATION_ORDER.md](IMPLEMENTATION_ORDER.md).

## Structured CV extraction

- [x] Parse ordered CV sections and keep original text for older uploads
- [x] Save PDF annotations and DOCX hyperlinks with labels and destinations
- [x] Retain visible web addresses and email links where detectable
- [ ] Extract individual employment records and dates for field-level editing
- [ ] Allow corrections to link labels and destinations during upload review

## Phase 4: Stack Groups and Ranked Results

Follow the [Phase 4 work plan](IMPLEMENTATION_ORDER.md#phase-4-work-plan).

- [x] Combine up to two relevant disciplines per posting, with skill and tag fallbacks
- [x] Compare original and edited CV skill coverage against each group posting
- [ ] Distinguish required and preferred qualifications and evaluate against labeled examples

- [x] Persist each search and return a stable `search_id`
- [ ] Remove jobs with no meaningful title, domain, or skill relationship
- [ ] Calculate a 0-100 score using title, skills, domain, preferences, and recency
- [x] Assign each posting to one stack, including AI + Cloud for mixed roles
- [x] Score the reviewed search title and skills and show evidence and group counts
- [x] Run multiple stack queries from the saved CV and deduplicate results
- [x] Limit the effect of repeated keywords
- [ ] Record matched skills, missing skills, and a short ranking explanation
- [x] Rank jobs within each stack and show the strongest groups first
- [x] Rank on search and reopen results through `GET /jobs/results/{search_id}`
- [x] List and open recent searches in the workspace
- [ ] Display results in a Next.js searchable table with application links
- [x] Save normalized jobs to Supabase Postgres with stable job IDs
- [x] Filter by date, location and remote preference
- [x] Export the grouped list in display order to CSV in the browser
- [x] Save versioned stack, score, and matching evidence with each run
- [ ] Export ranked results with the same filters and order as the table
- [x] Expose the saved group identified by `search_id` and `stack` to the customization feature
- [x] Add ranking tests for strong, weak, and unrelated job descriptions

**Outcome:** Each retained job has a useful score and understandable reason.

## Phase 5: CV Customization

- [x] Review and remove extracted links in the draft
- [x] Prioritize projects where recognizable headings and bullets establish boundaries
- [x] Offer selectable-text sans-serif PDF and editable DOCX with clickable links
- [x] Show a live PDF preview with page count and navigation for longer drafts
- [ ] Evaluate LaTeX templates against the in-process PDF renderer for layout fidelity
- [x] Suggest an order for existing summary sentences and consecutive experience
  bullets within one role. Review before applying, with local ranking or optional AI.
- [ ] Expand verified abbreviations where appropriate
- [x] Show original quotes for proposed claims and compare current vs. proposed
  keyword coverage per job and across the group before approval

- [x] Let the user choose a stack group and one of two templates
- [x] Load the user's group, confirmed profile and CV text. Count common requirements once per posting
- [x] Add `GET /resumes/templates`, `POST /resumes/customize`, and
  `POST /resumes/export` routes
- [x] Highlight confirmed skills by frequency across group postings and retain the source CV text
- [x] Allow optional LLM rewriting when a server-side API key is configured
- [x] Validate LLM output against the source CV and reject unsupported claims
- [x] Flag known skills mentioned by a majority of postings and missing from the confirmed profile
- [x] Add an editable Next.js preview before export
- [x] Render a Classic DOCX template with python-docx
- [x] Render a Modern DOCX template
- [x] Download one DOCX per group and keep Apply links on individual postings
- [x] Test group ownership, skill selection and both templates with edited content

**Outcome:** The user can review and export one reusable CV for each selected stack.

## Phase 6: Integration and MVP Release

- [ ] Verify or implement automatic cleanup for the 90-day search history policy
- [ ] Connect the full upload-to-export workflow
- [ ] Preserve progress while the user moves between screens
- [ ] Add clear empty, loading, success, and failure states
- [ ] Keep secrets out of logs, CSV files, and version control
- [ ] Run unit tests and one complete workflow with sample data
- [ ] Test setup on a clean Windows environment using the README
- [ ] Update documentation to match the final commands and screens
- [ ] Tag the first working release as `v0.1.0`

**Outcome:** A new user can complete the full workflow without editing code.

## After the MVP

- [ ] Add optional LangGraph orchestration for AI-assisted steps
- [ ] Support additional LLM providers and local models
- [ ] Add semantic ranking with embeddings
- [ ] Add more job sources and CV templates
- [ ] Track applications and their status
- [ ] Add background job processing if scraping duration requires it

## MVP Rules

- Scraping and basic ranking must work without an AI API.
- Rules-based CV customization must work without an AI API.
- One failed scraper must not stop other sources.
- Generated CVs must never invent experience, education, or skills.
- Shared models are the contract between modules.
- Each phase requires focused tests before the next integration step.
- Both developers must review a phase and record contract changes before coding.
