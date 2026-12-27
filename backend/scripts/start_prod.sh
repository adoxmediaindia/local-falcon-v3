#!/bin/sh
set -eu

# Safe, idempotent production entrypoint for LOCAL FALCON V3.
# Never prints DATABASE_URL, DIRECT_DATABASE_URL, or any secret values.
# Automatically runs additive `alembic upgrade head` when AUTO_MIGRATE=true
# or inside Render (which automatically injects RENDER=true).

SHOULD_MIGRATE="false"
if [ "${AUTO_MIGRATE:-}" = "true" ] || [ "${RENDER:-}" = "true" ]; then
  if [ "${AUTO_MIGRATE:-}" != "false" ]; then
    SHOULD_MIGRATE="true"
  fi
fi

if [ "$SHOULD_MIGRATE" = "true" ]; then
  if [ -n "${DIRECT_DATABASE_URL:-}" ]; then
    echo "Running idempotent Alembic migrations via DIRECT_DATABASE_URL..."
  else
    echo "Running idempotent Alembic migrations via DATABASE_URL..."
  fi
  alembic upgrade head
  echo "Alembic migrations complete. Current revision:"
  alembic current
else
  echo "Skipping automatic migrations (set AUTO_MIGRATE=true to enable)."
fi

WORKERS="${UVICORN_WORKERS:-1}"
BIND_PORT="${PORT:-8000}"

echo "Starting Uvicorn (workers=${WORKERS}, port=${BIND_PORT})..."
exec uvicorn main:app --host 0.0.0.0 --port "${BIND_PORT}" --workers "${WORKERS}"
