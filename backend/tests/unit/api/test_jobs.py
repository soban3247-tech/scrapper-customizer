from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from job_assistant.api.main import app
from job_assistant.api.auth import AuthenticatedUser, get_authenticated_user
from job_assistant.api.routes.jobs import (
    get_scraper_registry,
    get_search_persistence_service,
)
from job_assistant.matching.stacks import SearchMatcher
from job_assistant.persistence.services import RankingSnapshot
from job_assistant.models import Job, SearchConfig
from job_assistant.persistence import StoredJob, StoredSearch
from job_assistant.scrapers import ScrapeResult, ScraperCapabilities, ScraperRegistry


class FakeScraper:
    source_id = "Fixture"
    display_name = "Fixture Jobs"
    capabilities = ScraperCapabilities(supports_posted_after=True)

    def search(self, config: SearchConfig) -> ScrapeResult:
        return ScrapeResult(
            source_id=self.source_id,
            jobs=[
                Job(
                    source=self.source_id,
                    source_job_id="fixture-1",
                    title=config.query,
                    company="Example Co",
                    posted_date=date(2026, 8, 10),
                    apply_url="https://example.com/jobs/fixture-1",
                    tags=config.skills,
                )
            ],
        )


class PreferenceScraper:
    source_id = "Preferences"
    display_name = "Preference Fixtures"
    capabilities = ScraperCapabilities()

    def search(self, config: SearchConfig) -> ScrapeResult:
        return ScrapeResult(
            source_id=self.source_id,
            jobs=[
                Job(
                    source=self.source_id,
                    source_job_id="karachi-onsite",
                    title="Backend Engineer",
                    company="Example Co",
                    location="Karachi, Pakistan",
                    workplace_type="On-site",
                    apply_url="https://example.com/jobs/karachi-onsite",
                ),
                Job(
                    source=self.source_id,
                    source_job_id="karachi-remote",
                    title="Backend Engineer",
                    company="Example Co",
                    location="Karachi, Pakistan",
                    workplace_type="Remote",
                    apply_url="https://example.com/jobs/karachi-remote",
                ),
                Job(
                    source=self.source_id,
                    source_job_id="lahore-remote",
                    title="Backend Engineer",
                    company="Example Co",
                    location="Lahore, Pakistan",
                    workplace_type="Remote",
                    apply_url="https://example.com/jobs/lahore-remote",
                ),
            ],
        )


def _fake_registry() -> ScraperRegistry:
    return ScraperRegistry([FakeScraper()])


def _preference_registry() -> ScraperRegistry:
    return ScraperRegistry([PreferenceScraper()])


TEST_USER = AuthenticatedUser(
    user_id=UUID("11111111-1111-4111-8111-111111111111"),
    claims={"sub": "11111111-1111-4111-8111-111111111111"},
)


class FakeSearchPersistence:
    def save_search(self, *, jobs, config, queries, issues, missing_date_count, **_kwargs) -> StoredSearch:
        return StoredSearch(
            search_id=UUID("22222222-2222-4222-8222-222222222222"),
            ranking=RankingSnapshot(
                queries=queries, missing_date_count=missing_date_count,
                matches={
                    UUID(int=index + 1): SearchMatcher(config, queries).match(job)
                    for index, job in enumerate(jobs)
                },
            ),
            issues=tuple(issues),
            jobs=[
                StoredJob(
                    job_id=UUID(int=index + 1),
                    job=job,
                )
                for index, job in enumerate(jobs)
            ],
        )


def _override_protected_search(registry_factory) -> None:
    app.dependency_overrides[get_scraper_registry] = registry_factory
    app.dependency_overrides[get_authenticated_user] = lambda: TEST_USER
    app.dependency_overrides[get_search_persistence_service] = FakeSearchPersistence


def test_lists_registered_sources() -> None:
    app.dependency_overrides[get_scraper_registry] = _fake_registry
    try:
        response = TestClient(app).get("/jobs/sources")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()[0]["source_id"] == "Fixture"


def test_search_requires_bearer_authentication() -> None:
    response = TestClient(app).post(
        "/jobs/search",
        json={"query": "Backend Engineer", "sources": ["Fixture"]},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_searches_with_normalized_config() -> None:
    _override_protected_search(_fake_registry)
    try:
        response = TestClient(app).post(
            "/jobs/search",
            json={
                "query": "Backend Engineer",
                "skills": ["Python", "FastAPI"],
                "sources": ["Fixture"],
                "posted_after": "2026-08-01",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["search_id"] == "22222222-2222-4222-8222-222222222222"
    assert payload["jobs"][0]["job_id"] == "00000000-0000-0000-0000-000000000001"
    assert payload["jobs"][0]["title"] == "Backend Engineer"
    assert payload["jobs"][0]["match"] == {
        "stack": "Backend", "score": 100, "title_match": 100,
        "matched_skills": ["Python", "FastAPI"],
    }
    assert payload["jobs"][0]["tags"] == ["Python", "FastAPI"]


def test_search_applies_location_and_remote_only_filters_together() -> None:
    _override_protected_search(_preference_registry)
    try:
        response = TestClient(app).post(
            "/jobs/search",
            json={
                "query": "Backend Engineer",
                "sources": ["Preferences"],
                "location": "  KARACHI  ",
                "remote_only": True,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    jobs = response.json()["jobs"]
    assert [job["source_job_id"] for job in jobs] == ["karachi-remote"]


def test_grouped_search_ranks_once_per_job_and_keeps_sparse_results() -> None:
    class StackScraper(FakeScraper):
        def search(self, config):
            examples = [
                ("AI Engineer", "AWS AWS AWS"),
                ("Cloud Engineer", "Azure"),
                ("Mail Clerk", ""),
                ("AI Engineer", "Python, Amazon Web Services"),
                ("ML Engineer", "PyTorch"),
            ]
            return ScrapeResult(
                source_id=self.source_id,
                jobs=[
                    Job(source=self.source_id, title=title, company="Test",
                        description=description, apply_url=f"https://example.org/{index}")
                    for index, (title, description) in enumerate(examples)
                ],
            )

    _override_protected_search(lambda: ScraperRegistry([StackScraper()]))
    try:
        response = TestClient(app).post("/jobs/search", json={
            "query": "AI Engineer", "skills": ["Python", "AWS", "Amazon Web Services"],
            "sources": ["Fixture"],
        })
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    jobs = response.json()["jobs"]
    assert [job["match"]["stack"] for job in jobs] == [
        "AI + Cloud", "AI + Cloud", "Cloud", "AI", "Other",
    ]
    assert [job["match"]["score"] for job in jobs] == [100, 70, 20, 20, 0]
    assert len({job["job_id"] for job in jobs}) == 5


def test_auto_stack_search_expands_cv_queries_and_deduplicates(monkeypatch) -> None:
    from types import SimpleNamespace

    from job_assistant.api.routes import jobs as jobs_route
    from job_assistant.models import Profile

    seen = []

    class MultiStackScraper(FakeScraper):
        def search(self, config):
            seen.append(config.query)
            return super().search(config)

    profile = Profile(skills=["AWS", "PyTorch"])
    profiles = SimpleNamespace(load_current=lambda **kwargs: SimpleNamespace(profile=profile))
    monkeypatch.setattr(jobs_route, "get_profile_persistence_service", lambda: profiles)
    _override_protected_search(lambda: ScraperRegistry([MultiStackScraper()]))
    try:
        response = TestClient(app).post("/jobs/search", json={
            "query": "Software Engineer", "sources": ["Fixture"], "auto_stacks": True,
        })
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert seen == ["Software Engineer", "Machine Learning Engineer", "Cloud Engineer", "MLOps Engineer"]
    assert response.json()["queries"] == seen
    assert len(response.json()["jobs"]) == 1
