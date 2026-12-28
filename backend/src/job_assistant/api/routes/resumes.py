"""Authenticated group CV drafts and Word downloads."""

from typing import Literal
from uuid import UUID

import pymupdf
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from job_assistant.api.auth import AuthenticatedUserDependency
from job_assistant.customizer.group_cv import (
    MAX_BODY_LENGTH, TEMPLATES, CvDraft, TemplateId, build_draft, render_docx, render_pdf, tailor_sections,
)
from job_assistant.config import get_settings
from job_assistant.customizer.rewrite import Review, rewrite
from job_assistant.customizer.tailoring import Suggestion, suggest
from job_assistant.models import Job
from job_assistant.matching.coverage import compare_skills, SkillCoverage
from job_assistant.persistence import PersistenceError

from .jobs import SearchServiceDependency
from .profiles import ProfileServiceDependency

router = APIRouter(prefix="/resumes", tags=["resumes"])


class GroupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search_id: UUID
    stack: str = Field(min_length=1, max_length=100)


class ComparisonRequest(GroupRequest):
    draft: CvDraft


class PreviewRequest(ComparisonRequest):
    template_id: TemplateId


class ExportRequest(PreviewRequest):
    output_format: Literal["docx", "pdf"] = "docx"


class TailoringRequest(ComparisonRequest):
    use_ai: bool = False


class DraftResponse(BaseModel):
    ai_provider: str = "openai"
    ai_available: bool = False
    draft: CvDraft
    missing_skills: list[str]
    source_truncated: bool


def _group_jobs(payload: GroupRequest, user: AuthenticatedUserDependency,
                searches: SearchServiceDependency) -> list[Job]:
    try:
        stored = searches.load_search(user_id=user.user_id, search_id=payload.search_id)
    except PersistenceError as exc:
        raise HTTPException(503, str(exc)) from exc
    jobs = [] if stored is None else [
        item.job for item in stored.jobs
        if stored.ranking.matches[item.job_id].stack == payload.stack
    ]
    if not jobs:
        raise HTTPException(404, "Job group not found")
    return jobs


@router.get("/templates")
def list_templates(user: AuthenticatedUserDependency) -> list[dict[str, str]]:
    return TEMPLATES


@router.post("/customize", response_model=DraftResponse)
def customize(payload: GroupRequest, user: AuthenticatedUserDependency,
              searches: SearchServiceDependency, profiles: ProfileServiceDependency) -> DraftResponse:
    jobs = _group_jobs(payload, user, searches)
    try:
        current = profiles.load_resume_for_customization(user_id=user.user_id)
    except PersistenceError as exc:
        raise HTTPException(503, str(exc)) from exc
    if current is None:
        raise HTTPException(404, "Upload a CV before generating a draft")
    profile, text, content = current
    draft, gaps = build_draft(profile, text, jobs, content)
    return DraftResponse(
        draft=draft, missing_skills=gaps, source_truncated=len(text) > MAX_BODY_LENGTH,
        ai_available=bool(get_settings().provider_key), ai_provider=get_settings().ai_provider,
    )


@router.post("/tailor")
def tailor(
    payload: TailoringRequest, user: AuthenticatedUserDependency,
    searches: SearchServiceDependency,
) -> Suggestion:
    jobs = _group_jobs(payload, user, searches)
    return suggest(payload.draft, jobs, payload.use_ai)


@router.post("/rewrite")
def rewrite_group(
    payload: ComparisonRequest, user: AuthenticatedUserDependency,
    searches: SearchServiceDependency, profiles: ProfileServiceDependency,
) -> Review:
    jobs = _group_jobs(payload, user, searches)
    try:
        current = profiles.load_resume_for_customization(user_id=user.user_id)
    except PersistenceError as exc:
        raise HTTPException(503, str(exc)) from exc
    if current is None:
        raise HTTPException(404, "Upload a CV before rewriting")
    profile, text, content = current
    original, _ = build_draft(profile, text, jobs, content)
    return rewrite(payload.draft, original, jobs, payload.stack, profile.skills, user_id=user.user_id)


@router.post("/compare")
def compare(payload: ComparisonRequest, user: AuthenticatedUserDependency,
            searches: SearchServiceDependency, profiles: ProfileServiceDependency) -> list[SkillCoverage]:
    jobs = _group_jobs(payload, user, searches)
    try:
        current = profiles.load_resume_for_customization(user_id=user.user_id)
    except PersistenceError as exc:
        raise HTTPException(503, str(exc)) from exc
    if current is None:
        raise HTTPException(404, "Upload a CV before comparing drafts")
    profile, original, content = current
    if content:
        original, _ = tailor_sections(content, [])
    edited = "\n".join([payload.draft.skills, payload.draft.body])
    return compare_skills(jobs, original, edited, profile.skills)


@router.post("/preview", response_class=Response)
def preview(
    payload: PreviewRequest,
    user: AuthenticatedUserDependency,
    searches: SearchServiceDependency,
    page: int = 1,
) -> Response:
    """Render only the requested page of the same PDF used for download."""
    _group_jobs(payload, user, searches)
    data = render_pdf(payload.draft, payload.template_id)
    with pymupdf.open(stream=data, filetype="pdf") as document:
        page_number = max(1, min(page, document.page_count))
        image = document[page_number - 1].get_pixmap(dpi=144)
        return Response(
            image.tobytes("png"),
            media_type="image/png",
            headers={
                "Cache-Control": "no-store",
                "X-Page-Count": str(document.page_count),
                "X-Page-Number": str(page_number),
            },
        )


@router.post("/export")
def export(payload: ExportRequest, user: AuthenticatedUserDependency,
           searches: SearchServiceDependency) -> Response:
    _group_jobs(payload, user, searches)
    if payload.output_format == "pdf":
        return Response(
            render_pdf(payload.draft, payload.template_id),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="tailored-cv.pdf"', "Cache-Control": "no-store"},
        )
    return Response(
        render_docx(payload.draft, payload.template_id),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": 'attachment; filename="tailored-cv.docx"', "Cache-Control": "no-store"},
    )
