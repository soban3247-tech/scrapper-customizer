"""Apply the validated request identity to PostgreSQL RLS helpers."""

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


def apply_authenticated_context(session: Session, user_id: UUID) -> None:
    """Set an authenticated role and transaction-local JWT claims on Postgres."""

    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        return
    claims = json.dumps({"sub": str(user_id), "role": "authenticated"})
    session.execute(text("SET LOCAL ROLE authenticated"))
    session.execute(
        text("SELECT set_config('request.jwt.claims', :claims, true)"),
        {"claims": claims},
    )
