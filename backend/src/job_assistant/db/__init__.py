"""SQLAlchemy persistence foundation for authenticated application data."""

from .base import Base
from .models import JobRecord, MatchRecord, ProfileRecord, ResumeTextRecord, SearchRunRecord
from .rls import apply_authenticated_context
from .session import DatabaseNotConfigured, build_session_factory, get_session_factory

__all__ = [
    "Base",
    "DatabaseNotConfigured",
    "JobRecord",
    "MatchRecord",
    "ProfileRecord",
    "ResumeTextRecord",
    "SearchRunRecord",
    "apply_authenticated_context",
    "build_session_factory",
    "get_session_factory",
]
