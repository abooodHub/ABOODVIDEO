#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:?pass a persistent local backup directory}"
REMOTE_HOST="${ABV2_PROD_SSH_HOST:?Set ABV2_PROD_SSH_HOST explicitly}"
SSH_KEY="${ABV2_PROD_SSH_KEY:-$HOME/.ssh/id_ed25519}"
REMOTE_ROOT="${ABV2_PROD_REMOTE_ROOT:?Set ABV2_PROD_REMOTE_ROOT explicitly}"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR" 2>/dev/null || true

ssh -o BatchMode=yes -o ConnectTimeout=8 -i "$SSH_KEY" "$REMOTE_HOST" \
  "docker exec abv2_postgres sh -lc 'exec pg_dump -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -Fc'" \
  > "$BACKUP_DIR/production-postgres.dump"

ssh -o BatchMode=yes -o ConnectTimeout=8 -i "$SSH_KEY" "$REMOTE_HOST" \
  "tar -C '$REMOTE_ROOT' -czf - .env docker-compose.yml compose.v2-lan.yml nginx deploy/postgres deploy/redis" \
  > "$BACKUP_DIR/production-private-config.tar.gz"

(
  cd "$BACKUP_DIR"
  sha256sum production-postgres.dump production-private-config.tar.gz > SHA256SUMS.txt
  sha256sum -c SHA256SUMS.txt
  ls -lh production-postgres.dump production-private-config.tar.gz SHA256SUMS.txt
)
