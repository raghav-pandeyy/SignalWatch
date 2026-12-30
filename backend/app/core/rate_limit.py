import logging

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from app.core.logging import correlation_id_ctx
from app.core.redis import get_redis_client

logger = logging.getLogger(__name__)


def check_rate_limit(client_ip: str, bucket: str, limit: int, window_seconds: int = 60) -> bool:
    """Return True if request is within rate limit, False if exceeded."""
    try:
        client = get_redis_client()
        key = f"rl:{bucket}:{client_ip}"
        count = client.incr(key)
        if count == 1:
            client.expire(key, window_seconds)
        return int(count) <= limit
    except Exception:
        # Fail-open if Redis is temporarily unavailable so health/API stays reachable
        logger.warning("Rate limiter Redis check failed; failing open.")
        return True


async def rate_limit_middleware(request: Request, call_next) -> Response:
    path = request.url.path
    if path.endswith("/health"):
        return await call_next(request)

    client_ip = request.client.host if request.client else "unknown"
    is_auth = "/auth/" in path
    bucket = "auth" if is_auth else "api"
    limit = 30 if is_auth else 240

    if not check_rate_limit(client_ip, bucket, limit):
        return JSONResponse(
            status_code=429,
            content={
                "error": {
                    "code": "RATE_LIMIT_EXCEEDED",
                    "message": "Too many requests. Please try again shortly.",
                    "correlation_id": correlation_id_ctx.get(),
                }
            },
        )
    return await call_next(request)
