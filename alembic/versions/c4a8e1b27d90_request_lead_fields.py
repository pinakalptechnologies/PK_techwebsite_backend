"""request lead fields

Revision ID: c4a8e1b27d90
Revises: 48681bf227bd
Create Date: 2026-12-15 20:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4a8e1b27d90"
down_revision: Union[str, Sequence[str], None] = "48681bf227bd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("requests", "email", existing_type=sa.String(length=320), nullable=True)
    op.add_column("requests", sa.Column("company_name", sa.String(length=200), nullable=True))
    op.add_column("requests", sa.Column("phone", sa.String(length=40), nullable=True))
    op.add_column("requests", sa.Column("services", sa.Text(), nullable=True))
    op.add_column("requests", sa.Column("budget_range", sa.String(length=80), nullable=True))
    op.add_column("requests", sa.Column("preferred_contact", sa.String(length=32), nullable=True))
    op.add_column("requests", sa.Column("timezone", sa.String(length=80), nullable=True))
    op.add_column("requests", sa.Column("source_page", sa.String(length=200), nullable=True))
    op.add_column("requests", sa.Column("utm_source", sa.String(length=200), nullable=True))
    op.add_column(
        "requests",
        sa.Column("lead_status", sa.String(length=32), server_default="New", nullable=False),
    )
    op.add_column("requests", sa.Column("notes", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("requests", "notes")
    op.drop_column("requests", "lead_status")
    op.drop_column("requests", "utm_source")
    op.drop_column("requests", "source_page")
    op.drop_column("requests", "timezone")
    op.drop_column("requests", "preferred_contact")
    op.drop_column("requests", "budget_range")
    op.drop_column("requests", "services")
    op.drop_column("requests", "phone")
    op.drop_column("requests", "company_name")
    op.alter_column("requests", "email", existing_type=sa.String(length=320), nullable=False)
