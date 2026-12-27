"""Source discovery and normalized multi-source job search routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool

from job_assistant.api.auth import AuthenticatedUserDependency
from job_assistant.db import DatabaseNotConfigured, get_session_factory
from job_assistant.matching.stacks import SearchMatcher
from job_assistant.models import SearchConfig
from job_assistant.persistence import PersistenceError, SearchPersistenceService
from job_assistant.scrapers import (
    ScraperDescriptor,
    ScraperRegistry,
    collect_jobs,
    create_default_registry,
    filter_jobs_by_date,
    filter_jobs_by_preferences,
)

from ..schemas import JobSearchResponse, StoredJobResponse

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


@router.post("/search", response_model=JobSearchResponse)
async def search_jobs(
    config: SearchConfig,
    registry: RegistryDependency,
    user: AuthenticatedUserDependency,
    persistence: SearchServiceDependency,
) -> JobSearchResponse:
    jobs, issues = await run_in_threadpool(collect_jobs, registry, config)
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
        )
    except PersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    matcher = SearchMatcher(config)
    ranked = [
        StoredJobResponse(
            job_id=item.job_id,
            match=matcher.match(item.job),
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
        issues=issues,
        missing_date_count=missing_date_count,
    )
