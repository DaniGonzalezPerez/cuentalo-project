#!/usr/bin/env bash
set -euo pipefail

# --------------------------------------------------------------------------
# Initial SSL certificate setup via Let's Encrypt (certbot standalone).
#
# After the first certificate is obtained, nginx takes over and the
# certbot service in docker-compose.prod.yml handles renewals via webroot.
#
# Required env vars:
#   DOMAIN         - e.g. cuadralo.example.com
#   CERTBOT_EMAIL  - e.g. admin@example.com
#
# These can also be read from the project .env file.
# --------------------------------------------------------------------------

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
ENV_FILE="${PROJECT_DIR}/.env"

# Source .env if present
if [ -f "$ENV_FILE" ]; then
    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a
fi

: "${DOMAIN:?ERROR: set DOMAIN in .env or environment}"
: "${CERTBOT_EMAIL:?ERROR: set CERTBOT_EMAIL in .env or environment}"

CERT_PATH="/etc/letsencrypt/live/${DOMAIN}/fullchain.pem"

if [ -f "$CERT_PATH" ]; then
    echo "Certificate already exists at ${CERT_PATH}."
    echo "Skipping initial issuance. Renewal is handled by the certbot container."
    exit 0
fi

echo "==> Stopping nginx if running (port 80 must be free)..."
docker compose -f "${SCRIPT_DIR}/docker-compose.prod.yml" stop nginx 2>/dev/null || true

echo "==> Requesting certificate for ${DOMAIN}..."
docker run --rm \
    -v certbot_conf:/etc/letsencrypt \
    -v certbot_www:/var/www/certbot \
    -p 80:80 \
    certbot/certbot:latest \
    certonly \
        --standalone \
        --non-interactive \
        --agree-tos \
        --email "${CERTBOT_EMAIL}" \
        -d "${DOMAIN}"

echo "==> Certificate obtained. Starting services..."
docker compose -f "${SCRIPT_DIR}/docker-compose.prod.yml" up -d

echo "==> SSL setup complete for ${DOMAIN}."
echo "    Automatic renewal runs inside the certbot container every 12 h."
