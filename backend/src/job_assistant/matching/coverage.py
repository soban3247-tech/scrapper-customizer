"""Explainable job fit estimate. Distinct skills count once per posting."""

import re
from collections import defaultdict

from pydantic import BaseModel

from job_assistant.models import Job
from job_assistant.matching.stacks import SKILL_NAMES, _terms
from job_assistant.resume.structure import SECTION_NAMES, VISIBLE_LINK
from job_assistant.resume.taxonomy import SKILL_ALIASES


class Evidence(BaseModel):
    keywords: int
    work: list[str]
    projects: list[str]
    summary: list[str]


class SkillCoverage(BaseModel):
    title: str
    company: str
    apply_url: str
    original: int | None
    edited: int | None
    before: Evidence | None
    after: Evidence | None
    matched: list[str]
    missing: list[str]


ACTION = re.compile(
    r"\b(?:built|developed|implemented|deployed|created|wrote|led|ran|drove|used|managed|maintained|delivered|worked|"
    r"(?:build|develop|deploy|implement|design|integrat|automat|support|improv|test|"
    r"engineer|train|optimis|optimiz|reduc|migrat|maintain|evaluat|collaborat|utiliz|"
    r"configur|us|leverag|ship|launch|scal|analyz|produc|operat)(?:ed|d|ing|ped|ping))\b", re.I
)
NEGATED = re.compile(r"\b(?:never|not|without|no|lack|(?<!machine )(?<!deep )learning|planning to|hoping to)\b", re.I)


def _context(text, mentions):
    sections = defaultdict(set)
    section = ""
    for line in text.splitlines():
        heading = SECTION_NAMES.get(line.strip().rstrip(":").casefold())
        if heading:
            section = heading
            continue
        for sentence in re.split(r"(?<=[.!?;])\s+", line):
            if NEGATED.search(sentence):
                continue
            if section == "summary" or (
                section in {"projects", "experience"} and ACTION.search(sentence)
                and not re.match(r"^[\s*\u2022-]*(?:tools used|skills|tech stack)\s*:", sentence, re.I)
            ):
                sections[section].update(mentions(sentence))
    return sections


def _score(requested, found, context):
    if not requested:
        return None, None
    matched = requested & found
    work = matched & context["experience"]
    projects = (matched & context["projects"]) - work
    summary = (matched & context["summary"]) - work - projects
    # Only the strongest evidence for each skill earns contextual credit.
    points = 60 * len(matched) + 40 * len(work) + 30 * len(projects) + 10 * len(summary)
    return round(points / len(requested)), Evidence(
        keywords=round(100 * len(matched) / len(requested)),
        work=sorted(work), projects=sorted(projects), summary=sorted(summary),
    )


def compare_skills(jobs: list[Job], original: str, edited: str, skills: list[str]) -> list[SkillCoverage]:
    terms = dict(SKILL_ALIASES)
    for skill in skills:
        if skill.casefold() not in SKILL_NAMES:
            terms[skill] = (skill,)
    patterns = {skill: _terms(*aliases) for skill, aliases in terms.items()}

    def mentions(text: str) -> set[str]:
        return {skill for skill, pattern in patterns.items() if pattern.search(text)}

    # Exclude links, addresses and explicitly negated or aspirational skills.
    def positive(text):
        return "\n".join(segment for segment in re.split(r"(?<=[.!?;])\s+|\n", VISIBLE_LINK.sub("", text))
                         if not NEGATED.search(segment))

    original, edited = positive(original), positive(edited)
    before, after = mentions(original), mentions(edited)
    old_context, new_context = _context(original, mentions), _context(edited, mentions)
    results = []
    for job in jobs:
        requested = mentions("\n".join([job.title, *job.tags, job.description]))
        old, prior = _score(requested, before, old_context)
        new, current = _score(requested, after, new_context)
        results.append(SkillCoverage(
            title=job.title, company=job.company, apply_url=str(job.apply_url),
            original=old, edited=new, before=prior, after=current,
            matched=sorted(requested & after), missing=sorted(requested - after),
        ))
    return results
