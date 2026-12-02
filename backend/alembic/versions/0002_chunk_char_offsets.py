"""add character offsets to document_chunks

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-11 12:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("document_chunks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("char_start", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("char_end", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("document_chunks", schema=None) as batch_op:
        batch_op.drop_column("char_end")
        batch_op.drop_column("char_start")
