"""Initial schema -- all tables, indexes, constraints.

Revision ID: 001
Revises: None
Create Date: 2025-01-01 00:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Enum types
appointment_status = postgresql.ENUM(
    "confirmed", "cancelled", "completed",
    name="appointment_status",
    create_type=False,
)
appointment_source = postgresql.ENUM(
    "telegram", "manual", "web",
    name="appointment_source",
    create_type=False,
)


def upgrade() -> None:
    # Extensions
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    # Enum types
    appointment_status.create(op.get_bind(), checkfirst=True)
    appointment_source.create(op.get_bind(), checkfirst=True)

    # --- businesses ---
    op.create_table(
        "businesses",
        sa.Column("id", sa.Uuid(), primary_key=True, default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("owner_name", sa.String(100), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("telegram_bot_token", sa.String(255), nullable=True),
        sa.Column("reminder_hours", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --- services ---
    op.create_table(
        "services",
        sa.Column("id", sa.Uuid(), primary_key=True, default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", sa.Uuid(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "name", name="uq_services_business_name"),
    )
    op.create_index("idx_services_business_active", "services", ["business_id", "is_active"])

    # --- schedules ---
    op.create_table(
        "schedules",
        sa.Column("id", sa.Uuid(), primary_key=True, default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", sa.Uuid(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.CheckConstraint("end_time > start_time", name="ck_schedules_time_order"),
    )
    op.create_index("idx_schedules_business_day", "schedules", ["business_id", "day_of_week"])

    # --- clients ---
    op.create_table(
        "clients",
        sa.Column("id", sa.Uuid(), primary_key=True, default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", sa.Uuid(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_clients_telegram", "clients", ["telegram_id"])
    op.create_index(
        "uq_clients_business_telegram",
        "clients",
        ["business_id", "telegram_id"],
        unique=True,
        postgresql_where=sa.text("telegram_id IS NOT NULL"),
    )

    # --- appointments ---
    op.create_table(
        "appointments",
        sa.Column("id", sa.Uuid(), primary_key=True, default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", sa.Uuid(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="SET NULL"), nullable=True),
        sa.Column("service_id", sa.Uuid(), sa.ForeignKey("services.id", ondelete="SET NULL"), nullable=True),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", appointment_status, nullable=False, server_default="confirmed"),
        sa.Column("source", appointment_source, nullable=False, server_default="manual"),
        sa.Column("reminder_sent", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_appointments_business_date", "appointments", ["business_id", "start_at"])
    op.create_index(
        "idx_appointments_reminder",
        "appointments",
        ["reminder_sent", "start_at"],
        postgresql_where=sa.text("status = 'confirmed'"),
    )

    # EXCLUDE constraint for overlapping appointments (requires btree_gist)
    op.execute("""
        ALTER TABLE appointments
        ADD CONSTRAINT excl_appointments_no_overlap
        EXCLUDE USING gist (
            business_id WITH =,
            tstzrange(start_at, end_at) WITH &&
        )
        WHERE (status = 'confirmed')
    """)


def downgrade() -> None:
    op.drop_table("appointments")
    op.drop_table("clients")
    op.drop_table("schedules")
    op.drop_table("services")
    op.drop_table("businesses")

    appointment_status.drop(op.get_bind(), checkfirst=True)
    appointment_source.drop(op.get_bind(), checkfirst=True)

    op.execute("DROP EXTENSION IF EXISTS btree_gist")
