#!/bin/bash
# User data da EC2 da API: roda uma vez, no primeiro boot (log em /var/log/cloud-init-output.log).
# Instala Docker, Docker Compose, git e o cliente do PostgreSQL (para aplicar o schema no RDS).
set -e
dnf install -y docker git
dnf install -y postgresql16 || dnf install -y postgresql15
systemctl enable --now docker
usermod -aG docker ec2-user
mkdir -p /usr/local/lib/docker/cli-plugins
curl -fsSL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m)" \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
