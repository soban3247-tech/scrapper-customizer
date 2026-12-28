"""Build CV drafts from user facts and render them as downloadable DOCX."""

import re
from io import BytesIO
from typing import Literal

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor
from pydantic import BaseModel, ConfigDict, Field

from job_assistant.models import Job, Profile
from job_assistant.resume.taxonomy import SKILL_ALIASES
from job_assistant.resume.structure import ResumeContent, ResumeLink, SECTION_NAMES

TemplateId = Literal["classic", "modern"]
TEMPLATES = [
    {"id": "classic", "name": "Classic"},
    {"id": "modern", "name": "Modern"},
]
MAX_BODY_LENGTH = 200_000


class CvDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    links: list[ResumeLink] = Field(default_factory=list)
    name: str = Field(max_length=1000)
    skills: str = Field(max_length=10_000)
    body: str = Field(min_length=1, max_length=MAX_BODY_LENGTH)


def _skill_pattern(skill: str, *aliases: str) -> re.Pattern[str]:
    terms = "|".join(re.escape(term) for term in (skill, *aliases))
    return re.compile(rf"(?<!\w)(?:{terms})(?!\w)", re.IGNORECASE)


def tailor_sections(content: ResumeContent, skills: list[str]) -> tuple[str, list[ResumeLink]]:
    """Prioritize complete project blocks when the source has clear boundaries."""
    patterns = [_skill_pattern(skill, *SKILL_ALIASES.get(skill, ())) for skill in skills]
    links = [link.model_copy() for link in content.links]
    lines = []
    for section in content.sections:
        if section.heading:
            lines.append(section.heading)
        if section.kind != "projects" or not patterns:
            for line in section.lines:
                if lines and (
                    re.fullmatch(r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4} .{1,3} .+", line, re.I)
                    and section.kind in {"experience", "education"}
                ):
                    lines[-1] += "    " + line
                elif section.kind == "summary" and lines and lines[-1] != section.heading:
                    lines[-1] += " " + line
                else:
                    lines.append(line)
            continue
        blocks = []
        for index, line in enumerate(section.lines):
            following = section.lines[index + 1:index + 2]
            starts_project = (
                line and not line.startswith(("\u2022", "- "))
                and line[:1].isupper() and following
                and (following[0].casefold() == "project link" or following[0].startswith(("\u2022", "- ")))
                and line.casefold() != "project link"
            )
            if not blocks or starts_project:
                blocks.append([])
            if line.casefold() == "project link" and blocks[-1]:
                blocks[-1][-1] += "    " + line
            else:
                blocks[-1].append(line)
        ordered = sorted(
            range(len(blocks)),
            key=lambda i: sum(bool(pattern.search(" ".join(blocks[i]))) for pattern in patterns),
            reverse=True,
        )
        # Recalculate each link's occurrence within the reordered project blocks.
        for link in links:
            offset = sum(line.count(link.label) for line in lines)
            counts = [sum(line.count(link.label) for line in block) for block in blocks]
            current = link.occurrence - offset
            if not 0 <= current < sum(counts):
                continue
            for index, count in enumerate(counts):
                if current < count:
                    prior = ordered[:ordered.index(index)]
                    link.occurrence = offset + sum(counts[i] for i in prior) + current
                    break
                current -= count
        for index in ordered:
            lines.extend(blocks[index])
    # A PDF often splits one bullet across several physical lines.
    merged = []
    for line in lines:
        if (merged and merged[-1].startswith(("\u2022", "- "))
                and line[:1].islower() and not section_heading([(line, None)])):
            merged[-1] += " " + line
        else:
            merged.append(line)
    return _project_titles("\n".join(merged).strip(), links)


def _project_titles(body: str, links: list[ResumeLink]) -> tuple[str, list[ResumeLink]]:
    """Retarget extracted icon labels after project sorting, including duplicate titles."""
    result = []
    section = ""
    occurrences = {}
    for line in body.splitlines():
        heading = SECTION_NAMES.get(line.strip().rstrip(":").casefold())
        if heading:
            section = heading
        match = re.fullmatch(r"(?:(.+?)\s+)?(project link)", line, re.I)
        if not match:
            result.append(line)
            continue
        title, label = match.groups()
        occurrence = occurrences.get(label, 0)
        occurrences[label] = occurrence + 1
        if section != "projects" or (not title and (not result or section_heading([(result[-1], None)]))):
            result.append(line)
            continue
        if not title:
            title = result.pop()
        link = next((item for item in links if item.label == label and item.occurrence == occurrence), None)
        if link:
            link.label = title
            link.occurrence = sum(previous.count(title) for previous in result)
        result.append(title)
    return "\n".join(result), links


def build_draft(
    profile: Profile, text: str, jobs: list[Job], content: ResumeContent | None = None,
) -> tuple[CvDraft, list[str]]:
    postings = ["\n".join([job.title, job.description, *job.tags]) for job in jobs]
    def count_postings(skill: str, aliases: tuple[str, ...] = ()) -> int:
        pattern = _skill_pattern(skill, *aliases)
        return sum(bool(pattern.search(posting)) for posting in postings)

    counts = {
        skill: count_postings(skill, aliases)
        for skill, aliases in SKILL_ALIASES.items()
    }
    aliases_to_skill = {
        alias.casefold(): skill
        for skill, aliases in SKILL_ALIASES.items()
        for alias in (skill, *aliases)
    }
    confirmed = {aliases_to_skill.get(skill.casefold(), skill) for skill in profile.skills}

    def frequency(skill: str) -> int:
        canonical = aliases_to_skill.get(skill.casefold(), skill)
        if canonical in counts:
            return counts[canonical]
        return count_postings(skill)

    confirmed_counts = {skill: frequency(skill) for skill in profile.skills}
    highlighted = sorted(
        (skill for skill in confirmed_counts if confirmed_counts[skill]),
        key=confirmed_counts.__getitem__,
        reverse=True,
    )
    common = sorted(counts, key=counts.__getitem__, reverse=True)
    gaps = [
        skill for skill in common
        if counts[skill] >= len(jobs) // 2 + 1 and skill not in confirmed
    ]
    links = []
    if content:
        text, links = tailor_sections(content, highlighted)
    name = (profile.full_name or "")[:1000]
    if not name and content and content.sections[0].lines:
        candidate = content.sections[0].lines[0].strip()
        if 2 <= len(candidate.split()) <= 4 and all(word.istitle() for word in candidate.split()):
            if not any(word in candidate.casefold() for word in ("engineer", "developer", "analyst")):
                name = candidate[:1000]
    if name and text.splitlines()[0].strip().casefold() == name.casefold():
        text = text.partition("\n")[2].strip() or text
    return CvDraft(
        name=name,
        links=links,
        skills=", ".join(highlighted)[:10_000],
        body=text[:MAX_BODY_LENGTH],
    ), gaps


def linked_lines(draft: CvDraft):
    """Keep each URL attached to its original label, including repeated labels."""
    spans = []
    unmatched = []
    for link in draft.links:
        start = -1
        for _ in range(link.occurrence + 1):
            start = draft.body.find(link.label, start + 1)
            if start < 0:
                break
        if start < 0 or "\n" in link.label:
            unmatched.append(link)
        else:
            spans.append((start, start + len(link.label), link))
    spans.sort(key=lambda span: (span[0], -span[1]))
    cursor = 0
    fragments = []
    for start, end, link in spans:
        if start < cursor:
            unmatched.append(link)
            continue
        fragments.append((draft.body[cursor:start], None))
        fragments.append((link.label, link.url))
        cursor = end
    fragments.append((draft.body[cursor:], None))
    row = []
    for text, url in fragments:
        for index, part in enumerate(text.split("\n")):
            if index:
                yield row
                row = []
            if part:
                row.append((part, url))
    yield row
    for link in unmatched:
        yield [(link.label, link.url)]


def section_heading(row) -> bool:
    return len(row) == 1 and row[0][0].strip().rstrip(":").casefold() in SECTION_NAMES


def cv_rows(draft: CvDraft):
    """Merge new terms into Skills without repeating existing skills or moving links."""
    rows = list(linked_lines(draft))
    headings = {
        index: SECTION_NAMES[row[0][0].strip().rstrip(":").casefold()]
        for index, row in enumerate(rows) if section_heading(row)
    }
    start = next((i for i, kind in headings.items() if kind == "skills"), None)
    if start is None:
        if draft.skills:
            position = next((i for i, kind in headings.items()
                             if kind not in {"contact", "summary"}), len(rows))
            rows[position:position] = [[("Skills", None)], [(draft.skills, None)]]
        return rows

    if rows[start][0][0].strip().rstrip(":").casefold() == "relevant skills":
        rows[start] = [("Skills", None)]
    end = next((i for i in headings if i > start), len(rows))
    existing = " ".join(label for row in rows[start + 1:end] for label, _ in row)
    categories = {
        "ai": {"mcp", "langgraph", "langchain", "llm", "pytorch", "tensorflow", "scikit-learn"},
        "web": {"fastapi", "django", "flask", "next.js", "react", "node.js"},
    }
    additions = []
    for term in re.split(r"[,;\n]", draft.skills):
        term = term.strip()
        if term and not _skill_pattern(term, *SKILL_ALIASES.get(term, ())).search(existing):
            for row in rows[start + 1:end]:
                if not row:
                    continue
                heading, separator, _ = row[0][0].partition(":")
                if separator and any(
                    re.search(rf"\b{key}\b", heading, re.I) and term.casefold() in terms
                    for key, terms in categories.items()
                ):
                    row.append((", " + term, None))
                    break
            else:
                additions.append(term)
            existing += " " + term
    if additions:
        rows.insert(start + 1, [(", ".join(additions), None)])
    return rows


def _bold_rows(rows):
    section = ""
    for index, row in enumerate(rows):
        if section_heading(row):
            section = SECTION_NAMES[row[0][0].strip().rstrip(":").casefold()]
            continue
        if section not in {"experience", "projects"} or not row:
            continue
        text = "".join(label for label, _ in row).strip()
        bullets = ("\u2022", "- ", "* ")
        if not text or text.startswith(bullets):
            continue
        following = rows[index + 1] if index + 1 < len(rows) else []
        dated = re.search(r"\b(?:19|20)\d{2}\s*[-\u2013\u2014]\s*.+", text)
        if (section == "experience" and dated) or (following and following[0][0].startswith(bullets)):
            yield index


def render_pdf(draft: CvDraft, template_id: TemplateId) -> bytes:
    from html import escape

    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate

    stream = BytesIO()
    document = SimpleDocTemplate(
        stream, pagesize=letter, leftMargin=30, rightMargin=30,
        topMargin=26, bottomMargin=24, title=draft.name or "CV",
    )
    accent = "#17634E" if template_id == "modern" else "#141414"
    body = ParagraphStyle("Body", fontName="Helvetica", fontSize=9.5, leading=10.5, spaceAfter=0.8)
    heading = ParagraphStyle("Heading", parent=body, fontName="Helvetica-Bold",
                             fontSize=11, leading=13, textColor=accent, spaceBefore=3,
                             keepWithNext=True)
    title = ParagraphStyle("Name", parent=heading, fontSize=20, leading=24, alignment=1)
    story = []
    if draft.name:
        story.append(Paragraph(escape(draft.name), title))
    contact = ParagraphStyle("Contact", parent=body, alignment=1, fontSize=9)
    rows = cv_rows(draft)
    bold = set(_bold_rows(rows))
    has_contact = bool(rows and any("@" in label or url for label, url in rows[0]))
    section = ""
    for index, row in enumerate(rows):
        parts = [
            f'<link href="{escape(url, quote=True)}"><u>{escape(label)}</u></link>'
            if url else escape(label)
            for label, url in row
        ]
        if not parts:
            continue
        markup = "".join(parts)
        if section_heading(row):
            section = SECTION_NAMES[row[0][0].strip().rstrip(":").casefold()]
            story.append(Paragraph(markup, heading))
            story.append(HRFlowable(width="100%", thickness=0.5, color=accent, spaceAfter=2))
        elif index == 0 and has_contact:
            story.append(Paragraph(markup, contact))
        else:
            first = row[0][0]
            if index in bold:
                markup = "<b>" + markup + "</b>"
            elif section == "education" and "    " in first and not row[0][1]:
                markup = "<b>" + markup.replace("    ", "</b> &nbsp; ", 1)
            elif section == "skills" and ":" in first and not row[0][1]:
                markup = "<b>" + markup.replace(":", ":</b>", 1)
            story.append(Paragraph(markup, body))
    # Distribute spare space across body lines, keeping longer CVs compact.
    width = document.width - 12
    available = document.height - 12
    height = 0
    line_count = 0
    for item in story:
        _, item_height = item.wrap(width, available)
        height += item_height + item.getSpaceBefore() + item.getSpaceAfter()
        if isinstance(item, Paragraph) and item.style is body:
            line_count += len(item.blPara.lines)
    if line_count:
        body.leading += min(2.3, max(0, (available - height - 5) / line_count))
    document.build(story)
    return stream.getvalue()


def render_docx(draft: CvDraft, template_id: TemplateId) -> bytes:
    document = Document()
    modern = template_id == "modern"
    normal = document.styles["Normal"]
    normal.font.name = "Calibri" if modern else "Arial"
    normal.font.size = Pt(9.5)
    normal.paragraph_format.line_spacing = Pt(12)
    normal.paragraph_format.space_after = Pt(1)
    for section in document.sections:
        section.left_margin = section.right_margin = Inches(0.5)
        section.top_margin = section.bottom_margin = Inches(0.4)

    def add_text(text: str, style: str | None = None):
        # XML 1.0 excludes control characters that can occur in extracted text.
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", text)
        return document.add_paragraph(cleaned, style=style)

    document.styles["Title"].font.name = normal.font.name
    document.styles["Title"].font.color.rgb = RGBColor.from_string("17634E" if modern else "000000")
    document.styles["Heading 1"].font.name = normal.font.name
    if draft.name:
        title = add_text(draft.name, "Title")
        title.paragraph_format.line_spacing = Pt(28)
        title.paragraph_format.space_after = Pt(3)
        title.alignment = 1
    heading = document.styles["Heading 1"]
    heading.font.size = Pt(11)
    heading.font.color.rgb = RGBColor.from_string("17634E" if modern else "000000")
    heading.paragraph_format.space_before = Pt(4)
    heading.paragraph_format.space_after = Pt(2)
    heading.paragraph_format.line_spacing = Pt(14)
    rows = cv_rows(draft)
    bold = set(_bold_rows(rows))
    for index, row in enumerate(rows):
        paragraph = document.add_paragraph(style="Heading 1" if section_heading(row) else None)
        for label, url in row:
            run = paragraph.add_run(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", label))
            if index in bold:
                run.bold = True
            if url:
                run.underline = True
                relationship = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
                hyperlink = OxmlElement("w:hyperlink")
                hyperlink.set(qn("r:id"), relationship)
                hyperlink.append(run._r)
                paragraph._p.append(hyperlink)
    output = BytesIO()
    document.save(output)
    return output.getvalue()
