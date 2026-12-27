from uuid import UUID

import pytest
from sqlalchemy import func, select

from job_assistant.db import (
    Base,
    JobRecord,
    MatchRecord,
    ProfileRecord,
    ResumeTextRecord,
    SearchRunRecord,
    build_session_factory,
)
from job_assistant.models import Job, Profile, SearchConfig
from job_assistant.persistence import (
    PersistenceError,
    ProfilePersistenceService,
    SearchPersistenceService,
)
from job_assistant.scrapers import ScraperIssue


USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")


@pytest.fixture
def session_factory(tmp_path):
    factory = build_session_factory(f"sqlite:///{tmp_path / 'persistence.db'}")
    Base.metadata.create_all(factory.kw["bind"])
    return factory


def _profile(name: str, skill: str) -> Profile:
    return Profile(
        full_name=name,
        skills=[skill],
        job_titles=["Backend Engineer"],
        years_experience=4,
        education=["Synthetic University"],
        domain="Software Engineering",
        preferred_locations=["Karachi"],
        remote_preference=True,
    )


def _job(source_job_id: str = "fixture-1") -> Job:
    return Job(
        source="Fixture",
        source_job_id=source_job_id,
        title="Backend Engineer",
        company="Synthetic Company",
        description="Build Python APIs",
        location="Remote",
        workplace_type="Remote",
        apply_url=f"https://example.test/jobs/{source_job_id}",
        tags=["Python"],
    )


def test_profile_crud_is_scoped_and_raw_file_is_not_stored(session_factory) -> None:
    service = ProfilePersistenceService(session_factory)
    stored_a = service.save_extraction(
        user_id=USER_A,
        profile=_profile("Synthetic A", "Python"),
        extracted_text="Synthetic A uses Python.",
        source_filename="synthetic-a.docx",
        source_format="docx",
    )
    service.save_extraction(
        user_id=USER_B,
        profile=_profile("Synthetic B", "TypeScript"),
        extracted_text="Synthetic B uses TypeScript.",
        source_filename="synthetic-b.pdf",
        source_format="pdf",
    )

    assert service.load_current(user_id=USER_A) == stored_a
    assert service.load_current(user_id=USER_B).profile.full_name == "Synthetic B"  # type: ignore[union-attr]

    updated = service.update_current(
        user_id=USER_A,
        profile=_profile("Synthetic A Updated", "FastAPI"),
    )
    assert updated is not None
    assert updated.profile.skills == ["FastAPI"]
    assert service.load_current(user_id=USER_B).profile.skills == ["TypeScript"]  # type: ignore[union-attr]

    with session_factory() as session:
        resumes = session.scalars(select(ResumeTextRecord)).all()
        assert {resume.source_filename for resume in resumes} == {
            "synthetic-a.docx",
            "synthetic-b.pdf",
        }
        assert all(not hasattr(resume, "raw_file") for resume in resumes)


def test_reextract_updates_one_current_profile_and_text(session_factory) -> None:
    service = ProfilePersistenceService(session_factory)
    first = service.save_extraction(
        user_id=USER_A,
        profile=_profile("Synthetic A", "Python"),
        extracted_text="first synthetic text",
        source_filename="first.pdf",
        source_format="pdf",
    )
    second = service.save_extraction(
        user_id=USER_A,
        profile=_profile("Synthetic A", "FastAPI"),
        extracted_text="second synthetic text",
        source_filename="second.docx",
        source_format="docx",
    )

    assert second.profile_id == first.profile_id
    with session_factory() as session:
        assert session.scalar(select(func.count(ProfileRecord.id))) == 1
        resume = session.scalar(select(ResumeTextRecord))
        assert resume is not None
        assert resume.extracted_text == "second synthetic text"
        assert resume.source_filename == "second.docx"


def test_profile_delete_cascades_resume_text_and_dependent_matches(session_factory) -> None:
    profiles = ProfilePersistenceService(session_factory)
    searches = SearchPersistenceService(session_factory)
    profile = profiles.save_extraction(
        user_id=USER_A,
        profile=_profile("Synthetic A", "Python"),
        extracted_text="synthetic text",
        source_filename="synthetic.pdf",
        source_format="pdf",
    )
    search = searches.save_search(
        user_id=USER_A,
        config=SearchConfig(query="Backend", sources=["Fixture"]),
        jobs=[_job()],
        issues=[],
    )
    with session_factory() as session, session.begin():
        session.add(
            MatchRecord(
                user_id=USER_A,
                job_id=search.jobs[0].job_id,
                profile_id=profile.profile_id,
                score=80,
                evidence={"skills": ["Python"]},
                algorithm_version="synthetic-v1",
            )
        )

    assert profiles.delete_current(user_id=USER_A) is True
    assert profiles.load_current(user_id=USER_A) is None
    with session_factory() as session:
        assert session.scalar(select(func.count(ResumeTextRecord.id))) == 0
        assert session.scalar(select(func.count(MatchRecord.id))) == 0
        assert session.scalar(select(func.count(JobRecord.id))) == 1


def test_search_persistence_excludes_credentials_and_debug_messages(session_factory) -> None:
    service = SearchPersistenceService(session_factory)
    config = SearchConfig(
        query="Backend",
        sources=["Fixture"],
        source_options={
            "Fixture": {
                "api_key": "must-not-be-persisted",
                "boards": ["synthetic-board"],
            }
        },
    )
    issue = ScraperIssue(
        source_id="Fixture",
        message="debug payload must not be persisted",
        code="synthetic_failure",
    )

    stored = service.save_search(
        user_id=USER_A,
        config=config,
        jobs=[_job()],
        issues=[issue],
    )

    assert stored.jobs[0].job_id
    with session_factory() as session:
        run = session.get(SearchRunRecord, stored.search_id)
        assert run is not None
        assert "source_options" not in run.config
        assert "must-not-be-persisted" not in str(run.config)
        assert "debug payload" not in str(run.source_errors)
        assert run.source_errors[0]["code"] == "synthetic_failure"


def test_duplicate_jobs_roll_back_the_whole_search(session_factory) -> None:
    service = SearchPersistenceService(session_factory)
    with pytest.raises(PersistenceError):
        service.save_search(
            user_id=USER_A,
            config=SearchConfig(query="Backend", sources=["Fixture"]),
            jobs=[_job(), _job()],
            issues=[],
        )

    with session_factory() as session:
        assert session.scalar(select(func.count(SearchRunRecord.id))) == 0
        assert session.scalar(select(func.count(JobRecord.id))) == 0


def test_saved_ranking_keeps_original_scores_and_is_owner_scoped(session_factory) -> None:
    service = SearchPersistenceService(session_factory)
    stored = service.save_search(
        user_id=USER_A,
        config=SearchConfig(query="Cloud Engineer", skills=["Python"], sources=["Fixture"]),
        jobs=[_job()],
        issues=[],
        queries=["Cloud Engineer", "Backend Engineer"],
        missing_date_count=2,
    )
    assert [run.search_id for run in service.list_searches(user_id=USER_A)] == [stored.search_id]
    assert service.list_searches(user_id=USER_B) == []
    assert service.load_search(user_id=USER_B, search_id=stored.search_id) is None
    restored = service.load_search(user_id=USER_A, search_id=stored.search_id)
    assert restored == stored
    match = restored.ranking.matches[stored.jobs[0].job_id]
    assert (match.score, match.stack, match.matched_skills) == (100, "Backend", ["Python"])
