"""Authenticated CV upload and current-profile routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from job_assistant.api.auth import AuthenticatedUserDependency
from job_assistant.db import DatabaseNotConfigured, get_session_factory
from job_assistant.models import Profile
from job_assistant.models.search import DEFAULT_SOURCES
from job_assistant.persistence import PersistenceError, ProfilePersistenceService, StoredProfile
from job_assistant.resume import (
    DEFAULT_MAX_FILE_SIZE,
    ProfileExtraction,
    ResumeDocument,
    ResumeFileTooLargeError,
    ResumeReadError,
    extract_profile_with_evidence,
    read_resume_bytes,
)

from ..schemas import (
    CurrentProfileResponse,
    ExtractionEvidenceResponse,
    ProfileExtractionResponse,
    ResumeMetadata,
    SuggestedSearch,
)

router = APIRouter(prefix="/profiles", tags=["profiles"])


def get_profile_persistence_service() -> ProfilePersistenceService:
    try:
        return ProfilePersistenceService(get_session_factory())
    except DatabaseNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Profile persistence is not configured",
        ) from exc


ProfileServiceDependency = Annotated[
    ProfilePersistenceService,
    Depends(get_profile_persistence_service),
]


def _upload_too_large() -> ResumeFileTooLargeError:
    limit_mb = DEFAULT_MAX_FILE_SIZE // (1024 * 1024)
    return ResumeFileTooLargeError(
        f"The uploaded CV exceeds the {limit_mb} MB size limit"
    )


async def _read_bounded_upload(file: UploadFile) -> bytes:
    """Read no more than the configured limit plus one sentinel byte."""
    if file.size is not None and file.size > DEFAULT_MAX_FILE_SIZE:
        raise _upload_too_large()

    data = await file.read(DEFAULT_MAX_FILE_SIZE + 1)
    if len(data) > DEFAULT_MAX_FILE_SIZE:
        raise _upload_too_large()
    return data


def _parse_and_extract(
    data: bytes, filename: str
) -> tuple[ResumeDocument, ProfileExtraction]:
    document = read_resume_bytes(data, filename)
    extraction = extract_profile_with_evidence(document.text)
    return document, extraction


@router.post("/extract", response_model=ProfileExtractionResponse)
async def extract_cv_profile(
    user: AuthenticatedUserDependency,
    persistence: ProfileServiceDependency,
    file: UploadFile = File(..., description="A PDF or DOCX CV, up to 10 MB"),
) -> ProfileExtractionResponse:
    filename = file.filename or "resume"
    try:
        data = await _read_bounded_upload(file)
        document, extraction = await run_in_threadpool(
            _parse_and_extract, data, filename
        )
    except ResumeFileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except (ResumeReadError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    finally:
        await file.close()

    try:
        stored = await run_in_threadpool(
            persistence.save_extraction,
            user_id=user.user_id,
            profile=extraction.profile,
            extracted_text=document.text,
            content=document.content,
            source_filename=document.filename,
            source_format=document.format.value,
        )
    except PersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return ProfileExtractionResponse(
        document=ResumeMetadata(
            filename=document.filename,
            format=document.format.value,
            page_count=document.page_count,
        ),
        profile_id=stored.profile_id,
        created_at=stored.created_at,
        updated_at=stored.updated_at,
        profile=extraction.profile,
        evidence=ExtractionEvidenceResponse(
            skill_matches={
                skill: list(matches)
                for skill, matches in extraction.evidence.skill_matches.items()
            },
            title_matches={
                title: list(matches)
                for title, matches in extraction.evidence.title_matches.items()
            },
            experience_phrases=list(extraction.evidence.experience_phrases),
            education_lines=list(extraction.evidence.education_lines),
            domain_scores=dict(extraction.evidence.domain_scores),
        ),
        suggested_search=_suggest_search(extraction.profile),
    )


@router.get("/current", response_model=CurrentProfileResponse)
def get_current_profile(
    user: AuthenticatedUserDependency,
    persistence: ProfileServiceDependency,
) -> CurrentProfileResponse:
    try:
        stored = persistence.load_current(user_id=user.user_id)
    except PersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No current profile exists for this user",
        )
    return _current_profile_response(stored)


@router.put("/current", response_model=CurrentProfileResponse)
def update_current_profile(
    profile: Profile,
    user: AuthenticatedUserDependency,
    persistence: ProfileServiceDependency,
) -> CurrentProfileResponse:
    try:
        stored = persistence.update_current(user_id=user.user_id, profile=profile)
    except PersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No current profile exists for this user",
        )
    return _current_profile_response(stored)


@router.delete("/current", status_code=status.HTTP_204_NO_CONTENT)
def delete_current_profile(
    user: AuthenticatedUserDependency,
    persistence: ProfileServiceDependency,
) -> Response:
    try:
        deleted = persistence.delete_current(user_id=user.user_id)
    except PersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No current profile exists for this user",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _current_profile_response(stored: StoredProfile) -> CurrentProfileResponse:
    return CurrentProfileResponse(
        profile_id=stored.profile_id,
        profile=stored.profile,
        source_filename=stored.source_filename,
        source_format=stored.source_format,
        created_at=stored.created_at,
        updated_at=stored.updated_at,
    )


def _suggest_search(profile: Profile) -> SuggestedSearch:
    query = next(
        (
            value
            for value in (
                profile.job_titles[0] if profile.job_titles else None,
                profile.domain,
                profile.skills[0] if profile.skills else None,
            )
            if value
        ),
        "",
    )
    return SuggestedSearch(
        query=query,
        skills=profile.skills,
        location=(
            profile.preferred_locations[0] if profile.preferred_locations else None
        ),
        remote_only=profile.remote_preference is True,
        sources=list(DEFAULT_SOURCES),
    )
