#!/bin/sh
# Combined entrypoint for free-tier hosts that only grant one always-on
# process slot (e.g. a single Render free web service). Runs the Celery
# worker and beat scheduler as background processes alongside the API
# so no separate (paid) worker/beat service is required.
set -e

alembic upgrade head

# --pool=solo avoids the default prefork pool, which forks 8 extra
# full Python processes (each re-importing numpy/scikit-learn) and
# reliably OOMs a 512MB free-tier container.
celery -A app.core.celery_app:celery_app worker --loglevel=info --pool=solo --without-heartbeat --without-gossip --without-mingle &
celery -A app.core.celery_app:celery_app beat --loglevel=info &

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
