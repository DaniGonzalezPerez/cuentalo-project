"""Add closed_days table.

Revision ID: 002
Revises: 001
Create Date: 2025-01-01 00:00:01.000000

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "closed_days",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "business_id",
            sa.Uuid(),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("business_id", "date", name="uq_closed_days_business_date"),
    )
    op.create_index("idx_closed_days_business_date", "closed_days", ["business_id", "date"])


def downgrade() -> None:
    op.drop_index("idx_closed_days_business_date", table_name="closed_days")
    op.drop_table("closed_days")
