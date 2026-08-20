import json
import os
from uuid import UUID

import pytest
from sqlalchemy import create_engine, inspect, text

from job_assistant.models import Profile
from job_assistant.persistence import ProfilePersistenceService
from job_assistant.db import build_session_factory


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="TEST_DATABASE_URL is required for PostgreSQL RLS integration tests",
)
USER_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
USER_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")


@pytest.fixture(scope="module")
def postgres_engine():
    assert DATABASE_URL is not None
    engine = create_engine(DATABASE_URL)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO auth.users (id) VALUES (:a), (:b) "
                "ON CONFLICT (id) DO NOTHING"
            ),
            {"a": USER_A, "b": USER_B},
        )
    yield engine
    engine.dispose()


def _claims(user_id: UUID) -> str:
    return json.dumps({"sub": str(user_id), "role": "authenticated"})


def test_alembic_head_created_all_application_tables_and_policies(postgres_engine) -> None:
    tables = set(inspect(postgres_engine).get_table_names())
    assert {"profiles", "resume_texts", "search_runs", "jobs", "matches"} <= tables

    with postgres_engine.connect() as connection:
        protected = connection.execute(
            text(
                "SELECT relname, relrowsecurity, relforcerowsecurity "
                "FROM pg_class WHERE relname = ANY(:tables)"
            ),
            {"tables": ["profiles", "resume_texts", "search_runs", "jobs", "matches"]},
        ).all()
        policies = connection.execute(
            text(
                "SELECT tablename, policyname FROM pg_policies "
                "WHERE tablename = ANY(:tables)"
            ),
            {"tables": ["profiles", "resume_texts", "search_runs", "jobs", "matches"]},
        ).all()

    assert len(protected) == 5
    assert all(row.relrowsecurity and row.relforcerowsecurity for row in protected)
    assert {row.tablename for row in policies} == {
        "profiles",
        "resume_texts",
        "search_runs",
        "jobs",
        "matches",
    }


def test_rls_and_repository_scoping_isolate_two_users(postgres_engine) -> None:
    assert DATABASE_URL is not None
    service = ProfilePersistenceService(build_session_factory(DATABASE_URL))
    service.save_extraction(
        user_id=USER_A,
        profile=Profile(full_name="Synthetic A", skills=["Python"]),
        extracted_text="synthetic text a",
        source_filename="a.pdf",
        source_format="pdf",
    )
    service.save_extraction(
        user_id=USER_B,
        profile=Profile(full_name="Synthetic B", skills=["TypeScript"]),
        extracted_text="synthetic text b",
        source_filename="b.docx",
        source_format="docx",
    )

    assert service.load_current(user_id=USER_A).profile.full_name == "Synthetic A"  # type: ignore[union-attr]
    assert service.load_current(user_id=USER_B).profile.full_name == "Synthetic B"  # type: ignore[union-attr]

    with postgres_engine.begin() as connection:
        connection.execute(text("SET LOCAL ROLE authenticated"))
        connection.execute(
            text("SELECT set_config('request.jwt.claims', :claims, true)"),
            {"claims": _claims(USER_A)},
        )
        visible_profiles = connection.execute(
            text("SELECT user_id, full_name FROM profiles")
        ).all()
        visible_resumes = connection.execute(
            text("SELECT user_id, extracted_text FROM resume_texts")
        ).all()
        cross_user_update = connection.execute(
            text(
                "UPDATE profiles SET full_name = 'forbidden' "
                "WHERE user_id = :other_user"
            ),
            {"other_user": USER_B},
        )

    assert visible_profiles == [(USER_A, "Synthetic A")]
    assert visible_resumes == [(USER_A, "synthetic text a")]
    assert cross_user_update.rowcount == 0
