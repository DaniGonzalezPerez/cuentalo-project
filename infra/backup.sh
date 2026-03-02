#!/usr/bin/env bash
set -euo pipefail

# PostgreSQL backup script for Cuadralo
# Usage: ./backup.sh
# Designed to run via cron inside or outside the db container.

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS=14
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_FILE="${BACKUP_DIR}/cuadralo_${TIMESTAMP}.sql.gz"

# Ensure backup directory exists
mkdir -p "${BACKUP_DIR}"

echo "[${TIMESTAMP}] Starting PostgreSQL backup..."

pg_dump \
    -h "${PGHOST:-db}" \
    -U "${POSTGRES_USER:-cuadralo}" \
    -d "${POSTGRES_DB:-cuadralo}" \
    --no-password \
    --format=custom \
    | gzip > "${BACKUP_FILE}"

echo "[${TIMESTAMP}] Backup saved to ${BACKUP_FILE}"

# Delete backups older than 14 days
find "${BACKUP_DIR}" -name "cuadralo_*.sql.gz" -type f -mtime +14 -delete

echo "[${TIMESTAMP}] Cleaned up backups older than ${RETENTION_DAYS} days"
