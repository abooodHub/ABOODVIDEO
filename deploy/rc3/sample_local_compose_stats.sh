#!/usr/bin/env bash
set -euo pipefail
output="${1:?pass an output CSV path}"
for _ in $(seq 1 1000); do
  stamp=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}}' \
    abv2_postgres abv2_backend abv2_nginx abv2_redis |
    while IFS= read -r line; do printf '%s,%s\n' "$stamp" "$line"; done >> "$output"
  sleep 0.5
done
