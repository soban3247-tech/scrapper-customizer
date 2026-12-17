from uuid import UUID

from fastapi.testclient import TestClient

from job_assistant.api.auth import AuthenticatedUser, get_authenticated_user
from job_assistant.api.main import app
from job_assistant.api.routes.profiles import get_profile_persistence_service
from job_assistant.db import Base, build_session_factory
from job_assistant.models import Profile
from job_assistant.persistence import ProfilePersistenceService


USER_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
USER_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")


def _identity(user_id: UUID) -> AuthenticatedUser:
    return AuthenticatedUser(user_id=user_id, claims={"sub": str(user_id)})


def test_profile_api_uses_only_the_authenticated_subject(tmp_path) -> None:
    factory = build_session_factory(f"sqlite:///{tmp_path / 'api-ownership.db'}")
    Base.metadata.create_all(factory.kw["bind"])
    persistence = ProfilePersistenceService(factory)
    persistence.save_extraction(
        user_id=USER_A,
        profile=Profile(full_name="Synthetic A", skills=["Python"]),
        extracted_text="synthetic a",
        source_filename="a.pdf",
        source_format="pdf",
    )
    persistence.save_extraction(
        user_id=USER_B,
        profile=Profile(full_name="Synthetic B", skills=["TypeScript"]),
        extracted_text="synthetic b",
        source_filename="b.docx",
        source_format="docx",
    )
    active_user = {"identity": _identity(USER_A)}
    app.dependency_overrides[get_authenticated_user] = lambda: active_user["identity"]
    app.dependency_overrides[get_profile_persistence_service] = lambda: persistence
    client = TestClient(app)
    try:
        profile_a = client.get("/profiles/current")
        updated_a = client.put(
            "/profiles/current",
            json={"full_name": "Synthetic A Updated", "skills": ["FastAPI"]},
        )
        active_user["identity"] = _identity(USER_B)
        profile_b = client.get("/profiles/current")
        active_user["identity"] = _identity(USER_A)
        deleted_a = client.delete("/profiles/current")
        active_user["identity"] = _identity(USER_B)
        profile_b_after_delete = client.get("/profiles/current")
    finally:
        app.dependency_overrides.clear()

    assert profile_a.json()["profile"]["full_name"] == "Synthetic A"
    assert updated_a.json()["profile"]["skills"] == ["FastAPI"]
    assert profile_b.json()["profile"]["full_name"] == "Synthetic B"
    assert deleted_a.status_code == 204
    assert profile_b_after_delete.status_code == 200
