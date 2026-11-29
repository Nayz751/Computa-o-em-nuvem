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
# buildx atual: o Compose recente exige buildx >= 0.17 e o pacote do Amazon Linux traz um antigo
ARCH=$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/')
BUILDX=$(curl -fsSL https://api.github.com/repos/docker/buildx/releases/latest | grep -oP '"tag_name": "\K[^"]+')
curl -fsSL "https://github.com/docker/buildx/releases/download/${BUILDX}/buildx-${BUILDX}.linux-${ARCH}" \
  -o /usr/local/lib/docker/cli-plugins/docker-buildx
chmod +x /usr/local/lib/docker/cli-plugins/docker-buildx

# 1 GB de swap: a t3.micro tem 1 GB de RAM e o build do front (npm ci + vite) pode precisar de folga
if [ ! -f /swapfile ]; then
  dd if=/dev/zero of=/swapfile bs=1M count=1024 && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
