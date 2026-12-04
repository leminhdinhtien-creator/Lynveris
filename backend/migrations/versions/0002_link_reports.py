"""Add the private community review queue."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "link_reports",
        sa.Column("ticket", sa.String(36), primary_key=True),
        sa.Column("url_digest", sa.String(64), nullable=False, index=True),
        sa.Column("hostname", sa.String(253), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, index=True),
        sa.Column("note", sa.Text, nullable=False),
        sa.Column("review_note", sa.Text, nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fingerprint", sa.String(16)),
        sa.Column("screenshot", sa.Text),
    )


def downgrade():
    op.drop_table("link_reports")
