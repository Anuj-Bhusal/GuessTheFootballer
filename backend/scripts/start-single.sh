#!/bin/sh
# Start script for single-service hosts (Render's free plan): apply migrations, then serve the
# API with the background jobs running inside it (set RUN_WORKER_IN_API=true).
# The Docker Compose stacks do not use this: they run migrations and the worker as services.
set -e
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers "${WEB_CONCURRENCY:-1}" \
  --proxy-headers --forwarded-allow-ips='*' --no-server-header --no-access-log
