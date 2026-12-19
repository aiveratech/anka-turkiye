#!/bin/sh
set -eu

: "${DATABASE_URL:?DATABASE_URL is required}"

for migration in /app/database/migrations/*.sql; do
  [ -f "$migration" ] || continue
  echo "Applying $(basename "$migration")"
  psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f "$migration"
done

exec uvicorn anka_api.app:app --host 0.0.0.0 --port "${PORT:-10000}"
