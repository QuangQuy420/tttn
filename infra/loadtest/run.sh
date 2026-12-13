#!/usr/bin/env bash
# Runs the k6 load tests against the local docker compose stack and writes one JSON summary
# per step to infra/loadtest/results-local/ (git-ignored), plus results-local/summary.txt (one
# line per step). The committed infra/loadtest/results/ is left untouched.
#
#   infra/loadtest/run.sh            # recommendations: 1/10/25/50 VUs, face analysis: 1/5/10 VUs
#   DURATION=60s infra/loadtest/run.sh
#   MODE=cold infra/loadtest/run.sh  # recommendations only (default 10 VUs), cold catalog cache:
#                                    # before each level the Redis key rec:catalog:v1 is deleted and
#                                    # recommendation-service restarted; writes *-cold.json and
#                                    # appends to summary.txt instead of overwriting it
#
# Needs: docker, curl, jq, the stack up (docker compose up -d in infra/) and the catalog seeded.
# The gateway is restarted with the rate limits lifted, and restored at the end.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
INFRA="$(dirname "$HERE")"
REPO="$(dirname "$INFRA")"
API="${K6_API_URL:-http://localhost:8080}"
DURATION="${DURATION:-30s}"
MODE="${MODE:-warm}"
# results/ holds the committed 2026-11-28 run used in the test report and is never written here.
# New runs go to results-local/ (git-ignored); each run overwrites the files of the one before.
OUT="$HERE/results-local"
mkdir -p "$OUT"

case "$MODE" in
  warm)
    # `-` not `:-`: an empty list (FACE_VUS="") skips that loop instead of using the default.
    REC_VUS="${REC_VUS-1 10 25 50}"
    FACE_VUS="${FACE_VUS-1 5 10}"
    SUFFIX=""
    : > "$OUT/summary.txt"
    ;;
  cold)
    REC_VUS="${REC_VUS:-10}"
    FACE_VUS=""
    SUFFIX="-cold"
    ;;
  *) echo "error: MODE must be warm or cold" >&2; exit 1 ;;
esac

compose() { docker compose -f "$INFRA/docker-compose.yml" "$@"; }

restore() {
  echo "== restoring the normal gateway rate limits"
  compose up -d --wait api-gateway >/dev/null 2>&1 || true
  if [ -n "$(compose exec -T api-gateway printenv DOWNSTREAM_TIMEOUT_MS 2>/dev/null)" ]; then
    echo "WARNING: api-gateway still has DOWNSTREAM_TIMEOUT_MS set (overlay not removed?)." \
      "Run: docker compose up -d api-gateway (in infra/)" >&2
  fi
}
trap restore EXIT

echo "== lifting the gateway rate limits (loadtest overlay)"
compose -f "$HERE/docker-compose.loadtest.yml" up -d --wait api-gateway >/dev/null

echo "== creating a test user"
STAMP="$(date +%s)"
USERNAME="k6u${STAMP}"
PASSWORD="Matkhau123"
curl -fsS -o /dev/null -X POST "$API/api/auth/register" -H 'Content-Type: application/json' \
  -d "{\"username\":\"$USERNAME\",\"email\":\"k6+${STAMP}@example.com\",\"password\":\"$PASSWORD\",\"fullName\":\"Tai Thu\"}"
TOKEN="$(curl -fsS -X POST "$API/api/auth/login" -H 'Content-Type: application/json' \
  -d "{\"identifier\":\"$USERNAME\",\"password\":\"$PASSWORD\"}" | jq -r '.data.accessToken // .data.token')"
[ -n "$TOKEN" ] && [ "$TOKEN" != "null" ] || { echo "error: login returned no token" >&2; exit 1; }

k6() {
  docker run --rm --network host --user "$(id -u):$(id -g)" \
    -v "$HERE:/scripts:ro" -v "$REPO/e2e/fixtures:/fixtures:ro" -v "$OUT:/out" \
    -e K6_API_URL="$API" -e K6_TOKEN="$TOKEN" -e DURATION="$DURATION" "$@"
}

# k6 exits 99 when a threshold fails: that is a result, so the run goes on, but the exit code
# is logged next to the numbers.
run_step() {
  local label="$1"
  shift
  printf '%s: ' "$label" >> "$OUT/summary.txt"
  if k6 "$@" | tee -a "$OUT/summary.txt"; then
    return 0
  else
    local code=$?
    echo "   ($label: k6 exit $code — 99 = a threshold failed)" | tee -a "$OUT/summary.txt"
  fi
}

cold_cache() {
  echo "== cold cache: deleting rec:catalog:v1 and restarting recommendation-service"
  compose exec -T redis redis-cli DEL rec:catalog:v1 >/dev/null
  compose restart recommendation-service >/dev/null 2>&1
  compose up -d --wait recommendation-service >/dev/null 2>&1
}

for vus in $REC_VUS; do
  [ "$MODE" = cold ] && cold_cache
  echo "== recommendations, $vus VUs, $DURATION ($MODE)"
  run_step "recommendations-${vus}vu${SUFFIX}" -e VUS="$vus" \
    -e SUMMARY_OUT="/out/recommendations-${vus}vu${SUFFIX}.json" \
    grafana/k6 run --quiet /scripts/recommendations.k6.js
done

for vus in $FACE_VUS; do
  echo "== face analysis, $vus VUs, $DURATION"
  run_step "face-analysis-${vus}vu" -e VUS="$vus" -e K6_FACE=/fixtures/face.png \
    -e SUMMARY_OUT="/out/face-analysis-${vus}vu.json" \
    grafana/k6 run --quiet /scripts/face-analysis.k6.js
done

echo "== done: $OUT/summary.txt"
