"""CORS headers must be present on success, error, and unhandled 500 responses."""

from __future__ import annotations

from fastapi.testclient import TestClient

ORIGIN = "http://testserver"


def test_cors_headers_on_error_responses(client):
    for method, path, expected in [
        ("GET", "/api/v1/analysis/999999", 401),
        ("GET", "/api/v1/does-not-exist", 404),
    ]:
        response = client.request(method, path, headers={"Origin": ORIGIN})
        assert response.status_code == expected
        assert response.headers.get("access-control-allow-origin") == ORIGIN
        assert response.headers.get("access-control-allow-credentials") == "true"

    csrf_failure = client.post(
        "/api/v1/auth/register",
        json={"email": "cors@example.com", "password": "long-enough-password"},
        headers={"Origin": ORIGIN},
    )
    assert csrf_failure.status_code == 403
    assert csrf_failure.headers.get("access-control-allow-origin") == ORIGIN
    assert csrf_failure.headers.get("access-control-allow-credentials") == "true"


def test_cors_headers_on_unhandled_500_response(app):
    @app.get("/boom")
    def boom():
        raise RuntimeError("boom")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.get("/boom", headers={"Origin": ORIGIN})

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Internal server error",
        "code": "internal_error",
    }
    assert response.headers.get("access-control-allow-origin") == ORIGIN
    assert response.headers.get("access-control-allow-credentials") == "true"


def test_cors_preflight_allows_csrf_header(client):
    response = client.options(
        "/api/v1/auth/register",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == ORIGIN
    assert response.headers.get("access-control-allow-credentials") == "true"
