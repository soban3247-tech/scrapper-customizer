"""Estimate job skill coverage using distinct terms in the original and edited CV."""

from pydantic import BaseModel

from job_assistant.models import Job
from job_assistant.matching.stacks import SKILL_NAMES, _terms
from job_assistant.resume.taxonomy import SKILL_ALIASES


class SkillCoverage(BaseModel):
    title: str
    company: str
    apply_url: str
    original: int | None
    edited: int | None
    matched: list[str]
    missing: list[str]


def compare_skills(jobs: list[Job], original: str, edited: str, skills: list[str]) -> list[SkillCoverage]:
    terms = dict(SKILL_ALIASES)
    for skill in skills:
        if skill.casefold() not in SKILL_NAMES:
            terms[skill] = (skill,)
    patterns = {skill: _terms(*aliases) for skill, aliases in terms.items()}

    def mentions(text: str) -> set[str]:
        return {skill for skill, pattern in patterns.items() if pattern.search(text)}

    before, after = mentions(original), mentions(edited)
    results = []
    for job in jobs:
        requested = mentions("\n".join([job.title, *job.tags, job.description]))
        results.append(SkillCoverage(
            title=job.title, company=job.company, apply_url=str(job.apply_url),
            original=round(100 * len(requested & before) / len(requested)) if requested else None,
            edited=round(100 * len(requested & after) / len(requested)) if requested else None,
            matched=sorted(requested & after),
            missing=sorted(requested - after),
        ))
    return results
