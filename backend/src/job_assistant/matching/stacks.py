"""Group postings by stack and rank them against the reviewed search."""

import re

from pydantic import BaseModel, Field

from job_assistant.models import Job, Profile, SearchConfig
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
                 "LangGraph", "LangChain", "MLOps", "computer vision", "scikit-learn"),
    "Cloud": _terms("cloud", "AWS", "Amazon Web Services", "Azure", "GCP", "DevOps",
                    "Kubernetes", "K8s", "Terraform", "site reliability", "SRE"),
    "Data": _terms("data engineer", "data engineering", "data scientist", "data science",
                   "data analyst", "analytics", "ETL", "Spark", "Power BI"),
    "Backend": _terms("backend", "back-end", "back end", "FastAPI", "Django", "Spring Boot"),
    "Frontend": _terms("frontend", "front-end", "front end", "React", "React.js", "Angular", "Vue.js", "Next.js"),
    "Mobile": _terms("mobile developer", "mobile engineer", "iOS", "Android", "Flutter", "React Native"),
    "Automation": _terms("n8n", "workflow automation", "AI automation", "Zapier"),
    "Design": _terms("UX", "UI designer", "product designer", "Figma"),
    "Security": _terms("cybersecurity", "cyber security", "security engineer", "AppSec"),
    "QA": _terms("QA", "quality assurance", "test automation", "SDET"),
}


def _stack(title: str, text: str, matched: list[str] | None = None) -> str:
    """Choose up to two disciplines, ordered consistently across similar jobs."""
    scores = {}
    for name, pattern in STACKS.items():
        evidence = {term.casefold() for term in pattern.findall(text)}
        if evidence:
            in_profile = any(pattern.search(skill) for skill in matched or [])
            scores[name] = 5 * bool(pattern.search(title)) + 2 * in_profile + min(3, len(evidence))
    if FULL_STACK.search(title):
        scores.pop("Backend", None)
        scores.pop("Frontend", None)
        scores["Full Stack"] = 6
    if "Mobile" in scores and "react native" in text.casefold() and "frontend" not in title.casefold():
        scores.pop("Frontend", None)
    if scores:
        strongest = sorted(scores, key=scores.get, reverse=True)[:2]
        return " + ".join(name for name in scores if name in strongest)
    if matched:
        return " + ".join(sorted(set(matched), key=str.casefold)[:2])[:100]
    return "Other"


def _words(text: str) -> set[str]:
    return set(re.findall(r"[\w+#]+", text.casefold()))


SKILL_NAMES = {
    alias.casefold(): canonical
    for canonical, aliases in SKILL_ALIASES.items()
    for alias in (canonical, *aliases)
}


STACK_QUERIES = {
    "AI": "Machine Learning Engineer",
    "Cloud": "Cloud Engineer",
    "AI + Cloud": "MLOps Engineer",
    "Data": "Data Engineer",
    "Backend": "Backend Engineer",
    "Frontend": "Frontend Engineer",
    "Full Stack": "Full Stack Engineer",
    "Security": "Security Engineer",
    "QA": "QA Engineer",
    "Mobile": "Mobile Developer",
    "Automation": "Automation Engineer",
    "Design": "Product Designer",
}


def stack_queries(query: str, profile: Profile) -> list[str]:
    """Keep the reviewed title and add up to four CV-based queries."""
    evidence = [*profile.job_titles, *profile.skills]
    categories = {part for item in evidence for part in _stack(item, item).split(" + ")}
    if {"AI", "Cloud"} <= categories:
        categories.add("AI + Cloud")
    specific = [
        title for title in profile.job_titles if _stack(title, title) != "Other"
    ]
    suggested = [STACK_QUERIES[key] for key in STACK_QUERIES if key in categories]
    queries = {query.casefold(): query}
    for title in [*suggested, *specific]:
        queries.setdefault(title.casefold(), title)
    return list(queries.values())[:5]


class SearchMatcher:
    def __init__(self, config: SearchConfig, queries: list[str] | None = None):
        self.queries = [_words(query) for query in (queries or [config.query])]
        skills = [SKILL_NAMES.get(skill.casefold(), skill) for skill in config.skills]
        self.skills = {
            skill: _terms(skill, *SKILL_ALIASES.get(skill, ()))
            for skill in dict.fromkeys(skills)
        }

    def match(self, job: Job) -> SearchMatch:
        text = "\n".join([job.title, *job.tags, job.description])
        title_words = _words(job.title)
        title_match = round(max(
            100 * len(query & title_words) / max(1, len(query))
            for query in self.queries
        ))
        matched = [skill for skill, pattern in self.skills.items() if pattern.search(text)]
        score = title_match
        if self.skills:
            score = round(0.4 * title_match + 60 * len(matched) / len(self.skills))
        stack = _stack(job.title, text, matched)
        if stack == "Other":
            tags = sorted({tag.strip().casefold() for tag in job.tags if tag.strip()})
            stack = " + ".join(tag.title() for tag in tags[:2])[:100] or "Other"
        return SearchMatch(
            stack=stack,
            score=score,
            matched_skills=matched,
            title_match=title_match,
        )
