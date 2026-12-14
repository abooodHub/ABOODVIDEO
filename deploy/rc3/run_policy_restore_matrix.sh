#!/usr/bin/env bash
set -euo pipefail
cd /mnt/c/ABOODVIDEO-V2
docker cp /mnt/c/ABOODVIDEO-V2/deploy/rc3/redis_restore_probe.py abv2_backend:/tmp/redis_restore_probe.py
restart_redis() {
  docker kill -s KILL abv2_redis >/dev/null
  docker start abv2_redis >/dev/null
  for attempt in $(seq 1 30); do
    if docker exec abv2_redis redis-cli ping >/dev/null 2>&1; then return 0; fi
    sleep 0.2
  done
  echo "Redis failed to recover" >&2
  return 1
}
run_case() {
  case_name="$1"
  mutation="$2"
  check="$3"
  echo "== restored-RDB policy test: $case_name =="
  docker exec -e PYTHONPATH=/app -w /app abv2_backend python /tmp/redis_restore_probe.py seed "$case_name"
  docker exec abv2_redis redis-cli SAVE
  docker exec -e PYTHONPATH=/app -w /app abv2_backend python /tmp/redis_restore_probe.py "$mutation" "$case_name"
  restart_redis
  docker exec -e PYTHONPATH=/app -w /app abv2_backend python /tmp/redis_restore_probe.py "$check" "$case_name"
  docker exec -e PYTHONPATH=/app -w /app abv2_backend python /tmp/redis_restore_probe.py cleanup "$case_name"
}
run_case plan-edit plan-edit check
run_case private private private
run_case revoked-session revoke-db revoked-check
