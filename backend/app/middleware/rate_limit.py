from collections import defaultdict, deque
import threading
import time
from typing import Deque, Dict

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-key sliding window rate limiter for expensive endpoints."""

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            queue = self._hits[key]
            while queue and queue[0] < cutoff:
                queue.popleft()
            if len(queue) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        f"AI rate limit exceeded ({self.max_requests} requests per "
                        f"{self.window_seconds}s). Please wait a moment and try again."
                    ),
                )
            queue.append(now)


_ai_rate_limiter: SlidingWindowRateLimiter | None = None


def enforce_ai_rate_limit(uid: str) -> None:
    """Enforce per-student rate limiting on Gemini AI and PDF intelligence routes."""
    global _ai_rate_limiter
    settings = get_settings()
    if _ai_rate_limiter is None or _ai_rate_limiter.max_requests != settings.RATE_LIMIT_AI_PER_MINUTE:
        _ai_rate_limiter = SlidingWindowRateLimiter(
            max_requests=settings.RATE_LIMIT_AI_PER_MINUTE,
            window_seconds=60,
        )
    _ai_rate_limiter.check(uid)


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized HTTP request payloads early based on Content-Length."""

    async def dispatch(self, request: Request, call_next):
        settings = get_settings()
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > settings.max_request_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"Request body exceeds {settings.MAX_REQUEST_BODY_MB} MB limit.",
                    )
            except ValueError:
                pass
        return await call_next(request)
