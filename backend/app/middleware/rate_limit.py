import logging
import time
from typing import Optional
import uuid

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
import redis
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RedisSlidingWindowRateLimiter:
    """
    Redis-backed atomic sliding-window rate limiter using Sorted Sets (ZSET).
    Supports horizontal scaling across multiple FastAPI workers.
    """

    def __init__(
        self,
        redis_client: redis.Redis,
        max_requests: int,
        window_seconds: int = 60,
        key_prefix: str = "smartlearn:rl:ai:",
    ) -> None:
        self.redis = redis_client
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.key_prefix = key_prefix

    def check(self, subject_key: str) -> None:
        now_ms = int(time.time() * 1000)
        window_ms = self.window_seconds * 1000
        cutoff_ms = now_ms - window_ms
        redis_key = f"{self.key_prefix}{subject_key}"
        member = f"{now_ms}:{uuid.uuid4().hex}"

        pipe = self.redis.pipeline(transaction=True)
        pipe.zremrangebyscore(redis_key, 0, cutoff_ms)
        pipe.zcard(redis_key)
        pipe.zadd(redis_key, {member: now_ms})
        pipe.pexpire(redis_key, window_ms + 1000)
        results = pipe.execute()

        current_count = int(results[1])
        if current_count >= self.max_requests:
            self.redis.zrem(redis_key, member)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"AI rate limit exceeded ({self.max_requests} requests per "
                    f"{self.window_seconds}s). Please wait a moment and try again."
                ),
            )


_redis_client: Optional[redis.Redis] = None
_redis_custom_override: bool = False
_redis_retry_after: float = 0.0


def set_redis_client(client: Optional[redis.Redis]) -> None:
    """Override the module Redis client (useful for unit/integration testing)."""
    global _redis_client, _redis_custom_override, _redis_retry_after
    _redis_client = client
    _redis_custom_override = client is not None
    _redis_retry_after = 0.0


def get_redis_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=0.35,
            socket_timeout=0.5,
        )
    return _redis_client


def check_redis_health() -> bool:
    global _redis_retry_after
    if not _redis_custom_override and time.monotonic() < _redis_retry_after:
        return False
    try:
        ok = bool(get_redis_client().ping())
        _redis_retry_after = 0.0
        return ok
    except Exception:
        _redis_retry_after = time.monotonic() + 30.0
        return False


def enforce_ai_rate_limit(uid: str) -> None:
    """Enforce per-student Redis-backed rate limiting on Gemini AI & PDF intelligence endpoints."""
    global _redis_retry_after
    settings = get_settings()

    if settings.RATE_LIMIT_FAIL_OPEN and not _redis_custom_override:
        if time.monotonic() < _redis_retry_after:
            return

    try:
        limiter = RedisSlidingWindowRateLimiter(
            redis_client=get_redis_client(),
            max_requests=settings.RATE_LIMIT_AI_PER_MINUTE,
            window_seconds=60,
        )
        limiter.check(uid)
        _redis_retry_after = 0.0
    except HTTPException:
        raise
    except redis.RedisError as exc:
        if settings.RATE_LIMIT_FAIL_OPEN:
            _redis_retry_after = time.monotonic() + 30.0
            logger.warning("Redis unavailable for rate limiting (failing open for 30s): %s", exc)
            return
        logger.error("Redis unavailable for rate limiting (failing closed): %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rate limiter store (Redis) is temporarily unavailable.",
        ) from exc


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized HTTP request payloads early based on Content-Length."""

    async def dispatch(self, request: Request, call_next):
        settings = get_settings()
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > settings.max_request_bytes:
                    return JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content={
                            "detail": f"Request body exceeds {settings.MAX_REQUEST_BODY_MB} MB limit."
                        },
                    )
            except ValueError:
                pass
        return await call_next(request)
