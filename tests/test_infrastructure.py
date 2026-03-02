"""
Infrastructure validation tests for TASK-1.

These tests verify that all infrastructure files exist and are correctly
configured WITHOUT requiring Docker to be running.
"""

import os
import stat
import pathlib

import pytest
import yaml


ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
INFRA_DIR = ROOT_DIR / "infra"
BACKEND_DIR = ROOT_DIR / "backend"


# ---------------------------------------------------------------------------
# .env.example
# ---------------------------------------------------------------------------


class TestEnvExample:
    """Validate .env.example contains all required variables."""

    ENV_EXAMPLE = ROOT_DIR / ".env.example"

    REQUIRED_VARS = [
        "DATABASE_URL",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DB",
        "SECRET_KEY",
        "ALGORITHM",
        "ACCESS_TOKEN_EXPIRE_MINUTES",
        "TELEGRAM_BOT_TOKEN",
        "BUSINESS_ID",
        "API_HOST",
        "API_PORT",
    ]

    def test_env_example_exists(self):
        assert self.ENV_EXAMPLE.exists(), ".env.example must exist at project root"

    def test_env_example_has_required_variables(self):
        content = self.ENV_EXAMPLE.read_text()
        for var in self.REQUIRED_VARS:
            assert var in content, f".env.example missing variable: {var}"


# ---------------------------------------------------------------------------
# docker-compose.yml (production)
# ---------------------------------------------------------------------------


class TestDockerComposeProduction:
    """Validate infra/docker-compose.yml has required services and config."""

    COMPOSE_FILE = INFRA_DIR / "docker-compose.yml"

    @pytest.fixture(autouse=True)
    def load_compose(self):
        assert self.COMPOSE_FILE.exists(), "infra/docker-compose.yml must exist"
        with open(self.COMPOSE_FILE) as f:
            self.compose = yaml.safe_load(f)

    def test_has_services_key(self):
        assert "services" in self.compose

    def test_has_db_service(self):
        assert "db" in self.compose["services"]

    def test_has_api_service(self):
        assert "api" in self.compose["services"]

    def test_has_bot_service(self):
        assert "bot" in self.compose["services"]

    def test_has_nginx_service(self):
        assert "nginx" in self.compose["services"]

    def test_db_uses_postgres_16(self):
        db = self.compose["services"]["db"]
        assert "image" in db
        assert "postgres:16" in db["image"]

    def test_db_has_named_volume(self):
        db = self.compose["services"]["db"]
        volumes = db.get("volumes", [])
        volume_strings = [v if isinstance(v, str) else "" for v in volumes]
        assert any("pgdata" in v for v in volume_strings), (
            "db service must use named volume 'pgdata'"
        )

    def test_db_has_healthcheck(self):
        db = self.compose["services"]["db"]
        assert "healthcheck" in db, "db service must have a healthcheck"

    def test_api_depends_on_db(self):
        api = self.compose["services"]["api"]
        depends = api.get("depends_on", {})
        if isinstance(depends, list):
            assert "db" in depends
        else:
            assert "db" in depends

    def test_bot_depends_on_db_and_api(self):
        bot = self.compose["services"]["bot"]
        depends = bot.get("depends_on", {})
        if isinstance(depends, list):
            assert "db" in depends
            assert "api" in depends
        else:
            assert "db" in depends
            assert "api" in depends

    def test_nginx_depends_on_api(self):
        nginx = self.compose["services"]["nginx"]
        depends = nginx.get("depends_on", {})
        if isinstance(depends, list):
            assert "api" in depends
        else:
            assert "api" in depends

    def test_nginx_exposes_port_80(self):
        nginx = self.compose["services"]["nginx"]
        ports = [str(p) for p in nginx.get("ports", [])]
        assert any("80" in p for p in ports), "nginx must expose port 80"

    def test_pgdata_volume_defined(self):
        volumes = self.compose.get("volumes", {})
        assert "pgdata" in volumes, "Top-level volume 'pgdata' must be defined"


# ---------------------------------------------------------------------------
# docker-compose.dev.yml (development override)
# ---------------------------------------------------------------------------


class TestDockerComposeDev:
    """Validate infra/docker-compose.dev.yml has dev overrides."""

    COMPOSE_FILE = INFRA_DIR / "docker-compose.dev.yml"

    @pytest.fixture(autouse=True)
    def load_compose(self):
        assert self.COMPOSE_FILE.exists(), "infra/docker-compose.dev.yml must exist"
        with open(self.COMPOSE_FILE) as f:
            self.compose = yaml.safe_load(f)

    def test_api_has_volume_mounts(self):
        api = self.compose["services"]["api"]
        volumes = api.get("volumes", [])
        assert len(volumes) > 0, "api service must have volume mounts in dev"

    def test_db_exposes_port_5432(self):
        db = self.compose["services"]["db"]
        ports = [str(p) for p in db.get("ports", [])]
        assert any("5432" in p for p in ports), "db must expose port 5432 in dev"

    def test_api_exposes_port_8000(self):
        api = self.compose["services"]["api"]
        ports = [str(p) for p in api.get("ports", [])]
        assert any("8000" in p for p in ports), "api must expose port 8000 in dev"


# ---------------------------------------------------------------------------
# docker-compose.test.yml
# ---------------------------------------------------------------------------


class TestDockerComposeTest:
    """Validate infra/docker-compose.test.yml for testing."""

    COMPOSE_FILE = INFRA_DIR / "docker-compose.test.yml"

    @pytest.fixture(autouse=True)
    def load_compose(self):
        assert self.COMPOSE_FILE.exists(), "infra/docker-compose.test.yml must exist"
        with open(self.COMPOSE_FILE) as f:
            self.compose = yaml.safe_load(f)

    def test_has_test_db_service(self):
        assert "test-db" in self.compose["services"]

    def test_test_db_uses_tmpfs(self):
        db = self.compose["services"]["test-db"]
        tmpfs = db.get("tmpfs", [])
        volumes = db.get("volumes", [])
        all_mounts = [str(v) for v in volumes] + (
            tmpfs if isinstance(tmpfs, list) else [tmpfs] if tmpfs else []
        )
        has_tmpfs = len(tmpfs) > 0 if tmpfs else any("tmpfs" in str(v) for v in volumes)
        assert has_tmpfs or tmpfs, "test-db must use tmpfs for ephemeral storage"

    def test_has_test_api_service(self):
        assert "test-api" in self.compose["services"]

    def test_test_db_exposes_port_5433(self):
        db = self.compose["services"]["test-db"]
        ports = [str(p) for p in db.get("ports", [])]
        assert any("5433" in p for p in ports), "test-db must expose port 5433"


# ---------------------------------------------------------------------------
# nginx.conf
# ---------------------------------------------------------------------------


class TestNginxConfig:
    """Validate infra/nginx.conf has required proxy rules."""

    NGINX_CONF = INFRA_DIR / "nginx.conf"

    def test_nginx_conf_exists(self):
        assert self.NGINX_CONF.exists(), "infra/nginx.conf must exist"

    def test_proxies_api(self):
        content = self.NGINX_CONF.read_text()
        assert "/api/" in content, "nginx.conf must proxy /api/"
        assert "api:8000" in content, "nginx.conf must proxy to api:8000"

    def test_proxies_websocket(self):
        content = self.NGINX_CONF.read_text()
        assert "/ws/" in content, "nginx.conf must proxy /ws/"
        assert "Upgrade" in content, "nginx.conf must handle WebSocket upgrade"

    def test_has_forwarding_headers(self):
        content = self.NGINX_CONF.read_text()
        assert "X-Real-IP" in content, "nginx.conf must set X-Real-IP header"
        assert "X-Forwarded-For" in content, (
            "nginx.conf must set X-Forwarded-For header"
        )


# ---------------------------------------------------------------------------
# Dockerfile (production)
# ---------------------------------------------------------------------------


class TestDockerfile:
    """Validate backend/Dockerfile exists and uses correct base image."""

    DOCKERFILE = BACKEND_DIR / "Dockerfile"

    def test_dockerfile_exists(self):
        assert self.DOCKERFILE.exists(), "backend/Dockerfile must exist"

    def test_uses_python_312_slim(self):
        content = self.DOCKERFILE.read_text()
        assert "python:3.12-slim" in content, (
            "Dockerfile must use python:3.12-slim base image"
        )

    def test_is_multi_stage(self):
        content = self.DOCKERFILE.read_text()
        from_count = content.lower().count("from ")
        assert from_count >= 2, "Dockerfile must be multi-stage (at least 2 FROM)"

    def test_has_non_root_user(self):
        content = self.DOCKERFILE.read_text()
        assert "USER" in content, "Dockerfile must set a non-root USER"

    def test_runs_uvicorn(self):
        content = self.DOCKERFILE.read_text()
        assert "uvicorn" in content, "Dockerfile CMD must run uvicorn"


# ---------------------------------------------------------------------------
# Dockerfile.dev
# ---------------------------------------------------------------------------


class TestDockerfileDev:
    """Validate backend/Dockerfile.dev for development."""

    DOCKERFILE_DEV = BACKEND_DIR / "Dockerfile.dev"

    def test_dockerfile_dev_exists(self):
        assert self.DOCKERFILE_DEV.exists(), "backend/Dockerfile.dev must exist"

    def test_uses_python_312_slim(self):
        content = self.DOCKERFILE_DEV.read_text()
        assert "python:3.12-slim" in content, (
            "Dockerfile.dev must use python:3.12-slim"
        )

    def test_has_reload_flag(self):
        content = self.DOCKERFILE_DEV.read_text()
        assert "--reload" in content, "Dockerfile.dev must run uvicorn with --reload"


# ---------------------------------------------------------------------------
# backup.sh
# ---------------------------------------------------------------------------


class TestBackupScript:
    """Validate infra/backup.sh is executable and has correct structure."""

    BACKUP_SH = INFRA_DIR / "backup.sh"

    def test_backup_sh_exists(self):
        assert self.BACKUP_SH.exists(), "infra/backup.sh must exist"

    def test_backup_sh_is_executable(self):
        mode = self.BACKUP_SH.stat().st_mode
        assert mode & stat.S_IXUSR, "backup.sh must be executable (chmod +x)"

    def test_uses_pg_dump(self):
        content = self.BACKUP_SH.read_text()
        assert "pg_dump" in content, "backup.sh must use pg_dump"

    def test_has_retention_cleanup(self):
        content = self.BACKUP_SH.read_text()
        assert "14" in content or "mtime" in content, (
            "backup.sh must clean up backups older than 14 days"
        )

    def test_has_shebang(self):
        content = self.BACKUP_SH.read_text()
        assert content.startswith("#!/"), "backup.sh must have a shebang line"


# ---------------------------------------------------------------------------
# requirements.txt
# ---------------------------------------------------------------------------


class TestRequirements:
    """Validate backend/requirements.txt has pinned production dependencies."""

    REQUIREMENTS = BACKEND_DIR / "requirements.txt"

    REQUIRED_PACKAGES = [
        "fastapi",
        "uvicorn",
        "sqlalchemy",
        "asyncpg",
        "alembic",
        "python-jose",
        "passlib",
        "pydantic-settings",
        "python-telegram-bot",
        "apscheduler",
        "httpx",
    ]

    def test_requirements_exists(self):
        assert self.REQUIREMENTS.exists(), "backend/requirements.txt must exist"

    def test_has_required_packages(self):
        content = self.REQUIREMENTS.read_text().lower()
        for pkg in self.REQUIRED_PACKAGES:
            assert pkg in content, f"requirements.txt missing package: {pkg}"

    def test_packages_are_pinned(self):
        content = self.REQUIREMENTS.read_text()
        lines = [
            line.strip()
            for line in content.splitlines()
            if line.strip() and not line.startswith("#")
        ]
        for line in lines:
            assert "==" in line, f"Package must be pinned with ==: {line}"


# ---------------------------------------------------------------------------
# requirements-dev.txt
# ---------------------------------------------------------------------------


class TestRequirementsDev:
    """Validate backend/requirements-dev.txt has dev dependencies."""

    REQUIREMENTS_DEV = BACKEND_DIR / "requirements-dev.txt"

    REQUIRED_PACKAGES = [
        "pytest",
        "pytest-asyncio",
        "httpx",
        "coverage",
        "pyyaml",
    ]

    def test_requirements_dev_exists(self):
        assert self.REQUIREMENTS_DEV.exists(), (
            "backend/requirements-dev.txt must exist"
        )

    def test_has_required_dev_packages(self):
        content = self.REQUIREMENTS_DEV.read_text().lower()
        for pkg in self.REQUIRED_PACKAGES:
            assert pkg in content, f"requirements-dev.txt missing package: {pkg}"


# ---------------------------------------------------------------------------
# Python package structure
# ---------------------------------------------------------------------------


class TestPackageStructure:
    """Validate Python package init files exist."""

    def test_app_init_exists(self):
        init = BACKEND_DIR / "app" / "__init__.py"
        assert init.exists(), "backend/app/__init__.py must exist"

    def test_core_init_exists(self):
        init = BACKEND_DIR / "app" / "core" / "__init__.py"
        assert init.exists(), "backend/app/core/__init__.py must exist"

    def test_main_py_exists(self):
        main = BACKEND_DIR / "app" / "main.py"
        assert main.exists(), "backend/app/main.py must exist"

    def test_main_has_health_endpoint(self):
        content = (BACKEND_DIR / "app" / "main.py").read_text()
        assert "/health" in content, "main.py must have a /health endpoint"
        assert "/api/v1/health" in content, (
            "main.py must have a /api/v1/health endpoint"
        )

    def test_bot_main_exists(self):
        bot = BACKEND_DIR / "app" / "bot_main.py"
        assert bot.exists(), "backend/app/bot_main.py must exist"
