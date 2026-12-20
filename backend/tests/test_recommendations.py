"""Rule-based recommendation tests: exclusions, budget, categories, plain reasons."""

from __future__ import annotations

from sqlalchemy import func, select

from backend.app.models import (
    DetectedConcern,
    Product,
    ProductIngredient,
    Recommendation,
    SkinAnalysis,
)
from backend.app.services.product_service import normalize_ingredient
from backend.tests.utils import csrf_headers, register


def _add_product(
    app,
    *,
    brand: str,
    name: str,
    category: str,
    price: float | None,
    ingredients: list[str],
    concern_tags: list[str] | None = None,
    price_checked_at: str | None = "2026-12-20",
) -> int:
    with app.state.session_factory() as db:
        product = Product(
            brand=brand,
            name=name,
            category=category,
            price=price,
            currency="USD",
            source_url=f"https://example.com/{abs(hash(name))}",
            concern_tags=concern_tags or [],
            price_checked_at=price_checked_at,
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


def test_recommendations_ticked_concerns_and_dark_circle_rules(app, client):
    register(client)
    _add_product(
        app,
        brand="Minimalist",
        name="Salicylic Acid 2% Face Serum",
        category="serum",
        price=494.0,
        ingredients=["Water", "Salicylic Acid"],
        concern_tags=["Anti-acne", "Oil balance"],
        price_checked_at="2026-12-20",
    )
    _add_product(
        app,
        brand="Minimalist",
        name="Vitamin B5 Moisturizer",
        category="moisturizer",
        price=314.0,
        ingredients=["Water", "Panthenol", "Glycerin"],
        concern_tags=["Hydration", "Repair"],
        price_checked_at="2026-12-20",
    )

    # Ticked dark_circles with no dark-circle product in catalogue -> clear notice
    dc_missing = client.get("/api/v1/recommendations?concerns=dark_circles").json()
    assert dc_missing["items"] == []
    assert any(
        "no verified product in our catalogue for this yet" in msg
        for msg in dc_missing["missing_concern_notices"]
    )
    assert "Patch-test first. See a dermatologist for persistent or painful acne." in dc_missing["limitation_notice"]

    # Ticked acne without a profile -> matches acne product with "Ticked on this page"
    acne_ticked = client.get("/api/v1/recommendations?concerns=acne").json()
    assert len(acne_ticked["items"]) == 1
    assert acne_ticked["items"][0]["name"] == "Salicylic Acid 2% Face Serum"
    assert "Ticked on this page" in acne_ticked["items"][0]["reason"]
    assert acne_ticked["items"][0]["price_checked_at"] == "2026-12-20"

    # Add a verified dark-circle product -> now dark_circles matches ONLY that product
    _add_product(
        app,
        brand="Minimalist",
        name="Vitamin K + Retinal 1% Eye Cream",
        category="eye_cream",
        price=449.0,
        ingredients=["Water", "Caffeine", "Retinal"],
        concern_tags=["dark circles", "under eye darkness"],
        price_checked_at="2026-12-20",
    )
    dc_matched = client.get("/api/v1/recommendations?concerns=dark_circles").json()
    assert [item["name"] for item in dc_matched["items"]] == ["Vitamin K + Retinal 1% Eye Cream"]
    assert dc_matched["missing_concern_notices"] == []
    assert "Ticked on this page" in dc_matched["items"][0]["reason"]


def test_recommendations_use_detector_findings_but_ignore_classifier(app, client):
    register(client, "detector@example.com", "detector-long-password")
    _add_product(
        app,
        brand="Minimalist",
        name="Vitamin K + Retinal 1% Eye Cream",
        category="eye_cream",
        price=449.0,
        ingredients=["Water", "Caffeine"],
        concern_tags=["dark circles", "under eye darkness"],
    )
    _add_product(
        app,
        brand="Minimalist",
        name="Salicylic Acid 2% Face Serum",
        category="serum",
        price=494.0,
        ingredients=["Water", "Salicylic Acid"],
        concern_tags=["Anti-acne"],
    )

    from backend.app.models import User

    with app.state.session_factory() as db:
        user = db.scalar(select(User).where(User.email == "detector@example.com"))
        assert user is not None
        analysis = SkinAnalysis(
            user_id=user.id,
            status="completed",
            limitation_notice="Cosmetic information only, not a medical diagnosis.",
            detected_concerns=[
                DetectedConcern(
                    label="dark_circle",
                    confidence=0.81,
                    rank=1,
                    kind="detector",
                    x=0.1,
                    y=0.2,
                    w=0.2,
                    h=0.1,
                ),
                DetectedConcern(
                    label="acne_related",
                    confidence=0.62,
                    rank=2,
                    kind="classifier",
                ),
            ],
        )
        db.add(analysis)
        db.commit()

    body = client.get("/api/v1/recommendations").json()
    assert [item["name"] for item in body["items"]] == ["Vitamin K + Retinal 1% Eye Cream"]
    assert "Possible spots found in your photo" in body["items"][0]["reason"]


def test_recommendations_handle_empty_price_product(app, client):
    register(client, "emptyprice@example.com", "empty-price-password")
    _add_product(
        app,
        brand="Cetaphil",
        name="Gentle Skin Cleanser",
        category="cleanser",
        price=None,
        ingredients=["Aqua", "Glycerin", "Niacinamide"],
        concern_tags=["dry", "sensitive skin"],
        price_checked_at=None,
    )
    body = client.get("/api/v1/recommendations?concerns=dryness").json()
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["price"] is None
    assert item["price_display"] == "Price not shown on the official site"
    assert item["source_url"].startswith("https://")
    assert "Price is not shown on the official site." in item["reason"]


def test_recommendations_filter_by_exclude_brand_and_category(app, client):
    register(client, "filters@example.com", "filter-long-password")
    _add_product(
        app,
        brand="Plum",
        name="Niacinamide Face Wash",
        category="cleanser",
        price=189.0,
        ingredients=["Aqua", "Niacinamide", "Fragrance"],
        concern_tags=["brightening"],
    )
    _add_product(
        app,
        brand="Deconstruct",
        name="Oil Control Face Wash",
        category="cleanser",
        price=299.0,
        ingredients=["Aqua", "Salicylic Acid", "Glycerin"],
        concern_tags=["fragrance-free", "oil control"],
    )
    _add_product(
        app,
        brand="Deconstruct",
        name="Oil-Free Moisturizer",
        category="moisturizer",
        price=349.0,
        ingredients=["Aqua", "Panthenol", "Methylparaben"],
        concern_tags=["oil control"],
    )

    # Exclude fragrance -> Plum cleanser dropped, Deconstruct items remain
    no_fragrance = client.get("/api/v1/recommendations?exclude=fragrance").json()
    names = [item["name"] for item in no_fragrance["items"]]
    assert "Niacinamide Face Wash" not in names
    assert "Oil Control Face Wash" in names

    # Exclude parabens -> Oil-Free Moisturizer (Methylparaben) dropped
    no_parabens = client.get("/api/v1/recommendations?exclude=fragrance&exclude=parabens").json()
    assert [item["name"] for item in no_parabens["items"]] == ["Oil Control Face Wash"]

    # Brand + category filters
    plum_only = client.get("/api/v1/recommendations?brand=plum").json()
    assert [item["brand"] for item in plum_only["items"]] == ["Plum"]

    moist_only = client.get("/api/v1/recommendations?category=moisturiser").json()
    assert [item["name"] for item in moist_only["items"]] == ["Oil-Free Moisturizer"]
