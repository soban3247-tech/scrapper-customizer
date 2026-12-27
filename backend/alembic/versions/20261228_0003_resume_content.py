"""Keep extracted CV sections and links with the source text."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261228_0003"
down_revision = "20261228_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("resume_texts", sa.Column("structured_content", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("resume_texts", "structured_content")
