"""Account deletion: auth, cascade, cleanup hook, and isolation."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.app.models.refresh_token import RefreshToken
from backend.app.models.skin_profile import SkinProfile
from backend.app.models.user import User
from backend.app.services import account as account_service
from backend.tests.utils import (
    csrf_headers,
    login,
    register,
)

PROFILE_PAYLOAD = {
    "skin_type": "dry",
    "concerns": ["dryness"],
    "ingredient_exclusions": [],
    "preferred_categories": ["moisturiser"],
    "budget_max": None,
    "routine_preference": None,
}


def _counts(app) -> tuple[int, int, int]:
    with app.state.session_factory() as db:
        users = db.scalar(select(func.count()).select_from(User))
        profiles = db.scalar(select(func.count()).select_from(SkinProfile))
        tokens = db.scalar(select(func.count()).select_from(RefreshToken))
    return users or 0, profiles or 0, tokens or 0


def test_delete_account_requires_authentication(client):
    response = client.delete("/api/v1/users/me", headers=csrf_headers(client))
    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required", "code": "not_authenticated"}


def test_delete_account_cascades_and_clears_cookies(app, client, monkeypatch):
    cleanup_calls: list[tuple[uuid.UUID, str]] = []

    def recorder(user_id: uuid.UUID, upload_dir: str) -> None:
        cleanup_calls.append((user_id, upload_dir))

    monkeypatch.setattr(account_service, "cleanup_user_uploads", recorder)

    registered = register(client, "alice@example.com")
    created = client.put("/api/v1/profile", json=PROFILE_PAYLOAD, headers=csrf_headers(client))
    assert created.status_code == 200
    rotated = client.post("/api/v1/auth/refresh", headers=csrf_headers(client))
    assert rotated.status_code == 200
    assert _counts(app) == (1, 1, 2)

    # Missing CSRF must not delete anything.
    blocked = client.delete("/api/v1/users/me")
    assert blocked.status_code == 403
    assert _counts(app) == (1, 1, 2)
    assert client.get("/api/v1/auth/me").status_code == 200

    response = client.delete("/api/v1/users/me", headers=csrf_headers(client))
    assert response.status_code == 204
    assert _counts(app) == (0, 0, 0)
    assert cleanup_calls == [
        (uuid.UUID(registered["id"]), app.state.settings.upload_dir)
    ]

    # Session cookies are cleared and the deleted account can no longer log in.
    assert client.cookies.get("access_token") is None
    assert client.cookies.get("refresh_token") is None
    assert client.get("/api/v1/auth/me").status_code == 401

    relogin = login(client, "alice@example.com", "correct-horse-battery")
    assert relogin.status_code == 401
    assert relogin.json() == {"detail": "Invalid email or password", "code": "invalid_credentials"}


def test_delete_account_does_not_affect_another_user(app):
    alice_client = TestClient(app)
    bob_client = TestClient(app)
    try:
        register(alice_client, "alice@example.com", "alice-long-password")
        bob = register(bob_client, "bob@example.com", "bob-long-password-123")
        for client in (alice_client, bob_client):
            response = client.put(
                "/api/v1/profile", json=PROFILE_PAYLOAD, headers=csrf_headers(client)
            )
            assert response.status_code == 200

        deleted = alice_client.delete(
            "/api/v1/users/me", headers=csrf_headers(alice_client)
        )
        assert deleted.status_code == 204

        assert alice_client.get("/api/v1/auth/me").status_code == 401
        assert bob_client.get("/api/v1/auth/me").json()["id"] == bob["id"]
        bob_profile = bob_client.get("/api/v1/profile")
        assert bob_profile.status_code == 200
        assert bob_profile.json()["user_id"] == bob["id"]
        assert _counts(app) == (1, 1, 1)
    finally:
        alice_client.close()
        bob_client.close()
