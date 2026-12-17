"""API schemas for persisted normalized multi-source job searches."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from job_assistant.models import Job
from job_assistant.scrapers import ScraperIssue


class StoredJobResponse(Job):
    job_id: UUID


class JobSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search_id: UUID
    jobs: list[StoredJobResponse] = Field(default_factory=list)
    issues: list[ScraperIssue] = Field(default_factory=list)
    missing_date_count: int = Field(default=0, ge=0)
