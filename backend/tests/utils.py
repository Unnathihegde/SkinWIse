"""Small request helpers shared by tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from httpx import Response

DEFAULT_EMAIL = "alice@example.com"
DEFAULT_PASSWORD = "correct-horse-battery"


def set_cookie_headers(response: Response) -> list[str]:
    return [value for name, value in response.headers.multi_items() if name.lower() == "set-cookie"]


def find_set_cookie(response: Response, name: str) -> str | None:
    prefix = f"{name}="
    for value in set_cookie_headers(response):
        if value.startswith(prefix):
            return value
    return None


def csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("csrf_token")
    if token is None:
        response = client.get("/api/v1/auth/csrf")
        assert response.status_code == 200, response.text
        token = client.cookies.get("csrf_token")
    assert token, "CSRF cookie was not issued"
    return {"X-CSRF-Token": token}


def register(
    client: TestClient,
    email: str = DEFAULT_EMAIL,
    password: str = DEFAULT_PASSWORD,
) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
        headers=csrf_headers(client),
    )
    assert response.status_code == 201, response.text
    return response.json()


def login(
    client: TestClient,
    email: str = DEFAULT_EMAIL,
    password: str = DEFAULT_PASSWORD,
) -> Response:
    return client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
        headers=csrf_headers(client),
    )


def logout(client: TestClient) -> Response:
    return client.post("/api/v1/auth/logout", headers=csrf_headers(client))
