"""request sync tracking

Revision ID: d7f3c91a4b22
Revises: c4a8e1b27d90
Create Date: 2026-12-25 13:01:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d7f3c91a4b22"
down_revision: Union[str, Sequence[str], None] = "c4a8e1b27d90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "requests",
        sa.Column("synced_to_sheet_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "requests",
        sa.Column("summary_emailed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "requests",
        sa.Column("sync_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("requests", sa.Column("last_sync_error", sa.Text(), nullable=True))
    op.create_index(
        op.f("ix_requests_synced_to_sheet_at"),
        "requests",
        ["synced_to_sheet_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_requests_synced_to_sheet_at"), table_name="requests")
    op.drop_column("requests", "last_sync_error")
    op.drop_column("requests", "sync_attempts")
    op.drop_column("requests", "summary_emailed_at")
    op.drop_column("requests", "synced_to_sheet_at")
