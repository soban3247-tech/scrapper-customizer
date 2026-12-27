"""API schemas for persisted normalized multi-source job searches."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from job_assistant.matching.stacks import SearchMatch
from job_assistant.models import Job
from job_assistant.scrapers import ScraperIssue


class StoredJobResponse(Job):
    job_id: UUID
    match: SearchMatch

    def rank_key(self) -> tuple[int, int, str, str]:
        return (
            -self.match.score,
            -(self.posted_date or date.min).toordinal(),
            self.title,
            str(self.apply_url),
        )


class JobSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search_id: UUID
    queries: list[str] = Field(default_factory=list)
    jobs: list[StoredJobResponse] = Field(default_factory=list)
    issues: list[ScraperIssue] = Field(default_factory=list)
    missing_date_count: int = Field(default=0, ge=0)
