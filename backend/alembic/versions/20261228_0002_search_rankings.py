"""Store versioned ranking snapshots on their search runs."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261228_0002"
down_revision = "20260821_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("search_runs", sa.Column("ranking", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("search_runs", "ranking")
