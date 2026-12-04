import fakeredis
from fastapi import HTTPException
import pytest

from app.core.config import get_settings
from app.middleware.rate_limit import enforce_ai_rate_limit, set_redis_client


def test_redis_rate_limiter_enforces_limit_per_user(monkeypatch):
    fake_redis = fakeredis.FakeRedis(decode_responses=True)
    set_redis_client(fake_redis)

    settings = get_settings()
    monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_MINUTE", 3)

    try:
        # Student A can make 3 requests within the window
        enforce_ai_rate_limit("student_a")
        enforce_ai_rate_limit("student_a")
        enforce_ai_rate_limit("student_a")

        # 4th request for Student A is rejected with HTTP 429
        with pytest.raises(HTTPException) as exc_info:
            enforce_ai_rate_limit("student_a")
        assert exc_info.value.status_code == 429

        # Student B has an isolated bucket and is still allowed
        enforce_ai_rate_limit("student_b")
    finally:
        set_redis_client(None)


def test_oversized_request_returns_413_json(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "MAX_REQUEST_BODY_MB", 1)

    resp = client.post(
        "/api/v1/subjects",
        json={"name": "Networks"},
        headers={"Content-Length": str(2 * 1024 * 1024)},
    )
    assert resp.status_code == 413
    assert "exceeds" in resp.json()["detail"].lower()
