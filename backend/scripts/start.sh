#!/bin/sh
# Combined entrypoint for free-tier hosts that only grant one always-on
# process slot (e.g. a single Render free web service). Runs the Celery
# worker and beat scheduler as background processes alongside the API
# so no separate (paid) worker/beat service is required.
set -e

alembic upgrade head

celery -A app.core.celery_app:celery_app worker --loglevel=info &
celery -A app.core.celery_app:celery_app beat --loglevel=info &

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
