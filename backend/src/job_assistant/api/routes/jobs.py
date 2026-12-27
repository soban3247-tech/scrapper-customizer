"""Source discovery and normalized multi-source job search routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool

from job_assistant.api.auth import AuthenticatedUserDependency
from job_assistant.db import DatabaseNotConfigured, get_session_factory
from job_assistant.matching.stacks import stack_queries
from job_assistant.models import Job, SearchConfig
from job_assistant.persistence import PersistenceError, SearchPersistenceService, StoredSearch
from job_assistant.persistence.services import SavedSearch
from job_assistant.scrapers import (
    ScraperDescriptor,
    ScraperIssue,
    ScraperRegistry,
    collect_jobs,
    create_default_registry,
    deduplicate_jobs,
    filter_jobs_by_date,
    filter_jobs_by_preferences,
)

from ..schemas import JobSearchResponse, StoredJobResponse
from .profiles import get_profile_persistence_service

router = APIRouter(prefix="/jobs", tags=["jobs"])


def get_scraper_registry() -> ScraperRegistry:
    return create_default_registry()


RegistryDependency = Annotated[ScraperRegistry, Depends(get_scraper_registry)]


def get_search_persistence_service() -> SearchPersistenceService:
    try:
        return SearchPersistenceService(get_session_factory())
    except DatabaseNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Search persistence is not configured",
        ) from exc


SearchServiceDependency = Annotated[
    SearchPersistenceService,
    Depends(get_search_persistence_service),
]


@router.get("/sources", response_model=list[ScraperDescriptor])
def list_sources(registry: RegistryDependency) -> list[ScraperDescriptor]:
    return registry.descriptors()


@router.get("/results", response_model=list[SavedSearch])
def list_saved_searches(
    user: AuthenticatedUserDependency,
    persistence: SearchServiceDependency,
) -> list[SavedSearch]:
    try:
        return persistence.list_searches(user_id=user.user_id)
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/results/{search_id}", response_model=JobSearchResponse)
def load_saved_search(
    search_id: UUID,
    user: AuthenticatedUserDependency,
    persistence: SearchServiceDependency,
) -> JobSearchResponse:
    try:
        stored = persistence.load_search(user_id=user.user_id, search_id=search_id)
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if stored is None:
        raise HTTPException(status_code=404, detail="Search not found")
    return _ranked_response(stored)


def _collect_queries(
    registry: ScraperRegistry, config: SearchConfig, queries: list[str],
) -> tuple[list[Job], list[ScraperIssue]]:
    jobs, issues = [], []
    for query in queries:
        found, notices = collect_jobs(registry, config.model_copy(update={"query": query}))
        jobs.extend(found)
        issues.extend(notices)
    unique_issues = {
        (issue.source_id, issue.code, issue.message, issue.fatal, issue.retryable): issue
        for issue in issues
    }
    return deduplicate_jobs(jobs), list(unique_issues.values())


@router.post("/search", response_model=JobSearchResponse)
async def search_jobs(
    config: SearchConfig,
    registry: RegistryDependency,
    user: AuthenticatedUserDependency,
    persistence: SearchServiceDependency,
) -> JobSearchResponse:
    queries = [config.query]
    if config.auto_stacks:
        try:
            profiles = get_profile_persistence_service()
            current = await run_in_threadpool(profiles.load_current, user_id=user.user_id)
        except PersistenceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if current:
            queries = stack_queries(config.query, current.profile)
    jobs, issues = await run_in_threadpool(_collect_queries, registry, config, queries)
    missing_date_count = 0
    if config.posted_after is not None:
        jobs, missing_date_count = filter_jobs_by_date(jobs, config.posted_after)
    jobs = filter_jobs_by_preferences(
        jobs,
        location=config.location,
        remote_only=config.remote_only,
    )
    try:
        stored = await run_in_threadpool(
            persistence.save_search,
            user_id=user.user_id,
            config=config,
            jobs=jobs,
            issues=issues,
            queries=queries,
            missing_date_count=missing_date_count,
        )
    except PersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return _ranked_response(stored)


def _ranked_response(stored: StoredSearch) -> JobSearchResponse:
    ranking = stored.ranking
    ranked = [
        StoredJobResponse(
            job_id=item.job_id,
            match=ranking.matches[item.job_id],
            **item.job.model_dump(),
        )
        for item in stored.jobs
    ]
    ranked.sort(key=StoredJobResponse.rank_key)
    groups: dict[str, list[StoredJobResponse]] = {}
    for job in ranked:
        groups.setdefault(job.match.stack, []).append(job)
    return JobSearchResponse(
        search_id=stored.search_id,
        jobs=[job for group in groups.values() for job in group],
        queries=ranking.queries,
        issues=list(stored.issues),
        missing_date_count=ranking.missing_date_count,
    )
