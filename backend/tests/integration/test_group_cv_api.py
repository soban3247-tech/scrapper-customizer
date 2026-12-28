from io import BytesIO
from uuid import UUID

from docx import Document
from fastapi.testclient import TestClient

from job_assistant.api.auth import AuthenticatedUser, get_authenticated_user
from job_assistant.api.main import app
from job_assistant.api.routes.jobs import get_search_persistence_service
from job_assistant.api.routes.profiles import get_profile_persistence_service
from job_assistant.db import Base, build_session_factory
from job_assistant.models import Job, Profile, SearchConfig
from job_assistant.persistence import ProfilePersistenceService, SearchPersistenceService


def test_generate_edit_and_export_owned_group_with_both_templates(tmp_path, monkeypatch):
    factory = build_session_factory(f"sqlite:///{tmp_path / 'group-cv.db'}")
    Base.metadata.create_all(factory.kw["bind"])
    profiles = ProfilePersistenceService(factory)
    searches = SearchPersistenceService(factory)
    active_user = UUID(int=1)
    profiles.save_extraction(
        user_id=active_user,
        profile=Profile(full_name="Synthetic Candidate", skills=["Python", "Java"]),
        extracted_text="Experience\nBuilt Python services.",
        source_filename="synthetic.docx",
        source_format="docx",
    )
    postings = [
        Job(title=title, company="Synthetic Co", source="Fixture",
            description=description, apply_url=f"https://example.test/{index}")
        for index, (title, description) in enumerate([
            ("Cloud Engineer", "Python AWS"), ("Cloud Architect", "Python AWS"),
            ("QA Engineer", "Playwright Java"),
        ])
    ]
    stored = searches.save_search(
        user_id=active_user, config=SearchConfig(query="Cloud Engineer"),
        jobs=postings, issues=[],
    )
    monkeypatch.setitem(app.dependency_overrides, get_authenticated_user,
                        lambda: AuthenticatedUser(user_id=active_user, claims={}))
    monkeypatch.setitem(app.dependency_overrides, get_search_persistence_service, lambda: searches)
    monkeypatch.setitem(app.dependency_overrides, get_profile_persistence_service, lambda: profiles)
    client = TestClient(app)
    group = {"search_id": str(stored.search_id), "stack": "Cloud"}

    templates = client.get("/resumes/templates").json()
    assert [template["id"] for template in templates] == ["classic", "modern"]
    response = client.post("/resumes/customize", json=group)
    assert response.status_code == 200
    result = response.json()
    assert result["missing_skills"] == ["AWS"]
    assert result["draft"]["skills"] == "Python"
    assert "Built Python services." in result["draft"]["body"]

    report = client.post("/resumes/compare", json={**group, "draft": result["draft"]})
    assert report.status_code == 200
    assert len(report.json()) == 2
    assert report.json()[0]["missing"] == ["AWS"]
    assert report.json()[0]["original"] == 50
    result["draft"]["body"] += "\nReviewed CV wording."
    for template, font in [("classic", "Arial"), ("modern", "Calibri")]:
        payload = {**group, "template_id": template, "draft": result["draft"]}
        response = client.post("/resumes/export", json=payload)
        assert response.status_code == 200
        assert "attachment" in response.headers["Content-Disposition"]
        doc = Document(BytesIO(response.content))
        assert doc.styles["Normal"].font.name == font
        assert doc.paragraphs[-1].text == "Reviewed CV wording."

    preview = {**group, "template_id": "modern", "draft": result["draft"]}
    page = client.post("/resumes/preview", json=preview)
    assert page.status_code == 200
    assert page.headers["X-Page-Count"] == "1"
    assert page.headers["Cache-Control"] == "no-store"
    assert page.content.startswith(b"\x89PNG")
    preview["draft"]["body"] = "Example project\n" * 130
    second = client.post("/resumes/preview?page=2", json=preview)
    assert int(second.headers["X-Page-Count"]) > 1
    assert second.headers["X-Page-Number"] == "2"
    injected = {**result["draft"], "body": "Summary\nInvented AWS experience."}
    review = client.post("/resumes/rewrite", json={**group, "draft": injected})
    assert review.status_code == 200
    assert review.json()["changes"] == []
    assert len(review.json()["scores"]) == 2
    active_user = UUID(int=2)
    assert client.post("/resumes/rewrite", json={**group, "draft": injected}).status_code == 404
    assert client.post("/resumes/preview", json=preview).status_code == 404
    assert client.post("/resumes/customize", json=group).status_code == 404
    assert client.post("/resumes/export", json=payload).status_code == 404


def test_reordered_projects_preserve_link_destinations_in_both_formats():
    from job_assistant.customizer.group_cv import build_draft, render_docx, render_pdf
    from job_assistant.resume.reader import read_resume_bytes
    from job_assistant.resume.structure import parse_content

    text = "Projects\nMobile App\nProject link\n- Swift\nData API\nProject link\n- Python"
    content = parse_content(text, [
        ("Project link", "https://example.test/mobile", 0),
        ("Project link", "https://example.test/data", 1),
    ])
    job = Job(title="Python Developer", company="Example", source="Fixture",
              apply_url="https://example.test/job")
    draft, _ = build_draft(Profile(skills=["Python"]), text, [job], content)
    assert "project link" not in draft.body.lower()
    assert {link.label for link in draft.links} == {"Data API", "Mobile App"}
    assert draft.body.index("Data API") < draft.body.index("Mobile App")
    for extension, renderer in [("pdf", render_pdf), ("docx", render_docx)]:
        output = read_resume_bytes(renderer(draft, "classic"), "cv." + extension)
        assert [link.url for link in output.content.links] == [
            "https://example.test/data", "https://example.test/mobile",
        ]
        assert "projects" in [section.kind for section in output.content.sections]


def test_stack_combinations_and_custom_skills():
    from job_assistant.matching.stacks import SearchMatcher

    matcher = SearchMatcher(SearchConfig(query="Engineer", skills=["Rust", "Elixir"]))
    for title, expected in [
        ("AI Backend Engineer", "AI + Backend"),
        ("Cloud Security Engineer", "Cloud + Security"),
        ("Rust Elixir Engineer", "Elixir + Rust"),
    ]:
        job = Job(title=title, company="Example", source="Fixture",
                  apply_url="https://example.test/job")
        assert matcher.match(job).stack == expected


def test_linked_employer_keeps_whole_heading_bold():
    import pymupdf
    from job_assistant.customizer.group_cv import CvDraft, render_docx, render_pdf
    from job_assistant.resume.structure import ResumeLink

    draft = CvDraft(name="Candidate", skills="", body=(
        "Experience\nEngineer, Example April 2026 - June 2026\n- Tested APIs."
    ), links=[ResumeLink(label="Example", url="https://example.test")])
    for template in ("classic", "modern"):
        with pymupdf.open(stream=render_pdf(draft, template), filetype="pdf") as doc:
            spans = [s for block in doc[0].get_text("dict")["blocks"]
                     for line in block["lines"] for s in line["spans"]]
            assert all("Bold" in s["font"] for s in spans if "2026" in s["text"] or "Example" in s["text"])
            assert doc[0].get_links()
        doc = Document(BytesIO(render_docx(draft, template)))
        assert all(run.bold for run in doc.paragraphs[2].runs)
        assert doc.paragraphs[2].hyperlinks[0].runs[0].bold
