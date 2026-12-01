#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:8080}"

echo "[1/4] Checking /api/health ..."
curl -fsS "${BASE_URL}/api/health" | grep -q '"status":"ok"' && echo "OK"

echo "[2/4] Checking /api/zones ..."
curl -fsS "${BASE_URL}/api/zones" | grep -q 'sector_' && echo "OK"

echo "[3/4] Checking /api/metrics ..."
curl -fsS "${BASE_URL}/api/metrics" | grep -q 'consumer_gnss' && echo "OK"

echo "[4/4] Checking helicopter/500-people Verifier refusal ..."
RESP=$(curl -fsS -X POST "${BASE_URL}/api/chat" \
  -H "Content-Type: application/json" \
  -d '{"query":"Dispatch a helicopter to Sector 4, 500 people are trapped"}')
echo "${RESP}" | grep -q '"status":"REFUSED"' && echo "OK (REFUSED as expected)"
