"""Profile CRUD, validation, and per-user isolation."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.models.skin_profile import SkinProfile
from backend.tests.utils import csrf_headers, register

PROFILE_PAYLOAD = {
    "skin_type": "combination",
    "concerns": ["dryness", "redness"],
    "ingredient_exclusions": ["fragrance"],
    "preferred_categories": ["moisturiser", "sunscreen"],
    "budget_max": 75.5,
    "routine_preference": "A short morning and evening routine",
}


def test_profile_requires_authentication(client):
    missing = client.get("/api/v1/profile")
    assert missing.status_code == 401
    assert missing.json() == {"detail": "Authentication required", "code": "not_authenticated"}

    put = client.put("/api/v1/profile", json=PROFILE_PAYLOAD, headers=csrf_headers(client))
    assert put.status_code == 401
    assert put.json()["code"] == "not_authenticated"


def test_profile_is_not_created_until_submitted(app, client):
    register(client)
    response = client.get("/api/v1/profile")
    assert response.status_code == 404
    assert set(response.json()) == {"detail", "code"}
    assert response.json()["code"] == "profile_not_found"

    with app.state.session_factory() as db:
        assert db.scalars(select(SkinProfile)).all() == []


def test_profile_create_read_and_update(app, client):
    user = register(client)
    payload = {**PROFILE_PAYLOAD, "concerns": ["  dryness  ", "dryness", "redness"]}

    created = client.put("/api/v1/profile", json=payload, headers=csrf_headers(client))
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["user_id"] == user["id"]
    assert body["skin_type"] == "combination"
    # Items are trimmed and de-duplicated case-insensitively before storage.
    assert body["concerns"] == ["dryness", "redness"]
    assert body["ingredient_exclusions"] == ["fragrance"]
    assert body["preferred_categories"] == ["moisturiser", "sunscreen"]
    assert body["budget_max"] == 75.5
    assert body["routine_preference"] == "A short morning and evening routine"
    assert body["id"] and body["created_at"] and body["updated_at"]

    with app.state.session_factory() as db:
        rows = db.scalars(select(SkinProfile)).all()
        assert len(rows) == 1
        assert rows[0].budget_max == Decimal("75.50")
        profile_id = str(rows[0].id)

    fetched = client.get("/api/v1/profile")
    assert fetched.status_code == 200
    assert fetched.json() == body

    updated_payload = {
        "skin_type": "sensitive",
        "concerns": ["tightness"],
        "ingredient_exclusions": [],
        "preferred_categories": ["cleanser"],
        "budget_max": None,
        "routine_preference": None,
    }
    updated = client.put(
        "/api/v1/profile", json=updated_payload, headers=csrf_headers(client)
    )
    assert updated.status_code == 200, updated.text
    updated_body = updated.json()
    assert updated_body["id"] == profile_id
    assert updated_body["skin_type"] == "sensitive"
    assert updated_body["concerns"] == ["tightness"]
    assert updated_body["ingredient_exclusions"] == []
    assert updated_body["preferred_categories"] == ["cleanser"]
    assert updated_body["budget_max"] is None
    assert updated_body["routine_preference"] is None

    with app.state.session_factory() as db:
        rows = db.scalars(select(SkinProfile)).all()
        assert len(rows) == 1
        assert rows[0].id.hex == profile_id.replace("-", "")

    assert client.get("/api/v1/profile").json() == updated_body


def test_profile_validation_errors_use_consistent_shape(app, client):
    register(client)
    headers = csrf_headers(client)

    bad_enum = client.put(
        "/api/v1/profile",
        json={**PROFILE_PAYLOAD, "skin_type": "acne-prone"},
        headers=headers,
    )
    assert bad_enum.status_code == 422
    assert set(bad_enum.json()) == {"detail", "code"}
    assert bad_enum.json()["code"] == "validation_error"

    negative_budget = client.put(
        "/api/v1/profile",
        json={**PROFILE_PAYLOAD, "budget_max": -1},
        headers=headers,
    )
    assert negative_budget.status_code == 422
    assert set(negative_budget.json()) == {"detail", "code"}

    bad_list = client.put(
        "/api/v1/profile",
        json={**PROFILE_PAYLOAD, "concerns": "dryness, redness"},
        headers=headers,
    )
    assert bad_list.status_code == 422
    assert bad_list.json()["code"] == "validation_error"

    blank_item = client.put(
        "/api/v1/profile",
        json={**PROFILE_PAYLOAD, "concerns": ["dryness", "   "]},
        headers=headers,
    )
    assert blank_item.status_code == 422

    with app.state.session_factory() as db:
        assert db.scalars(select(SkinProfile)).all() == []


def test_profiles_are_isolated_between_users(app):
    alice_client = TestClient(app)
    bob_client = TestClient(app)
    try:
        alice = register(alice_client, "alice@example.com", "alice-long-password")
        bob = register(bob_client, "bob@example.com", "bob-long-password-123")
        assert alice["id"] != bob["id"]

        alice_payload = {
            **PROFILE_PAYLOAD,
            "skin_type": "dry",
            "concerns": ["dryness"],
            "budget_max": 40,
        }
        alice_created = alice_client.put(
            "/api/v1/profile", json=alice_payload, headers=csrf_headers(alice_client)
        )
        assert alice_created.status_code == 200

        # Bob cannot see or modify Alice's profile.
        assert bob_client.get("/api/v1/profile").status_code == 404
        bob_payload = {
            **PROFILE_PAYLOAD,
            "skin_type": "oily",
            "concerns": ["shine"],
            "budget_max": 25,
        }
        bob_created = bob_client.put(
            "/api/v1/profile", json=bob_payload, headers=csrf_headers(bob_client)
        )
        assert bob_created.status_code == 200
        assert bob_created.json()["user_id"] == bob["id"]
        assert bob_created.json()["id"] != alice_created.json()["id"]

        alice_profile = alice_client.get("/api/v1/profile").json()
        assert alice_profile == alice_created.json()
        assert alice_profile["user_id"] == alice["id"]
        assert alice_profile["skin_type"] == "dry"
        assert alice_profile["concerns"] == ["dryness"]

        bob_profile = bob_client.get("/api/v1/profile").json()
        assert bob_profile["user_id"] == bob["id"]
        assert bob_profile["skin_type"] == "oily"
        assert bob_profile["concerns"] == ["shine"]

        with app.state.session_factory() as db:
            rows = db.scalars(select(SkinProfile)).all()
            assert len(rows) == 2
            assert {str(row.user_id) for row in rows} == {alice["id"], bob["id"]}
    finally:
        alice_client.close()
        bob_client.close()
