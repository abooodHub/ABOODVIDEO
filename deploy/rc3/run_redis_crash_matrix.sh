#!/usr/bin/env bash
set -euo pipefail
cd /mnt/c/ABOODVIDEO-V2

docker cp /mnt/c/ABOODVIDEO-V2/deploy/rc3/redis_restore_probe.py abv2_backend:/tmp/redis_restore_probe.py
for spec in "immediate 0" "short 0.25" "delayed 1.5"; do
  read -r case_name delay <<< "$spec"
  echo "== RDB restore case: $case_name (delay=${delay}s) =="
  docker exec -e PYTHONPATH=/app -w /app abv2_backend python /tmp/redis_restore_probe.py seed "$case_name"
  docker exec abv2_redis redis-cli SAVE
  docker exec -e PYTHONPATH=/app -w /app abv2_backend python /tmp/redis_restore_probe.py cancel "$case_name"
  sleep "$delay"
  docker kill -s KILL abv2_redis >/dev/null
  docker start abv2_redis >/dev/null
  for attempt in $(seq 1 30); do
    if docker exec abv2_redis redis-cli ping >/dev/null 2>&1; then break; fi
    sleep 0.2
  done
  docker exec -e PYTHONPATH=/app -w /app abv2_backend python /tmp/redis_restore_probe.py check "$case_name"
  docker exec -e PYTHONPATH=/app -w /app abv2_backend python /tmp/redis_restore_probe.py cleanup "$case_name"
done
