"""CSRF double-submit checks and security headers."""

from __future__ import annotations

from backend.tests.utils import csrf_headers, find_set_cookie, register

PROFILE_PAYLOAD = {
    "skin_type": "dry",
    "concerns": ["dryness"],
    "ingredient_exclusions": [],
    "preferred_categories": ["moisturiser"],
    "budget_max": None,
    "routine_preference": None,
}


def test_csrf_missing_or_wrong_header_is_403(client):
    register(client)

    missing = client.put("/api/v1/profile", json=PROFILE_PAYLOAD)
    assert missing.status_code == 403
    assert missing.json() == {"detail": "CSRF validation failed", "code": "csrf_failed"}

    wrong = client.put(
        "/api/v1/profile", json=PROFILE_PAYLOAD, headers={"X-CSRF-Token": "wrong-token"}
    )
    assert wrong.status_code == 403
    assert wrong.json()["code"] == "csrf_failed"

    ok = client.put("/api/v1/profile", json=PROFILE_PAYLOAD, headers=csrf_headers(client))
    assert ok.status_code == 200


def test_csrf_required_for_refresh_and_logout(client):
    register(client)

    assert client.post("/api/v1/auth/refresh").status_code == 403
    assert client.post("/api/v1/auth/logout").status_code == 403
    # Blocked requests must not have changed the session.
    assert client.get("/api/v1/auth/me").status_code == 200


def test_health_issues_csrf_cookie_and_security_headers(client):
    response = client.get("/health", headers={"Origin": "http://testserver"})
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["access-control-allow-origin"] == "http://testserver"

    csrf_header = find_set_cookie(response, "csrf_token")
    assert csrf_header is not None
    assert "httponly" not in csrf_header.lower()
    assert "samesite=lax" in csrf_header.lower()


def test_cors_rejects_unknown_origin(client):
    response = client.get("/health", headers={"Origin": "https://evil.example"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
