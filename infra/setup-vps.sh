#!/usr/bin/env bash
set -euo pipefail

# --------------------------------------------------------------------------
# One-time VPS setup for Cuadralo
#
# Tested on Ubuntu 22.04 / Debian 12.  Run as root.
# Targets: Contabo VPS, 1-2 GB RAM, ~4 EUR/month.
# --------------------------------------------------------------------------

if [ "$(id -u)" -ne 0 ]; then
    echo "ERROR: run this script as root (or with sudo)."
    exit 1
fi

echo "==> Updating system packages..."
apt-get update -qq
apt-get upgrade -y -qq

echo "==> Installing required packages..."
apt-get install -y -qq \
    ca-certificates curl gnupg lsb-release \
    ufw fail2ban unattended-upgrades apt-listchanges

# ---------- Docker ----------
echo "==> Installing Docker..."
if ! command -v docker &>/dev/null; then
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/$(. /etc/os-release && echo "$ID")/gpg \
        | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg

    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
      https://download.docker.com/linux/$(. /etc/os-release && echo "$ID") \
      $(lsb_release -cs) stable" \
      > /etc/apt/sources.list.d/docker.list

    apt-get update -qq
    apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin
else
    echo "    Docker already installed."
fi

# ---------- App user ----------
echo "==> Creating app user..."
if ! id cuadralo &>/dev/null; then
    useradd -m -s /bin/bash -G docker cuadralo
    echo "    User 'cuadralo' created and added to docker group."
else
    usermod -aG docker cuadralo 2>/dev/null || true
    echo "    User 'cuadralo' already exists."
fi

# ---------- UFW firewall ----------
echo "==> Configuring firewall..."
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp   comment "SSH"
ufw allow 80/tcp   comment "HTTP"
ufw allow 443/tcp  comment "HTTPS"
ufw --force enable
echo "    UFW enabled (SSH, HTTP, HTTPS)."

# ---------- Swap (2 GB) ----------
echo "==> Setting up swap..."
if [ ! -f /swapfile ]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
    # Tune swappiness for low-RAM VPS
    sysctl vm.swappiness=10
    echo 'vm.swappiness=10' >> /etc/sysctl.conf
    echo "    2 GB swap created."
else
    echo "    Swap already exists."
fi

# ---------- Unattended upgrades ----------
echo "==> Configuring unattended-upgrades..."
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
EOF
echo "    Unattended security upgrades enabled."

# ---------- fail2ban ----------
echo "==> Configuring fail2ban..."
systemctl enable fail2ban
systemctl start fail2ban

# ---------- Backup directory ----------
mkdir -p /opt/backups
chown cuadralo:cuadralo /opt/backups

echo ""
echo "============================================"
echo "  VPS setup complete."
echo "============================================"
echo ""
echo "Next steps:"
echo "  1. su - cuadralo"
echo "  2. git clone <repo> ~/cuadralo"
echo "  3. cd ~/cuadralo"
echo "  4. cp .env.example .env && nano .env"
echo "  5. cd infra && ./ssl-init.sh"
echo "  6. ./deploy.sh --seed"
echo ""
