"""Rule-based recommendation tests: exclusions, budget, categories, plain reasons."""

from __future__ import annotations

from sqlalchemy import func, select

from backend.app.models import Product, ProductIngredient, Recommendation
from backend.app.services.product_service import normalize_ingredient
from backend.tests.utils import csrf_headers, register


def _add_product(
    app,
    *,
    brand: str,
    name: str,
    category: str,
    price: float,
    ingredients: list[str],
) -> int:
    with app.state.session_factory() as db:
        product = Product(
            brand=brand,
            name=name,
            category=category,
            price=price,
            currency="USD",
            source_url=f"https://example.com/{abs(hash(name))}",
            ingredients=[
                ProductIngredient(name=item, normalized_name=normalize_ingredient(item))
                for item in ingredients
            ],
        )
        db.add(product)
        db.commit()
        db.refresh(product)
        return product.id


def _profile_payload(**overrides):
    payload = {
        "skin_type": "dry",
        "concerns": ["dryness"],
        "ingredient_exclusions": ["fragrance"],
        "preferred_categories": ["moisturiser"],
        "budget_max": 50,
        "routine_preference": None,
    }
    payload.update(overrides)
    return payload


def test_recommendations_require_auth(client):
    assert client.get("/api/v1/recommendations").status_code == 401


def test_recommendations_filter_exclusions_budget_and_categories(app, client):
    register(client)
    good_id = _add_product(
        app,
        brand="Kind",
        name="Daily Moisturizer",
        category="moisturizer",
        price=24.99,
        ingredients=["Water", "Glycerin", "Ceramide"],
    )
    _add_product(
        app,
        brand="Scenic",
        name="Fragrance Moisturizer",
        category="moisturizer",
        price=20.0,
        ingredients=["Water", "Fragrance", "Glycerin"],
    )
    _add_product(
        app,
        brand="Lux",
        name="Expensive Moisturizer",
        category="moisturizer",
        price=80.0,
        ingredients=["Water", "Glycerin"],
    )
    _add_product(
        app,
        brand="Kind",
        name="Serum",
        category="serum",
        price=30.0,
        ingredients=["Water", "Glycerin"],
    )

    saved = client.put(
        "/api/v1/profile", json=_profile_payload(), headers=csrf_headers(client)
    )
    assert saved.status_code == 200, saved.text

    response = client.get("/api/v1/recommendations")
    assert response.status_code == 200, response.text
    body = response.json()
    items = body["items"]
    assert body["recommendations"] == items
    assert body["total"] == 1
    assert body["catalogue_empty"] is False
    assert body["limitation_notice"]
    assert len(items) == 1
    item = items[0]
    assert item["product_id"] == good_id
    assert item["brand"] == "Kind"
    assert item["name"] == "Daily Moisturizer"
    assert item["price_display"] == "USD 24.99"
    assert item["url"] == item["source_url"]
    assert isinstance(item["reason"], str) and len(item["reason"]) > 20
    assert "Glycerin" in item["reason"] or "glycerin" in item["reason"].lower()
    assert "diagnose" not in item["reason"].lower()
    assert "treat" not in item["reason"].lower()

    with app.state.session_factory() as db:
        persisted = db.scalars(select(Recommendation)).all()
        assert len(persisted) == 1
        assert persisted[0].product_id == good_id
        assert persisted[0].reason == item["reason"]


def test_recommendations_match_excluded_ingredient_case_insensitively(app, client):
    register(client)
    _add_product(
        app,
        brand="Alcohol Co",
        name="Tonifying Lotion",
        category="moisturizer",
        price=15.0,
        ingredients=["Water", "Cetyl Alcohol"],
    )
    _add_product(
        app,
        brand="Clean Co",
        name="Gentle Cream",
        category="moisturizer",
        price=18.0,
        ingredients=["Water", "Glycerin"],
    )
    client.put(
        "/api/v1/profile",
        json=_profile_payload(
            ingredient_exclusions=["ALCOHOL"], concerns=[], preferred_categories=[]
        ),
        headers=csrf_headers(client),
    )
    body = client.get("/api/v1/recommendations").json()
    assert [item["brand"] for item in body["items"]] == ["Clean Co"]
    assert body["items"][0]["reason"]


def test_recommendations_without_profile_or_catalogue(app, client):
    register(client)
    empty_catalogue = client.get("/api/v1/recommendations").json()
    assert empty_catalogue["items"] == []
    assert empty_catalogue["catalogue_empty"] is True
    assert empty_catalogue["limitation_notice"]

    _add_product(
        app,
        brand="Kind",
        name="Daily Moisturizer",
        category="moisturizer",
        price=24.99,
        ingredients=["Water", "Glycerin"],
    )
    no_profile = client.get("/api/v1/recommendations").json()
    assert no_profile["items"] == []
    assert no_profile["catalogue_empty"] is False
    assert no_profile["limitation_notice"]
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Recommendation)) == 0


def test_recommendation_reason_is_present_for_every_item_even_with_sparse_profile(app, client):
    register(client)
    for index in range(3):
        _add_product(
            app,
            brand="Brand",
            name=f"Product {index}",
            category="cleanser",
            price=10.0 + index,
            ingredients=["Water"],
        )
    client.put(
        "/api/v1/profile",
        json=_profile_payload(
            skin_type="normal",
            concerns=[],
            ingredient_exclusions=[],
            preferred_categories=[],
            budget_max=None,
        ),
        headers=csrf_headers(client),
    )
    body = client.get("/api/v1/recommendations").json()
    assert len(body["items"]) == 3
    for item in body["items"]:
        assert item["reason"].strip()
        assert item["rank"] >= 1
