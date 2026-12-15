#!/usr/bin/env bash
set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL is required}"
: "${MIGRATION_DATABASE_URL:?MIGRATION_DATABASE_URL is required}"
DATABASE_URL="$MIGRATION_DATABASE_URL" /app/.venv/bin/python manage.py migrate --noinput

/app/.venv/bin/python manage.py collectstatic --noinput

exec /app/.venv/bin/gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-10000}" \
  --workers 1 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
