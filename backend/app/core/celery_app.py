import ssl

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "signalwatch",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

# Managed Redis providers (e.g. Upstash) expose TLS-only endpoints via rediss://,
# which kombu's redis transport requires an explicit SSL context for.
_uses_tls_redis = settings.REDIS_URL.startswith("rediss://")

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=120,
    task_time_limit=150,
    broker_use_ssl={"ssl_cert_reqs": ssl.CERT_NONE} if _uses_tls_redis else None,
    redis_backend_use_ssl={"ssl_cert_reqs": ssl.CERT_NONE} if _uses_tls_redis else None,
    beat_schedule={
        "dispatch-due-datasets-every-minute": {
            "task": "app.workers.tasks.dispatch_due_datasets",
            "schedule": 60.0,
        }
    },
)
