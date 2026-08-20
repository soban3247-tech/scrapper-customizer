"""Transactional, ownership-scoped profile and search persistence."""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Iterable
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from job_assistant.db import (
    JobRecord,
    MatchRecord,
    ProfileRecord,
    ResumeTextRecord,
    SearchRunRecord,
    apply_authenticated_context,
)
from job_assistant.models import Job, Profile, SearchConfig
from job_assistant.scrapers import ScraperIssue


class PersistenceError(RuntimeError):
    """Hide database details behind a safe application-level error."""


@dataclass(frozen=True, slots=True)
class StoredProfile:
    profile_id: UUID
    profile: Profile
    source_filename: str
    source_format: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class StoredJob:
    job_id: UUID
    job: Job


@dataclass(frozen=True, slots=True)
class StoredSearch:
    search_id: UUID
    jobs: list[StoredJob]


class ProfilePersistenceService:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    def save_extraction(
        self,
        *,
        user_id: UUID,
        profile: Profile,
        extracted_text: str,
        source_filename: str,
        source_format: str,
    ) -> StoredProfile:
        try:
            with self.session_factory() as session, session.begin():
                apply_authenticated_context(session, user_id)
                record = session.scalar(
                    select(ProfileRecord).where(ProfileRecord.user_id == user_id)
                )
                if record is None:
                    record = ProfileRecord(user_id=user_id)
                    session.add(record)
                _apply_profile(record, profile)
                session.flush()

                resume = session.scalar(
                    select(ResumeTextRecord).where(
                        ResumeTextRecord.user_id == user_id
                    )
                )
                if resume is None:
                    resume = ResumeTextRecord(
                        profile_id=record.id,
                        user_id=user_id,
                        extracted_text=extracted_text,
                        source_filename=source_filename,
                        source_format=source_format,
                        content_hash=_content_hash(extracted_text),
                    )
                    session.add(resume)
                else:
                    resume.profile_id = record.id
                    resume.extracted_text = extracted_text
                    resume.source_filename = source_filename
                    resume.source_format = source_format
                    resume.content_hash = _content_hash(extracted_text)
                session.flush()
                stored = _stored_profile(record, resume)
            return stored
        except SQLAlchemyError as exc:
            raise PersistenceError("The extracted profile could not be saved") from exc

    def load_current(self, *, user_id: UUID) -> StoredProfile | None:
        try:
            with self.session_factory() as session, session.begin():
                apply_authenticated_context(session, user_id)
                row = session.execute(
                    select(ProfileRecord, ResumeTextRecord)
                    .join(
                        ResumeTextRecord,
                        ResumeTextRecord.profile_id == ProfileRecord.id,
                    )
                    .where(ProfileRecord.user_id == user_id)
                ).one_or_none()
                if row is None:
                    return None
                return _stored_profile(row[0], row[1])
        except SQLAlchemyError as exc:
            raise PersistenceError("The current profile could not be loaded") from exc

    def update_current(self, *, user_id: UUID, profile: Profile) -> StoredProfile | None:
        try:
            with self.session_factory() as session, session.begin():
                apply_authenticated_context(session, user_id)
                row = session.execute(
                    select(ProfileRecord, ResumeTextRecord)
                    .join(
                        ResumeTextRecord,
                        ResumeTextRecord.profile_id == ProfileRecord.id,
                    )
                    .where(ProfileRecord.user_id == user_id)
                ).one_or_none()
                if row is None:
                    return None
                record, resume = row
                _apply_profile(record, profile)
                record.updated_at = datetime.now(UTC)
                session.flush()
                return _stored_profile(record, resume)
        except SQLAlchemyError as exc:
            raise PersistenceError("The current profile could not be updated") from exc

    def delete_current(self, *, user_id: UUID) -> bool:
        try:
            with self.session_factory() as session, session.begin():
                apply_authenticated_context(session, user_id)
                profile = session.scalar(
                    select(ProfileRecord).where(ProfileRecord.user_id == user_id)
                )
                if profile is None:
                    return False
                session.execute(
                    delete(MatchRecord).where(MatchRecord.profile_id == profile.id)
                )
                session.delete(profile)
                return True
        except SQLAlchemyError as exc:
            raise PersistenceError("The current profile could not be deleted") from exc


class SearchPersistenceService:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    def save_search(
        self,
        *,
        user_id: UUID,
        config: SearchConfig,
        jobs: Iterable[Job],
        issues: Iterable[ScraperIssue],
    ) -> StoredSearch:
        jobs = list(jobs)
        issues = list(issues)
        try:
            with self.session_factory() as session, session.begin():
                apply_authenticated_context(session, user_id)
                run = SearchRunRecord(
                    user_id=user_id,
                    config=_safe_search_config(config),
                    status="partial" if issues else "completed",
                    source_errors=[
                        {
                            "source_id": issue.source_id,
                            "code": issue.code,
                            "fatal": issue.fatal,
                            "retryable": issue.retryable,
                        }
                        for issue in issues
                    ],
                    completed_at=datetime.now(UTC),
                )
                session.add(run)
                session.flush()

                stored_jobs: list[StoredJob] = []
                for job in jobs:
                    record = JobRecord(
                        user_id=user_id,
                        search_run_id=run.id,
                        source=job.source,
                        source_job_id=job.source_job_id,
                        title=job.title,
                        company=job.company,
                        description=job.description,
                        location=job.location,
                        workplace_type=job.workplace_type,
                        commitment=job.commitment,
                        posted_date=job.posted_date,
                        apply_url=str(job.apply_url),
                        salary_min=job.salary_min,
                        salary_max=job.salary_max,
                        salary_currency=job.salary_currency,
                        tags=job.tags,
                        content_fingerprint=_job_fingerprint(job),
                    )
                    session.add(record)
                    session.flush()
                    stored_jobs.append(StoredJob(job_id=record.id, job=job))
                search_id = run.id
            return StoredSearch(search_id=search_id, jobs=stored_jobs)
        except SQLAlchemyError as exc:
            raise PersistenceError("The job search could not be saved") from exc


def _apply_profile(record: ProfileRecord, profile: Profile) -> None:
    record.full_name = profile.full_name
    record.skills = list(profile.skills)
    record.job_titles = list(profile.job_titles)
    record.years_experience = profile.years_experience
    record.education = list(profile.education)
    record.domain = profile.domain
    record.preferred_locations = list(profile.preferred_locations)
    record.remote_preference = profile.remote_preference


def _stored_profile(record: ProfileRecord, resume: ResumeTextRecord) -> StoredProfile:
    return StoredProfile(
        profile_id=record.id,
        profile=Profile(
            full_name=record.full_name,
            skills=list(record.skills),
            job_titles=list(record.job_titles),
            years_experience=record.years_experience,
            education=list(record.education),
            domain=record.domain,
            preferred_locations=list(record.preferred_locations),
            remote_preference=record.remote_preference,
        ),
        source_filename=resume.source_filename,
        source_format=resume.source_format,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _job_fingerprint(job: Job) -> str:
    identity = "|".join(
        (
            job.source.casefold(),
            (job.source_job_id or "").casefold(),
            str(job.apply_url).casefold(),
            job.title.casefold(),
            job.company.casefold(),
        )
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def _safe_search_config(config: SearchConfig) -> dict[str, object]:
    """Exclude the generic options bag because it may contain source secrets."""

    return config.model_dump(mode="json", exclude={"source_options"})
