"""Ordered CV sections and external links detected during upload."""

import re
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator


class ResumeLink(BaseModel):
    label: str = Field(min_length=1)
    url: str
    occurrence: int = Field(default=0, ge=0, le=200_000)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if any(ord(c) < 32 for c in value) or not parsed.path and not parsed.hostname:
            raise ValueError("Invalid link")
        if parsed.scheme in {"https", "http"} and parsed.hostname:
            return value
        if parsed.scheme in {"mailto", "tel"} and parsed.path:
            return value
        raise ValueError("Unsupported link")


class ResumeSection(BaseModel):
    kind: str
    heading: str
    lines: list[str] = Field(default_factory=list)


class ResumeContent(BaseModel):
    sections: list[ResumeSection]
    links: list[ResumeLink]


HEADINGS = {
    "contact": ("contact", "contact information", "contact details"),
    "summary": ("summary", "professional summary", "profile", "technical profile", "objective"),
    "skills": ("skills", "technical skills", "core competencies", "technologies", "relevant skills"),
    "experience": ("experience", "employment", "work history", "employment history",
                   "professional experience", "work experience", "internships"),
    "projects": ("projects", "selected projects", "personal projects", "key projects"),
    "education": ("education", "academic background", "qualifications"),
    "certifications": ("certifications", "certificates", "licenses and certifications"),
}
SECTION_NAMES = {name: kind for kind, headings in HEADINGS.items() for name in headings}
VISIBLE_LINK = re.compile(r"https?://[^\s<>]+|[\w.+-]+@[\w.-]+\.[a-z]{2,}", re.I)


def parse_content(text: str, embedded: list[tuple[str, str, int]] | None = None) -> ResumeContent:
    sections = [ResumeSection(kind="contact", heading="")]
    for line in text.splitlines():
        kind = SECTION_NAMES.get(line.strip().rstrip(":").casefold())
        if kind:
            sections.append(ResumeSection(kind=kind, heading=line))
        else:
            sections[-1].lines.append(line)

    links = []
    for label, url, occurrence in embedded or []:
        label = " ".join(label.split()) or url
        try:
            link = ResumeLink(label=label, url=url, occurrence=occurrence)
        except ValueError:
            continue
        links.append(link)

    known = {link.url for link in links}
    for match in VISIBLE_LINK.finditer(text):
        label = match.group().rstrip(".,;:)]")
        url = label if "://" in label else "mailto:" + label
        if url not in known:
            try:
                links.append(ResumeLink(label=label, url=url))
                known.add(url)
            except ValueError:
                continue
    return ResumeContent(sections=sections, links=links)
