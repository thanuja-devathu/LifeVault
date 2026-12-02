"""backfill stable evaluation filenames for existing labels

Revision ID: 0005
Revises: 0004
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE evaluation_relevance "
            "SET relevant_filename = ("
            "SELECT original_filename FROM documents "
            "WHERE documents.id = evaluation_relevance.document_id"
            ") WHERE relevant_filename IS NULL AND document_id IS NOT NULL"
        )
    )
    op.execute(
        sa.text(
            "UPDATE evaluation_relevance "
            "SET relevant_filename = ("
            "SELECT documents.original_filename FROM document_chunks "
            "JOIN documents ON documents.id = document_chunks.document_id "
            "WHERE document_chunks.id = evaluation_relevance.chunk_id"
            ") WHERE relevant_filename IS NULL AND chunk_id IS NOT NULL"
        )
    )


def downgrade() -> None:
    pass
