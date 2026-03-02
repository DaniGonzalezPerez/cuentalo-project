"""
TDD tests for TASK-2: Alembic configuration.

These tests verify that Alembic files exist and are correctly structured.
No database connection required.
"""
from __future__ import annotations

import configparser
import pathlib
import importlib.util

import pytest


ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"


class TestAlembicIni:
    """Verify alembic.ini exists and has required configuration."""

    INI_FILE = BACKEND_DIR / "alembic.ini"

    def test_alembic_ini_exists(self):
        assert self.INI_FILE.exists(), "backend/alembic.ini must exist"

    def test_alembic_ini_has_script_location(self):
        config = configparser.ConfigParser()
        config.read(self.INI_FILE)
        assert config.has_option("alembic", "script_location"), (
            "alembic.ini must set script_location"
        )

    def test_alembic_ini_script_location_value(self):
        config = configparser.ConfigParser()
        config.read(self.INI_FILE)
        location = config.get("alembic", "script_location")
        assert location == "alembic", (
            f"script_location should be 'alembic', got '{location}'"
        )


class TestAlembicEnv:
    """Verify alembic/env.py exists and has async support."""

    ENV_FILE = BACKEND_DIR / "alembic" / "env.py"

    def test_env_py_exists(self):
        assert self.ENV_FILE.exists(), "backend/alembic/env.py must exist"

    def test_env_py_imports_base(self):
        content = self.ENV_FILE.read_text()
        assert "Base" in content, "env.py must import Base"

    def test_env_py_has_target_metadata(self):
        content = self.ENV_FILE.read_text()
        assert "target_metadata" in content, (
            "env.py must set target_metadata"
        )

    def test_env_py_has_async_support(self):
        content = self.ENV_FILE.read_text()
        assert "async" in content.lower() or "run_async_migrations" in content, (
            "env.py must have async migration support"
        )


class TestAlembicVersions:
    """Verify migration versions exist."""

    VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"

    def test_versions_dir_exists(self):
        assert self.VERSIONS_DIR.exists(), "backend/alembic/versions/ must exist"

    def test_has_at_least_one_migration(self):
        migrations = list(self.VERSIONS_DIR.glob("*.py"))
        assert len(migrations) >= 1, "Must have at least one migration file"

    def test_initial_migration_has_upgrade(self):
        migrations = sorted(self.VERSIONS_DIR.glob("*.py"))
        content = migrations[0].read_text()
        assert "def upgrade()" in content, (
            "Migration must have upgrade() function"
        )

    def test_initial_migration_has_downgrade(self):
        migrations = sorted(self.VERSIONS_DIR.glob("*.py"))
        content = migrations[0].read_text()
        assert "def downgrade()" in content, (
            "Migration must have downgrade() function"
        )

    def test_initial_migration_creates_businesses_table(self):
        migrations = sorted(self.VERSIONS_DIR.glob("*.py"))
        content = migrations[0].read_text()
        assert "businesses" in content, (
            "Initial migration must create businesses table"
        )

    def test_initial_migration_creates_appointments_table(self):
        migrations = sorted(self.VERSIONS_DIR.glob("*.py"))
        content = migrations[0].read_text()
        assert "appointments" in content, (
            "Initial migration must create appointments table"
        )

    def test_initial_migration_enables_btree_gist(self):
        migrations = sorted(self.VERSIONS_DIR.glob("*.py"))
        content = migrations[0].read_text()
        assert "btree_gist" in content, (
            "Initial migration must enable btree_gist extension"
        )

    def test_initial_migration_has_exclude_constraint(self):
        migrations = sorted(self.VERSIONS_DIR.glob("*.py"))
        content = migrations[0].read_text()
        assert "EXCLUDE" in content or "exclude" in content.lower(), (
            "Initial migration must have EXCLUDE constraint for overlapping appointments"
        )


class TestAlembicScriptMako:
    """Verify script.py.mako template exists."""

    MAKO_FILE = BACKEND_DIR / "alembic" / "script.py.mako"

    def test_script_mako_exists(self):
        assert self.MAKO_FILE.exists(), "backend/alembic/script.py.mako must exist"

    def test_script_mako_has_revision_variable(self):
        content = self.MAKO_FILE.read_text()
        assert "revision" in content, "script.py.mako must reference revision"
