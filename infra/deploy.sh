#!/usr/bin/env bash
set -euo pipefail

# --------------------------------------------------------------------------
# Cuadralo deployment script for VPS
#
# Usage:
#   ./deploy.sh           # deploy without seeding
#   ./deploy.sh --seed    # deploy and run pilot seed script
# --------------------------------------------------------------------------

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
COMPOSE_FILE="${SCRIPT_DIR}/docker-compose.prod.yml"
SEED=false

for arg in "$@"; do
    case "$arg" in
        --seed) SEED=true ;;
        *) echo "Unknown flag: $arg"; exit 1 ;;
    esac
done

echo "==> Pulling latest code..."
cd "$PROJECT_DIR"
git pull --ff-only origin main

echo "==> Building images..."
docker compose -f "$COMPOSE_FILE" build

echo "==> Running database migrations..."
docker compose -f "$COMPOSE_FILE" run --rm api \
    alembic -c alembic.ini upgrade head

if [ "$SEED" = true ]; then
    echo "==> Seeding pilot data..."
    docker compose -f "$COMPOSE_FILE" run --rm api \
        python -m backend.scripts.seed_pilot
fi

echo "==> Restarting services..."
docker compose -f "$COMPOSE_FILE" up -d

echo "==> Waiting for API to become healthy..."
for i in $(seq 1 30); do
    if docker compose -f "$COMPOSE_FILE" exec -T nginx \
        wget -qO- http://api:8000/api/v1/health > /dev/null 2>&1; then
        echo "    API is healthy."
        break
    fi
    if [ "$i" -eq 30 ]; then
        echo "    WARNING: API did not become healthy within 30 seconds."
        echo "    Check logs: docker compose -f $COMPOSE_FILE logs api"
        exit 1
    fi
    sleep 1
done

# ---------- Setup backup cron if not present ----------
CRON_CMD="0 3 * * * cd ${SCRIPT_DIR} && docker compose -f docker-compose.prod.yml exec -T db sh -c 'PGPASSWORD=\$POSTGRES_PASSWORD pg_dump -U \$POSTGRES_USER -d \$POSTGRES_DB' | gzip > /opt/backups/cuadralo_\$(date +\\%Y\\%m\\%dT\\%H\\%M\\%SZ).sql.gz"

if ! crontab -l 2>/dev/null | grep -qF "cuadralo_"; then
    echo "==> Installing backup cron job..."
    mkdir -p /opt/backups
    (crontab -l 2>/dev/null; echo "$CRON_CMD") | crontab -
    echo "    Backup cron installed (daily at 03:00 UTC)."
else
    echo "==> Backup cron already configured."
fi

echo "==> Deployment complete."
