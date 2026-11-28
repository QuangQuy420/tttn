#!/usr/bin/env bash
# Prepares the running docker compose stack for the E2E run:
#   1. waits for the gateway and the web
#   2. seeds the catalog (safe to run again)
#   3. builds the fake-camera video from fixtures/face.png (needs ffmpeg)
set -euo pipefail

cd "$(dirname "$0")/../.."
API_URL="${E2E_API_URL:-http://localhost:8080}"
BASE_URL="${E2E_BASE_URL:-http://localhost:3000}"

wait_for() {
  local name="$1" url="$2"
  for _ in $(seq 1 90); do
    if curl -fsS -o /dev/null -m 5 "$url"; then
      echo "ok: $name"
      return 0
    fi
    sleep 2
  done
  echo "error: $name did not answer at $url" >&2
  return 1
}

wait_for "api-gateway" "$API_URL/health"
wait_for "web" "$BASE_URL/api/health"

docker compose -f infra/docker-compose.yml exec -T product-service node dist/seed.js

Y4M="e2e/fixtures/face.y4m"
if [ ! -f "$Y4M" ]; then
  # 640x480, 5 s, the face scaled to the frame height and padded (never stretched).
  ffmpeg -hide_banner -loglevel error -y -loop 1 -i e2e/fixtures/face.png -t 5 -r 15 \
    -vf "scale=-2:480,pad=640:480:(ow-iw)/2:0:color=gray" -pix_fmt yuv420p "$Y4M"
  echo "ok: built $Y4M"
fi
