"""In-memory rate limiting on login and registration."""

from __future__ import annotations

from backend.tests.utils import csrf_headers, login, register

EXPECTED_ERROR_KEYS = {"detail", "code"}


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
