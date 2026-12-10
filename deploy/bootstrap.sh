#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu Lightsail instance. Run it as the default user:
#   ssh ubuntu@<instance-ip> 'bash -s' < deploy/bootstrap.sh
# Also open ports 80 and 443 in the instance's Networking tab in the Lightsail console.
set -euo pipefail

APP_DIR=/opt/marko_api

if ! command -v docker >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y ca-certificates curl
    sudo install -m 0755 -d /etc/apt/keyrings
    sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    sudo chmod a+r /etc/apt/keyrings/docker.asc
    # shellcheck source=/dev/null
    codename=$(. /etc/os-release && echo "$VERSION_CODENAME")
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $codename stable" \
        | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
    sudo apt-get update
    sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi

sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

sudo install -d -o "$USER" -g "$USER" "$APP_DIR"
[ -f "$APP_DIR/.env" ] || install -m 600 /dev/null "$APP_DIR/.env"

echo "Done. Log out and back in so the docker group applies, then edit $APP_DIR/.env."
