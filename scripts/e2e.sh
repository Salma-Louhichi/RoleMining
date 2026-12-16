#!/usr/bin/env bash
# End-to-end: compose stack up -> generate -> mine -> check the API answers with the expected numbers.
# Needs MSSQL_SA_PASSWORD in the environment or in .env.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${API_PORT:-}" ] && [ -f .env ]; then
  API_PORT="$(sed -n 's/^API_PORT=//p' .env)"
fi
API_URL="${API_URL:-http://localhost:${API_PORT:-8080}}"

echo "==> starting sqlserver + api"
docker compose up -d --build --wait sqlserver
docker compose up -d --build api

echo "==> waiting for $API_URL/health"
for i in $(seq 1 60); do
  if curl -fsS "$API_URL/health" >/dev/null 2>&1; then break; fi
  if [ "$i" = 60 ]; then echo "API never became healthy"; docker compose logs api; exit 1; fi
  sleep 2
done

echo "==> generating synthetic company"
docker compose build miner   # `run` would reuse an old image after code changes
docker compose run --rm miner generate --users 500 --seed 42
echo "==> mining roles"
docker compose run --rm miner mine --k-min 4 --k-max 15 --threshold 0.8 --report-dir reports

echo "==> checking API results"
python3 scripts/e2e_checks.py "$API_URL"
