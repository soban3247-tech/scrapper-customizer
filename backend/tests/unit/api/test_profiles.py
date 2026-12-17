import asyncio
from datetime import UTC, datetime
from pathlib import Path
from threading import get_ident
from uuid import UUID

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from job_assistant.api.main import app
from job_assistant.api.auth import AuthenticatedUser, get_authenticated_user
from job_assistant.api.routes import profiles as profiles_route
from job_assistant.api.routes.profiles import get_profile_persistence_service
from job_assistant.persistence import StoredProfile
from job_assistant.resume import DEFAULT_MAX_FILE_SIZE

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "cvs"
client = TestClient(app)
TEST_USER = AuthenticatedUser(
    user_id=UUID("11111111-1111-4111-8111-111111111111"),
    claims={"sub": "11111111-1111-4111-8111-111111111111"},
)


class FakeProfilePersistence:
    current: StoredProfile | None = None

    def save_extraction(self, *, profile, source_filename, source_format, **_kwargs):
        timestamp = datetime(2026, 8, 21, tzinfo=UTC)
        self.current = StoredProfile(
            profile_id=UUID("22222222-2222-4222-8222-222222222222"),
            profile=profile,
            source_filename=source_filename,
            source_format=source_format,
            created_at=timestamp,
            updated_at=timestamp,
        )
        return self.current

    def load_current(self, **_kwargs):
        return self.current

    def update_current(self, *, profile, **_kwargs):
        if self.current is None:
            return None
        self.current = StoredProfile(
            profile_id=self.current.profile_id,
            profile=profile,
            source_filename=self.current.source_filename,
            source_format=self.current.source_format,
            created_at=self.current.created_at,
            updated_at=datetime(2026, 8, 22, tzinfo=UTC),
        )
        return self.current

    def delete_current(self, **_kwargs):
        existed = self.current is not None
        self.current = None
        return existed


def _override_protected_profile() -> None:
    app.dependency_overrides[get_authenticated_user] = lambda: TEST_USER
    app.dependency_overrides[get_profile_persistence_service] = FakeProfilePersistence


def test_extract_profile_from_docx() -> None:
    _override_protected_profile()
    cv_path = FIXTURE_DIR / "synthetic_data_cv.docx"
    try:
        with cv_path.open("rb") as cv_file:
            response = client.post(
                "/profiles/extract",
                files={
                    "file": (
                        cv_path.name,
                        cv_file,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["document"]["filename"] == cv_path.name
    assert payload["profile_id"] == "22222222-2222-4222-8222-222222222222"
    assert "Python" in payload["profile"]["skills"]
    assert payload["suggested_search"]["query"]
    assert payload["suggested_search"]["skills"]


def test_rejects_unsupported_resume_type() -> None:
    _override_protected_profile()
    try:
        response = client.post(
            "/profiles/extract",
            files={"file": ("resume.txt", b"Python developer", "text/plain")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert "PDF and DOCX" in response.json()["detail"]


def test_profile_routes_require_bearer_authentication() -> None:
    response = client.get("/profiles/current")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_current_profile_contract_never_returns_extracted_text() -> None:
    persistence = FakeProfilePersistence()
    persistence.save_extraction(
        profile=profiles_route.Profile(skills=["Python"]),
        source_filename="synthetic.docx",
        source_format="docx",
    )
    app.dependency_overrides[get_authenticated_user] = lambda: TEST_USER
    app.dependency_overrides[get_profile_persistence_service] = lambda: persistence
    try:
        response = client.get("/profiles/current")
        rejected_identity = client.put(
            "/profiles/current",
            json={"user_id": str(TEST_USER.user_id), "skills": ["FastAPI"]},
        )
        deleted = client.delete("/profiles/current")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["profile"]["skills"] == ["Python"]
    assert "extracted_text" not in response.text
    assert rejected_identity.status_code == 422
    assert deleted.status_code == 204


class RecordingUpload:
    def __init__(self, data: bytes, *, size: int | None) -> None:
        self.filename = "resume.pdf"
        self.size = size
        self.data = data
        self.read_sizes: list[int] = []
        self.closed = False

    async def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        return self.data[:size]

    async def close(self) -> None:
        self.closed = True


def test_rejects_known_oversized_upload_before_reading_it() -> None:
    upload = RecordingUpload(b"not read", size=DEFAULT_MAX_FILE_SIZE + 1)

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            profiles_route.extract_cv_profile(
                TEST_USER,
                FakeProfilePersistence(),
                upload,  # type: ignore[arg-type]
            )
        )

    assert exc_info.value.status_code == 413
    assert upload.read_sizes == []
    assert upload.closed is True


def test_unknown_upload_size_is_read_with_a_strict_bound() -> None:
    upload = RecordingUpload(
        b"x" * (DEFAULT_MAX_FILE_SIZE + 1),
        size=None,
    )

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            profiles_route.extract_cv_profile(
                TEST_USER,
                FakeProfilePersistence(),
                upload,  # type: ignore[arg-type]
            )
        )

    assert exc_info.value.status_code == 413
    assert upload.read_sizes == [DEFAULT_MAX_FILE_SIZE + 1]


def test_document_parsing_runs_outside_the_event_loop_thread(monkeypatch) -> None:
    upload = RecordingUpload(b"small upload", size=12)
    parser_thread: list[int] = []
    event_loop_thread: list[int] = []

    def recording_parser(data: bytes, filename: str):
        parser_thread.append(get_ident())
        raise ValueError("synthetic parser stop")

    monkeypatch.setattr(profiles_route, "_parse_and_extract", recording_parser)

    async def invoke() -> None:
        event_loop_thread.append(get_ident())
        with pytest.raises(HTTPException):
            await profiles_route.extract_cv_profile(
                TEST_USER,
                FakeProfilePersistence(),
                upload,  # type: ignore[arg-type]
            )

    asyncio.run(invoke())

    assert parser_thread
    assert parser_thread[0] != event_loop_thread[0]
