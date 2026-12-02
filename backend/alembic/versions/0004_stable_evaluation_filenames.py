"""preserve evaluation relevance by filename

Revision ID: 0004
Revises: 0003
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("evaluation_relevance", schema=None) as batch_op:
        batch_op.add_column(sa.Column("relevant_filename", sa.String(length=512), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("evaluation_relevance", schema=None) as batch_op:
        batch_op.drop_column("relevant_filename")
