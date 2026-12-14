#!/usr/bin/env bash
set -euo pipefail

REMOTE_HOST="${ABV2_PROD_SSH_HOST:?Set ABV2_PROD_SSH_HOST explicitly}"
SSH_KEY="${ABV2_PROD_SSH_KEY:-$HOME/.ssh/id_ed25519}"
REMOTE_ROOT="${ABV2_PROD_REMOTE_ROOT:?Set ABV2_PROD_REMOTE_ROOT explicitly}"
printf -v REMOTE_ROOT_SHELL '%q' "$REMOTE_ROOT"

ssh -o BatchMode=yes -o ConnectTimeout=8 -i "$SSH_KEY" "$REMOTE_HOST" "ABV2_PROD_REMOTE_ROOT=$REMOTE_ROOT_SHELL bash -s" <<'REMOTE'
set -u
printf '== host ==\n'
hostname
date -u
printf '\n== capacity ==\n'
df -hT / /var/lib/docker
docker system df
printf '\n== services ==\n'
docker ps
docker stats --no-stream
printf '\n== network and volumes ==\n'
docker network inspect abv2_net --format '{{json .IPAM.Config}}'
docker volume inspect abv2_storage abv2_postgres_data abv2_redis_data --format '{{.Name}} {{.Mountpoint}}'
printf '\n== HTTP listeners ==\n'
ss -lnt
printf '\n== local health ==\n'
curl -fsS --max-time 5 http://127.0.0.1/health || true
printf '\n'
curl -fsS --max-time 5 http://127.0.0.1/readiness || true
printf '\n== database revision ==\n'
docker exec abv2_postgres sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "select version_num from alembic_version"'
printf '\n== database size, connections, and active jobs ==\n'
docker exec -i abv2_postgres sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
SELECT pg_size_pretty(pg_database_size(current_database())) AS database_size,
       (SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()) AS connections,
       (SELECT setting::int FROM pg_settings WHERE name = 'max_connections') AS max_connections;
SELECT status, count(*) FROM transcode_jobs GROUP BY status ORDER BY status;
SELECT status, count(*) FROM upload_sessions GROUP BY status ORDER BY status;
SELECT 'users', count(*) FROM users
UNION ALL SELECT 'videos', count(*) FROM videos
UNION ALL SELECT 'renditions', count(*) FROM video_renditions
UNION ALL SELECT 'subtitles', count(*) FROM video_subtitles
UNION ALL SELECT 'font_assets', count(*) FROM video_font_assets
UNION ALL SELECT 'playback_sessions', count(*) FROM playback_sessions
ORDER BY 1;
SQL
printf '\n== Redis queue keys ==\n'
docker exec abv2_redis redis-cli -n 0 --scan --pattern 'rq:queue:*'
printf '\n== current public address ==\n'
curl -fsS --max-time 5 https://api.ipify.org || true
printf '\n'
printf '\n== production config paths/permissions only ==\n'
for f in "$ABV2_PROD_REMOTE_ROOT/.env" "$ABV2_PROD_REMOTE_ROOT/docker-compose.yml" "$ABV2_PROD_REMOTE_ROOT/compose.v2-lan.yml" "$ABV2_PROD_REMOTE_ROOT/nginx/nginx.conf" "$ABV2_PROD_REMOTE_ROOT/nginx/conf.d/default.conf"; do
  if [ -e "$f" ]; then stat -c '%a %U:%G %s %n' "$f"; fi
done
REMOTE
