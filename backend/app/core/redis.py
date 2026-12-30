import redis

from app.core.config import get_settings

_redis_client: redis.Redis | None = None


def get_redis_client() -> redis.Redis:
    """Return a singleton Redis client configured from REDIS_URL."""
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True, socket_timeout=2)
    return _redis_client


def check_redis_health() -> bool:
    """Verify Redis connectivity via PING."""
    try:
        return bool(get_redis_client().ping())
    except Exception:
        return False
