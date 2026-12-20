"""In-memory rate limiting on login and registration."""

from __future__ import annotations

import pytest

from backend.app.services.rate_limit import InMemoryRateLimiter
from backend.tests.utils import csrf_headers, login, register

EXPECTED_ERROR_KEYS = {"detail", "code"}


def test_rate_limiter_prunes_only_fully_expired_keys(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("backend.app.services.rate_limit.time.monotonic", lambda: now[0])
    limiter = InMemoryRateLimiter(
        max_requests=2, window_seconds=60.0, prune_threshold=2
    )

    assert limiter.check("stale")[0]
    now[0] = 161.0
    assert limiter.check("fresh")[0]
    assert limiter.check("new")[0]

    # "stale" has no event inside the 60s window and is dropped; "fresh" remains.
    assert limiter.tracked_keys == 2


def test_rate_limiter_rejects_invalid_settings():
    with pytest.raises(ValueError):
        InMemoryRateLimiter(max_requests=0)
    with pytest.raises(ValueError):
        InMemoryRateLimiter(window_seconds=0)
    with pytest.raises(ValueError):
        InMemoryRateLimiter(prune_threshold=0)


def test_login_is_rate_limited_after_ten_attempts(client):
    register(client, "alice@example.com", "correct-horse-battery")

    for attempt in range(10):
        response = login(client, "alice@example.com", "wrong-password-123")
        assert response.status_code == 401, f"attempt {attempt + 1}: {response.text}"

    blocked = login(client, "alice@example.com", "correct-horse-battery")
    assert blocked.status_code == 429
    body = blocked.json()
    assert set(body) == EXPECTED_ERROR_KEYS
    assert body["code"] == "rate_limited"
    retry_after = blocked.headers.get("Retry-After")
    assert retry_after is not None and 1 <= int(retry_after) <= 60

    # Even a valid login is rejected while the window is exhausted.
    still_blocked = login(client, "alice@example.com", "correct-horse-battery")
    assert still_blocked.status_code == 429


def test_register_is_rate_limited_after_ten_attempts(client):
    for index in range(10):
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"user{index}@example.com",
                "password": "correct-horse-battery",
            },
            headers=csrf_headers(client),
        )
        assert response.status_code == 201, f"attempt {index + 1}: {response.text}"

    blocked = client.post(
        "/api/v1/auth/register",
        json={"email": "extra@example.com", "password": "correct-horse-battery"},
        headers=csrf_headers(client),
    )
    assert blocked.status_code == 429
    assert blocked.json() == {
        "detail": "Too many requests. Please try again later.",
        "code": "rate_limited",
    }
    assert "Retry-After" in blocked.headers
