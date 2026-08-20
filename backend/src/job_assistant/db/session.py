"""SQLAlchemy engine and session-factory construction."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from job_assistant.config import get_settings


class DatabaseNotConfigured(RuntimeError):
    pass


def build_engine(database_url: str) -> Engine:
    kwargs: dict[str, object] = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(database_url, **kwargs)
    if database_url.startswith("sqlite"):
        event.listen(
            engine,
            "connect",
            lambda dbapi_connection, _: dbapi_connection.execute(
                "PRAGMA foreign_keys=ON"
            ),
        )
    return engine


def build_session_factory(database_url: str) -> sessionmaker[Session]:
    return sessionmaker(
        bind=build_engine(database_url),
        expire_on_commit=False,
        autoflush=False,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    database_url = get_settings().database_url
    if not database_url:
        raise DatabaseNotConfigured("DATABASE_URL is not configured")
    return build_session_factory(database_url)
