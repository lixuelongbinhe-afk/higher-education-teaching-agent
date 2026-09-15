"""Persist knowledge metadata in immutable assignment snapshots.

Revision ID: 0002_snapshot_metadata
Revises: 0001_initial
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_snapshot_metadata"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "assignment_snapshots",
        sa.Column("metadata_json", sa.Text(), nullable=False, server_default="{}"),
    )
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE assignment_snapshots
            SET metadata_json = COALESCE(
                (SELECT questions.metadata_json
                 FROM questions
                 WHERE questions.id = assignment_snapshots.question_id),
                '{}'
            )
            """
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("assignment_snapshots") as batch_op:
        batch_op.drop_column("metadata_json")
