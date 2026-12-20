"""Routine CRUD, ordering, validation, and ownership isolation tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.models import Product, ProductIngredient
from backend.app.services.product_service import normalize_ingredient
from backend.tests.utils import csrf_headers, register


def _add_product(app, name: str = "Cleanser", category: str = "cleanser") -> int:
    with app.state.session_factory() as db:
        product = Product(
            brand="Kind",
            name=name,
            category=category,
            price=12.0,
            currency="USD",
            source_url="https://example.com/product",
            ingredients=[
                ProductIngredient(
                    name="Water", normalized_name=normalize_ingredient("Water")
                )
            ],
        )
        db.add(product)
        db.commit()
        db.refresh(product)
        return product.id


def test_routines_require_auth_and_csrf(client):
    payload = {
        "name": "Morning",
        "time_of_day": "morning",
        "steps": [{"category": "cleanser"}],
    }
    assert (
        client.post(
            "/api/v1/routines", json=payload, headers=csrf_headers(client)
        ).status_code
        == 401
    )
    register(client)
    assert client.post("/api/v1/routines", json=payload).status_code == 403
    assert client.get("/api/v1/routines").status_code == 200


def test_routine_crud_and_ordered_steps(app, client):
    register(client)
    product_id = _add_product(app)
    payload = {
        "name": "My Morning Routine",
        "time_of_day": "morning",
        "steps": [
            {"product_id": product_id, "category": "cleanser", "note": "Rinse well"},
            {"category": "moisturizer"},
        ],
    }
    created = client.post(
        "/api/v1/routines", json=payload, headers=csrf_headers(client)
    )
    assert created.status_code == 201, created.text
    body = created.json()
    routine_id = body["id"]
    assert body["name"] == "My Morning Routine"
    assert body["time_of_day"] == "morning"
    assert [step["category"] for step in body["steps"]] == ["cleanser", "moisturizer"]
    assert [step["step_order"] for step in body["steps"]] == [1, 2]
    assert body["steps"][0]["product_id"] == product_id
    assert body["steps"][0]["note"] == "Rinse well"
    assert body["steps"][1]["product_id"] is None

    listed = client.get("/api/v1/routines")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == routine_id

    fetched = client.get(f"/api/v1/routines/{routine_id}")
    assert fetched.status_code == 200
    assert fetched.json() == body

    updated = client.put(
        f"/api/v1/routines/{routine_id}",
        json={
            "name": "My Evening Routine",
            "time_of_day": "evening",
            "steps": [
                {"category": "cleanser", "product_id": product_id},
                {"category": "serum"},
                {"category": "moisturizer"},
            ],
        },
        headers=csrf_headers(client),
    )
    assert updated.status_code == 200, updated.text
    updated_body = updated.json()
    assert updated_body["name"] == "My Evening Routine"
    assert updated_body["time_of_day"] == "evening"
    assert [step["category"] for step in updated_body["steps"]] == [
        "cleanser",
        "serum",
        "moisturizer",
    ]
    assert [step["step_order"] for step in updated_body["steps"]] == [1, 2, 3]

    patched = client.patch(
        f"/api/v1/routines/{routine_id}",
        json={"name": "Renamed Routine"},
        headers=csrf_headers(client),
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Renamed Routine"
    assert len(patched.json()["steps"]) == 3

    deleted = client.delete(
        f"/api/v1/routines/{routine_id}", headers=csrf_headers(client)
    )
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/routines/{routine_id}").status_code == 404
    assert client.get("/api/v1/routines").json() == []


def test_routine_validation_errors(app, client):
    register(client)
    headers = csrf_headers(client)
    bad_time = client.post(
        "/api/v1/routines",
        json={"time_of_day": "midday", "steps": []},
        headers=headers,
    )
    assert bad_time.status_code == 422
    assert bad_time.json()["code"] == "validation_error"

    missing_category = client.post(
        "/api/v1/routines",
        json={"time_of_day": "morning", "steps": [{"product_id": 1}]},
        headers=headers,
    )
    assert missing_category.status_code == 422

    unknown_product = client.post(
        "/api/v1/routines",
        json={
            "time_of_day": "morning",
            "steps": [{"category": "cleanser", "product_id": 9999}],
        },
        headers=headers,
    )
    assert unknown_product.status_code == 422
    assert unknown_product.json()["code"] == "validation_error"

    default_name = client.post(
        "/api/v1/routines",
        json={"time_of_day": "evening", "steps": []},
        headers=headers,
    )
    assert default_name.status_code == 201
    assert default_name.json()["name"]


def test_routines_are_isolated_between_users(app, client):
    register(client, "alice@example.com", "alice-long-password")
    created = client.post(
        "/api/v1/routines",
        json={
            "name": "Alice morning",
            "time_of_day": "morning",
            "steps": [{"category": "cleanser"}],
        },
        headers=csrf_headers(client),
    )
    assert created.status_code == 201
    routine_id = created.json()["id"]

    bob = TestClient(app)
    try:
        register(bob, "bob@example.com", "bob-long-password-123")
        assert bob.get("/api/v1/routines").json() == []
        assert bob.get(f"/api/v1/routines/{routine_id}").status_code == 404
        assert (
            bob.put(
                f"/api/v1/routines/{routine_id}",
                json={"name": "Hijacked"},
                headers=csrf_headers(bob),
            ).status_code
            == 404
        )
        assert (
            bob.delete(
                f"/api/v1/routines/{routine_id}", headers=csrf_headers(bob)
            ).status_code
            == 404
        )
    finally:
        bob.close()

    still_there = client.get(f"/api/v1/routines/{routine_id}")
    assert still_there.status_code == 200
    assert still_there.json()["name"] == "Alice morning"
