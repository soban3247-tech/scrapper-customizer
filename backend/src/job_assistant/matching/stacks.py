"""Group postings by stack and rank them against the reviewed search."""

import re

from pydantic import BaseModel, Field

from job_assistant.models import Job, SearchConfig
from job_assistant.resume.taxonomy import SKILL_ALIASES


class SearchMatch(BaseModel):
    stack: str
    score: int = Field(ge=0, le=100)
    matched_skills: list[str]
    title_match: int = Field(ge=0, le=100)


def _terms(*aliases: str) -> re.Pattern[str]:
    options = "|".join(re.escape(alias) for alias in aliases)
    return re.compile(rf"(?<!\w)(?:{options})(?!\w)", re.IGNORECASE)


FULL_STACK = _terms("full stack", "full-stack", "fullstack")
STACKS = {
    "AI": _terms("AI", "ML", "machine learning", "machine-learning", "artificial intelligence",
                 "deep learning", "NLP", "LLM", "LLMs", "GenAI", "PyTorch", "TensorFlow",
                 "MLOps", "computer vision", "scikit-learn"),
    "Cloud": _terms("cloud", "AWS", "Amazon Web Services", "Azure", "GCP", "DevOps",
                    "Kubernetes", "K8s", "Terraform", "site reliability", "SRE"),
    "Data": _terms("data engineer", "data engineering", "data scientist", "data science",
                   "data analyst", "analytics", "ETL", "Spark", "Power BI"),
    "Backend": _terms("backend", "back-end", "back end", "FastAPI", "Django", "Spring Boot"),
    "Frontend": _terms("frontend", "front-end", "front end", "React", "React.js", "Angular", "Vue.js"),
    "Security": _terms("cybersecurity", "cyber security", "security engineer", "AppSec"),
    "QA": _terms("QA", "quality assurance", "test automation", "SDET"),
}


def _stack(title: str, text: str) -> str:
    hits = [name for name, pattern in STACKS.items() if pattern.search(text)]
    if "AI" in hits and "Cloud" in hits:
        return "AI + Cloud"
    if FULL_STACK.search(title):
        return "Full Stack"
    for name in hits:
        if STACKS[name].search(title):
            return name
    return hits[0] if hits else "Other"


def _words(text: str) -> set[str]:
    return set(re.findall(r"[\w+#]+", text.casefold()))


SKILL_NAMES = {
    alias.casefold(): canonical
    for canonical, aliases in SKILL_ALIASES.items()
    for alias in (canonical, *aliases)
}


class SearchMatcher:
    def __init__(self, config: SearchConfig):
        self.query = _words(config.query)
        skills = [SKILL_NAMES.get(skill.casefold(), skill) for skill in config.skills]
        self.skills = {
            skill: _terms(skill, *SKILL_ALIASES.get(skill, ()))
            for skill in dict.fromkeys(skills)
        }

    def match(self, job: Job) -> SearchMatch:
        text = "\n".join([job.title, *job.tags, job.description])
        overlap = self.query & _words(job.title)
        title_match = round(100 * len(overlap) / max(1, len(self.query)))
        matched = [skill for skill, pattern in self.skills.items() if pattern.search(text)]
        score = title_match
        if self.skills:
            score = round(0.4 * title_match + 60 * len(matched) / len(self.skills))
        return SearchMatch(
            stack=_stack(job.title, text),
            score=score,
            matched_skills=matched,
            title_match=title_match,
        )
