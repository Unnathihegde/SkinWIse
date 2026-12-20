"""Registration, login, /me, refresh rotation, reuse detection, logout."""

from __future__ import annotations

import hashlib
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.core.database import utcnow
from backend.app.core.security import hash_refresh_token
from backend.app.models.refresh_token import RefreshToken
from backend.app.models.user import User
from backend.tests.utils import (
    DEFAULT_PASSWORD,
    csrf_headers,
    find_set_cookie,
    login,
    logout,
    register,
)


def test_register_hashes_password_and_sets_httponly_cookies(app, client):
    csrf_response = client.get("/api/v1/auth/csrf")
    assert csrf_response.status_code == 200
    csrf_header = find_set_cookie(csrf_response, "csrf_token")
    assert csrf_header is not None
    assert "httponly" not in csrf_header.lower()
    assert "samesite=lax" in csrf_header.lower()

    response = client.post(
        "/api/v1/auth/register",
        json={"email": "  Alice@Example.COM  ", "password": DEFAULT_PASSWORD},
        headers=csrf_headers(client),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {"id", "email", "created_at"}
    assert body["email"] == "alice@example.com"
    assert "password" not in response.text

    for cookie_name in ("access_token", "refresh_token"):
        header = find_set_cookie(response, cookie_name)
        assert header is not None, f"{cookie_name} cookie missing"
        lowered = header.lower()
        assert "httponly" in lowered
        assert "samesite=lax" in lowered
        assert "path=/" in lowered

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["id"] == body["id"]

    raw_refresh = client.cookies.get("refresh_token")
    assert raw_refresh
    with app.state.session_factory() as db:
        user = db.scalar(select(User))
        assert user is not None
        assert user.email == "alice@example.com"
        assert user.password_hash != DEFAULT_PASSWORD
        assert user.password_hash.startswith("$argon2id$")
        tokens = db.scalars(select(RefreshToken)).all()
        assert len(tokens) == 1
        assert tokens[0].token_hash == hashlib.sha256(raw_refresh.encode("utf-8")).hexdigest()
        assert tokens[0].token_hash != raw_refresh
        assert tokens[0].revoked_at is None


def test_register_duplicate_email_is_case_insensitive(app, client):
    register(client, "alice@example.com")
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "ALICE@EXAMPLE.COM", "password": "another-good-password"},
        headers=csrf_headers(client),
    )
    assert response.status_code == 409
    assert response.json() == {
        "detail": "An account with this email already exists",
        "code": "email_taken",
    }
    with app.state.session_factory() as db:
        assert len(db.scalars(select(User)).all()) == 1


@pytest.mark.parametrize("password", ["short", "123456789", "          "])
def test_register_rejects_weak_password(client, password):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "weak@example.com", "password": password},
        headers=csrf_headers(client),
    )
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"detail", "code"}
    assert body["code"] == "validation_error"
    assert body["detail"] == "Validation failed"
    if password.strip():
        assert password.strip() not in response.text


def test_password_min_length_boundary_is_accepted(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "boundary@example.com", "password": "0123456789"},
        headers=csrf_headers(client),
    )
    assert response.status_code == 201, response.text


def test_login_generic_failure_and_success(client):
    register(client, "alice@example.com")
    assert logout(client).status_code == 204

    wrong_password = login(client, "alice@example.com", "wrong-password-123")
    unknown_email = login(client, "nobody@example.com", "wrong-password-123")

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    expected = {"detail": "Invalid email or password", "code": "invalid_credentials"}
    assert wrong_password.json() == expected
    assert unknown_email.json() == expected

    success = login(client, "  ALICE@EXAMPLE.COM ", DEFAULT_PASSWORD)
    assert success.status_code == 200, success.text
    assert success.json()["email"] == "alice@example.com"
    assert find_set_cookie(success, "access_token") is not None
    assert find_set_cookie(success, "refresh_token") is not None
    assert client.get("/api/v1/auth/me").status_code == 200


def test_me_requires_valid_access_cookie(client):
    missing = client.get("/api/v1/auth/me")
    assert missing.status_code == 401
    assert missing.json() == {"detail": "Authentication required", "code": "not_authenticated"}

    invalid = client.get("/api/v1/auth/me", headers={"Cookie": "access_token=not-a-jwt"})
    assert invalid.status_code == 401
    assert invalid.json() == {"detail": "Invalid or expired session", "code": "invalid_token"}


def test_logout_revokes_refresh_token_and_clears_cookies(app, client):
    register(client)
    raw_refresh = client.cookies.get("refresh_token")
    assert raw_refresh

    response = logout(client)
    assert response.status_code == 204
    for cookie_name in ("access_token", "refresh_token", "csrf_token"):
        header = find_set_cookie(response, cookie_name)
        assert header is not None, f"{cookie_name} was not cleared"
        lowered = header.lower()
        assert "max-age=0" in lowered or "expires=" in lowered

    assert client.cookies.get("access_token") is None
    assert client.cookies.get("refresh_token") is None
    assert client.cookies.get("csrf_token") is None
    assert client.get("/api/v1/auth/me").status_code == 401

    with app.state.session_factory() as db:
        token_row = db.scalar(select(RefreshToken))
        assert token_row is not None and token_row.revoked_at is not None

    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    replay_client = TestClient(app)
    replay = replay_client.post(
        "/api/v1/auth/refresh",
        headers={
            "Cookie": f"refresh_token={raw_refresh}; csrf_token={csrf}",
            "X-CSRF-Token": csrf,
        },
    )
    assert replay.status_code == 401
    assert replay.json()["code"] == "invalid_refresh_token"


def test_refresh_rotation_and_reuse_revokes_all_tokens(app, client):
    register(client)
    csrf = client.cookies.get("csrf_token")
    old_refresh = client.cookies.get("refresh_token")
    old_access = client.cookies.get("access_token")
    assert csrf and old_refresh and old_access

    rotated = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert rotated.status_code == 200, rotated.text
    new_refresh = client.cookies.get("refresh_token")
    new_access = client.cookies.get("access_token")
    assert new_refresh and new_access
    assert new_refresh != old_refresh
    assert new_access != old_access

    with app.state.session_factory() as db:
        rows = db.scalars(select(RefreshToken)).all()
        assert len(rows) == 2
        by_hash = {row.token_hash: row for row in rows}
        assert by_hash[hash_refresh_token(old_refresh)].revoked_at is not None
        assert by_hash[hash_refresh_token(new_refresh)].revoked_at is None

    # Replaying the old, rotated token is rejected and revokes every token family member.
    replay_client = TestClient(app)
    reuse = replay_client.post(
        "/api/v1/auth/refresh",
        headers={
            "Cookie": f"refresh_token={old_refresh}; csrf_token={csrf}",
            "X-CSRF-Token": csrf,
        },
    )
    assert reuse.status_code == 401
    assert reuse.json() == {
        "detail": "Invalid or expired refresh token",
        "code": "invalid_refresh_token",
    }

    follow_up = replay_client.post(
        "/api/v1/auth/refresh",
        headers={
            "Cookie": f"refresh_token={new_refresh}; csrf_token={csrf}",
            "X-CSRF-Token": csrf,
        },
    )
    assert follow_up.status_code == 401
    with app.state.session_factory() as db:
        rows = db.scalars(select(RefreshToken)).all()
        assert len(rows) == 2
        assert all(row.revoked_at is not None for row in rows)


def test_expired_refresh_token_is_rejected(app, client):
    register(client)
    csrf = client.cookies.get("csrf_token")
    with app.state.session_factory() as db:
        row = db.scalar(select(RefreshToken))
        assert row is not None
        row.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()

    response = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_refresh_token"


def test_refresh_without_cookie_is_rejected(client):
    response = client.post("/api/v1/auth/refresh", headers=csrf_headers(client))
    assert response.status_code == 401
    assert response.json() == {
        "detail": "Invalid or expired refresh token",
        "code": "invalid_refresh_token",
    }
