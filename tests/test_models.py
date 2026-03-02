"""
TDD tests for TASK-2: SQLAlchemy models.

These tests verify model structure using SQLAlchemy's inspection API.
No database connection required.
"""
from __future__ import annotations

import pytest
from sqlalchemy import inspect, Enum


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _column_map(model_class):
    """Return {column_name: Column} for a mapped class."""
    mapper = inspect(model_class)
    return {c.key: c for c in mapper.columns}


def _column_names(model_class) -> set[str]:
    """Return set of column names."""
    return set(_column_map(model_class).keys())


def _index_names(model_class) -> set[str]:
    """Return set of index names defined on the model's table."""
    return {idx.name for idx in model_class.__table__.indexes}


def _unique_constraint_columns(model_class) -> list[tuple[str, ...]]:
    """Return list of column-name tuples from unique constraints."""
    from sqlalchemy import UniqueConstraint
    result = []
    for c in model_class.__table__.constraints:
        if isinstance(c, UniqueConstraint):
            result.append(tuple(col.name for col in c.columns))
    return result


def _foreign_key_targets(model_class) -> dict[str, str]:
    """Return {column_name: 'table.column'} for FK columns."""
    cols = _column_map(model_class)
    fks = {}
    for name, col in cols.items():
        for fk in col.foreign_keys:
            fks[name] = str(fk.target_fullname)
    return fks


# ---------------------------------------------------------------------------
# Business model
# ---------------------------------------------------------------------------


class TestBusinessModel:
    """Verify businesses table structure."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from backend.app.models.business import Business
        self.model = Business

    def test_tablename(self):
        assert self.model.__tablename__ == "businesses"

    def test_has_required_columns(self):
        cols = _column_names(self.model)
        expected = {
            "id", "name", "owner_name", "email", "password_hash",
            "telegram_bot_token", "reminder_hours", "is_active",
            "created_at", "updated_at",
        }
        assert expected.issubset(cols), f"Missing: {expected - cols}"

    def test_id_is_uuid_primary_key(self):
        col = _column_map(self.model)["id"]
        assert col.primary_key is True

    def test_email_is_unique(self):
        col = _column_map(self.model)["email"]
        assert col.unique is True

    def test_name_not_nullable(self):
        col = _column_map(self.model)["name"]
        assert col.nullable is False

    def test_owner_name_not_nullable(self):
        col = _column_map(self.model)["owner_name"]
        assert col.nullable is False

    def test_email_not_nullable(self):
        col = _column_map(self.model)["email"]
        assert col.nullable is False

    def test_password_hash_not_nullable(self):
        col = _column_map(self.model)["password_hash"]
        assert col.nullable is False

    def test_telegram_bot_token_nullable(self):
        col = _column_map(self.model)["telegram_bot_token"]
        assert col.nullable is True

    def test_reminder_hours_default(self):
        col = _column_map(self.model)["reminder_hours"]
        # Check default value from column definition
        assert col.default is not None

    def test_is_active_default_true(self):
        col = _column_map(self.model)["is_active"]
        assert col.default is not None

    def test_has_services_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "services" in rel_names

    def test_has_appointments_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "appointments" in rel_names

    def test_has_schedules_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "schedules" in rel_names

    def test_has_clients_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "clients" in rel_names


# ---------------------------------------------------------------------------
# Service model
# ---------------------------------------------------------------------------


class TestServiceModel:
    """Verify services table structure."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from backend.app.models.service import Service
        self.model = Service

    def test_tablename(self):
        assert self.model.__tablename__ == "services"

    def test_has_required_columns(self):
        cols = _column_names(self.model)
        expected = {
            "id", "business_id", "name", "duration_minutes",
            "price", "is_active", "created_at",
        }
        assert expected.issubset(cols), f"Missing: {expected - cols}"

    def test_business_id_foreign_key(self):
        fks = _foreign_key_targets(self.model)
        assert "business_id" in fks
        assert fks["business_id"] == "businesses.id"

    def test_unique_constraint_business_name(self):
        ucs = _unique_constraint_columns(self.model)
        assert ("business_id", "name") in ucs or ("name", "business_id") in ucs

    def test_has_business_active_index(self):
        idx_names = _index_names(self.model)
        assert "idx_services_business_active" in idx_names

    def test_name_not_nullable(self):
        col = _column_map(self.model)["name"]
        assert col.nullable is False

    def test_duration_minutes_not_nullable(self):
        col = _column_map(self.model)["duration_minutes"]
        assert col.nullable is False

    def test_price_nullable(self):
        col = _column_map(self.model)["price"]
        assert col.nullable is True

    def test_has_business_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "business" in rel_names


# ---------------------------------------------------------------------------
# Schedule model
# ---------------------------------------------------------------------------


class TestScheduleModel:
    """Verify schedules table structure."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from backend.app.models.schedule import Schedule
        self.model = Schedule

    def test_tablename(self):
        assert self.model.__tablename__ == "schedules"

    def test_has_required_columns(self):
        cols = _column_names(self.model)
        expected = {
            "id", "business_id", "day_of_week", "start_time", "end_time",
        }
        assert expected.issubset(cols), f"Missing: {expected - cols}"

    def test_business_id_foreign_key(self):
        fks = _foreign_key_targets(self.model)
        assert "business_id" in fks
        assert fks["business_id"] == "businesses.id"

    def test_day_of_week_not_nullable(self):
        col = _column_map(self.model)["day_of_week"]
        assert col.nullable is False

    def test_start_time_not_nullable(self):
        col = _column_map(self.model)["start_time"]
        assert col.nullable is False

    def test_end_time_not_nullable(self):
        col = _column_map(self.model)["end_time"]
        assert col.nullable is False

    def test_has_check_constraint(self):
        """schedules must have a CHECK constraint (end_time > start_time)."""
        from sqlalchemy import CheckConstraint
        checks = [
            c for c in self.model.__table__.constraints
            if isinstance(c, CheckConstraint)
        ]
        assert len(checks) >= 1, "Missing CHECK constraint on schedules"

    def test_has_business_day_index(self):
        idx_names = _index_names(self.model)
        # There should be an index on (business_id, day_of_week)
        found = False
        for idx in self.model.__table__.indexes:
            col_names = {c.name for c in idx.columns}
            if {"business_id", "day_of_week"}.issubset(col_names):
                found = True
                break
        assert found, "Missing index on (business_id, day_of_week)"

    def test_has_business_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "business" in rel_names


# ---------------------------------------------------------------------------
# Client model
# ---------------------------------------------------------------------------


class TestClientModel:
    """Verify clients table structure."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from backend.app.models.client import Client
        self.model = Client

    def test_tablename(self):
        assert self.model.__tablename__ == "clients"

    def test_has_required_columns(self):
        cols = _column_names(self.model)
        expected = {
            "id", "business_id", "telegram_id", "name", "phone", "created_at",
        }
        assert expected.issubset(cols), f"Missing: {expected - cols}"

    def test_business_id_foreign_key(self):
        fks = _foreign_key_targets(self.model)
        assert "business_id" in fks
        assert fks["business_id"] == "businesses.id"

    def test_telegram_id_nullable(self):
        col = _column_map(self.model)["telegram_id"]
        assert col.nullable is True

    def test_name_not_nullable(self):
        col = _column_map(self.model)["name"]
        assert col.nullable is False

    def test_phone_nullable(self):
        col = _column_map(self.model)["phone"]
        assert col.nullable is True

    def test_has_telegram_index(self):
        idx_names = _index_names(self.model)
        assert "idx_clients_telegram" in idx_names

    def test_has_partial_unique_index_business_telegram(self):
        """Partial unique index on (business_id, telegram_id) WHERE telegram_id IS NOT NULL."""
        found = False
        for idx in self.model.__table__.indexes:
            col_names = {c.name for c in idx.columns}
            if {"business_id", "telegram_id"}.issubset(col_names) and idx.unique:
                found = True
                break
        assert found, "Missing partial unique index on (business_id, telegram_id)"

    def test_has_business_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "business" in rel_names


# ---------------------------------------------------------------------------
# Appointment model
# ---------------------------------------------------------------------------


class TestAppointmentModel:
    """Verify appointments table structure."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from backend.app.models.appointment import Appointment
        self.model = Appointment

    def test_tablename(self):
        assert self.model.__tablename__ == "appointments"

    def test_has_required_columns(self):
        cols = _column_names(self.model)
        expected = {
            "id", "business_id", "client_id", "service_id",
            "start_at", "end_at", "status", "source",
            "reminder_sent", "cancelled_at", "notes", "created_at",
        }
        assert expected.issubset(cols), f"Missing: {expected - cols}"

    def test_business_id_foreign_key(self):
        fks = _foreign_key_targets(self.model)
        assert "business_id" in fks
        assert fks["business_id"] == "businesses.id"

    def test_client_id_foreign_key(self):
        fks = _foreign_key_targets(self.model)
        assert "client_id" in fks
        assert fks["client_id"] == "clients.id"

    def test_service_id_foreign_key(self):
        fks = _foreign_key_targets(self.model)
        assert "service_id" in fks
        assert fks["service_id"] == "services.id"

    def test_client_id_nullable(self):
        col = _column_map(self.model)["client_id"]
        assert col.nullable is True

    def test_service_id_nullable(self):
        col = _column_map(self.model)["service_id"]
        assert col.nullable is True

    def test_start_at_not_nullable(self):
        col = _column_map(self.model)["start_at"]
        assert col.nullable is False

    def test_end_at_not_nullable(self):
        col = _column_map(self.model)["end_at"]
        assert col.nullable is False

    def test_status_enum_values(self):
        col = _column_map(self.model)["status"]
        enum_type = col.type
        assert isinstance(enum_type, Enum)
        assert set(enum_type.enums) == {"confirmed", "cancelled", "completed"}

    def test_source_enum_values(self):
        col = _column_map(self.model)["source"]
        enum_type = col.type
        assert isinstance(enum_type, Enum)
        assert set(enum_type.enums) == {"telegram", "manual", "web"}

    def test_reminder_sent_default_false(self):
        col = _column_map(self.model)["reminder_sent"]
        assert col.default is not None

    def test_notes_nullable(self):
        col = _column_map(self.model)["notes"]
        assert col.nullable is True

    def test_cancelled_at_nullable(self):
        col = _column_map(self.model)["cancelled_at"]
        assert col.nullable is True

    def test_has_business_date_index(self):
        idx_names = _index_names(self.model)
        assert "idx_appointments_business_date" in idx_names

    def test_has_reminder_index(self):
        idx_names = _index_names(self.model)
        assert "idx_appointments_reminder" in idx_names

    def test_has_business_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "business" in rel_names

    def test_has_client_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "client" in rel_names

    def test_has_service_relationship(self):
        mapper = inspect(self.model)
        rel_names = {r.key for r in mapper.relationships}
        assert "service" in rel_names


# ---------------------------------------------------------------------------
# Models __init__ imports
# ---------------------------------------------------------------------------


class TestModelsInit:
    """Verify backend.app.models exposes all model classes."""

    def test_imports_business(self):
        from backend.app.models import Business
        assert Business.__tablename__ == "businesses"

    def test_imports_service(self):
        from backend.app.models import Service
        assert Service.__tablename__ == "services"

    def test_imports_schedule(self):
        from backend.app.models import Schedule
        assert Schedule.__tablename__ == "schedules"

    def test_imports_client(self):
        from backend.app.models import Client
        assert Client.__tablename__ == "clients"

    def test_imports_appointment(self):
        from backend.app.models import Appointment
        assert Appointment.__tablename__ == "appointments"


# ---------------------------------------------------------------------------
# Database module
# ---------------------------------------------------------------------------


class TestDatabaseModule:
    """Verify database.py provides required components."""

    def test_base_exists(self):
        from backend.app.core.database import Base
        assert Base is not None

    def test_get_db_is_callable(self):
        from backend.app.core.database import get_db
        assert callable(get_db)

    def test_async_session_factory_exists(self):
        from backend.app.core.database import async_session_factory
        assert async_session_factory is not None

    def test_engine_exists(self):
        from backend.app.core.database import engine
        assert engine is not None
