"""Product catalog authorization, validation, and CSV import tests."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from sqlalchemy import select, update

from backend.app.models import Product, ProductIngredient, User
from backend.app.services.product_service import import_products, parse_products_csv
from backend.tests.utils import csrf_headers, register

REPO_ROOT = Path(__file__).resolve().parents[2]

PRODUCT_PAYLOAD = {
    "brand": "Acme Skin",
    "name": "Gentle Moisturizer",
    "category": "moisturizer",
    "price": 19.99,
    "currency": "usd",
    "ingredients": ["Water", "Glycerin", "ceramide"],
    "source_url": "https://example.com/products/gentle-moisturizer",
}


def _make_admin(app, email: str) -> None:
    with app.state.session_factory() as db:
        db.execute(update(User).where(User.email == email).values(is_admin=True))
        db.commit()


def test_products_require_authentication_and_admin_for_writes(app, client):
    assert client.get("/api/v1/products").status_code == 401
    assert (
        client.post(
            "/api/v1/products", json=PRODUCT_PAYLOAD, headers=csrf_headers(client)
        ).status_code
        == 401
    )

    register(client, "user@example.com", "user-long-password")
    denied = client.post(
        "/api/v1/products", json=PRODUCT_PAYLOAD, headers=csrf_headers(client)
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "forbidden"

    _make_admin(app, "user@example.com")
    missing_csrf = client.post("/api/v1/products", json=PRODUCT_PAYLOAD)
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["code"] == "csrf_failed"


def test_admin_can_create_and_read_products_but_duplicates_are_rejected(app, client):
    register(client, "admin@example.com", "admin-long-password")
    _make_admin(app, "admin@example.com")
    assert client.get("/api/v1/products").json() == []

    created = client.post(
        "/api/v1/products", json=PRODUCT_PAYLOAD, headers=csrf_headers(client)
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["brand"] == "Acme Skin"
    assert body["currency"] == "USD"
    assert body["price"] == 19.99
    assert body["ingredients"] == ["Water", "Glycerin", "ceramide"]
    assert body["source_url"] == PRODUCT_PAYLOAD["source_url"]
    assert body["price_display"] == "USD 19.99"

    duplicate = client.post(
        "/api/v1/products",
        json={**PRODUCT_PAYLOAD, "brand": "acme skin", "name": "gentle moisturizer"},
        headers=csrf_headers(client),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "duplicate_product"

    listed = client.get("/api/v1/products")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == body["id"]
    assert client.get("/api/v1/products?category=moisturizer").json()[0]["id"] == body["id"]
    assert client.get("/api/v1/products?category=cleanser").json() == []

    with app.state.session_factory() as db:
        product = db.scalar(select(Product))
        assert product is not None
        assert product.price == Decimal("19.99")
        assert len(db.scalars(select(ProductIngredient)).all()) == 3


def test_product_validation_rejects_missing_or_invalid_fields(app, client):
    register(client, "admin2@example.com", "admin-long-password")
    _make_admin(app, "admin2@example.com")
    headers = csrf_headers(client)

    missing_url = {k: v for k, v in PRODUCT_PAYLOAD.items() if k != "source_url"}
    for bad in (
        missing_url,
        {**PRODUCT_PAYLOAD, "source_url": "javascript:alert(1)"},
        {**PRODUCT_PAYLOAD, "source_url": "https://example.com/x", "ingredients": []},
        {**PRODUCT_PAYLOAD, "price": -1},
        {**PRODUCT_PAYLOAD, "currency": "US"},
    ):
        response = client.post("/api/v1/products", json=bad, headers=headers)
        assert response.status_code == 422, response.text
        assert response.json() == {"detail": "Validation failed", "code": "validation_error"}


def test_csv_parser_rejects_missing_fields_and_skips_example_row(tmp_path, app):
    template = REPO_ROOT / "data" / "products_template.csv"
    parsed_template = parse_products_csv(template)
    assert parsed_template.rows == []
    assert parsed_template.rejected == []
    assert parsed_template.skipped_examples == 1

    csv_path = tmp_path / "products.csv"
    csv_path.write_text(
        "brand,name,category,price,currency,ingredients,source_url\n"
        "EXAMPLE,EXAMPLE filler,serum,1.00,USD,Water,https://example.com/example\n"
        "Good Co,Barrier Cream,moisturizer,24.50,USD,Water;Glycerin;Ceramide,https://good.example/barrier\n"
        "Bad Co,No Link,serum,12.00,USD,Water,\n"
        "Bad Co,No Ingredients,serum,12.00,USD,,https://bad.example/none\n"
        "Bad Co,Not A Url,serum,12.00,USD,Water,ftp://bad.example/x\n",
        encoding="utf-8",
    )
    parsed = parse_products_csv(csv_path)
    assert len(parsed.rows) == 1
    assert parsed.rows[0].brand == "Good Co"
    assert parsed.rows[0].ingredients == ["Water", "Glycerin", "Ceramide"]
    assert parsed.skipped_examples == 1
    assert len(parsed.rejected) == 3
    reasons = " | ".join(item.reason for item in parsed.rejected)
    assert "missing source_url" in reasons
    assert "missing ingredients" in reasons

    with app.state.session_factory() as db:
        inserted, updated = import_products(db, parsed.rows)
        assert (inserted, updated) == (1, 0)
        again = import_products(db, parsed.rows)
        assert again == (0, 1)
        products = db.scalars(select(Product)).all()
        assert len(products) == 1
        assert products[0].currency == "USD"
        assert len(products[0].ingredients) == 3


def test_products_endpoint_does_not_seed_fake_products(client):
    register(client)
    assert client.get("/api/v1/products").json() == []


def test_real_products_csv_parses_with_concern_tags_and_price_checked_at():
    csv_path = REPO_ROOT / "data" / "products.csv"
    parsed = parse_products_csv(csv_path)
    assert parsed.rejected == []
    assert len(parsed.rows) >= 12
    with_price = [row for row in parsed.rows if row.price is not None]
    without_price = [row for row in parsed.rows if row.price is None]
    assert len(with_price) >= 8
    assert len(without_price) >= 4
    for row in parsed.rows:
        assert row.source_url.startswith("https://")
        assert row.concern_tags
        if row.price is not None:
            assert row.price_checked_at


def test_csv_parser_allows_empty_price_but_rejects_missing_ingredients_or_url(tmp_path):
    csv_path = tmp_path / "empty_price.csv"
    csv_path.write_text(
        "brand,name,category,price,currency,ingredients,source_url,concern_tags,price_checked_at\n"
        "Cetaphil,Gentle Skin Cleanser,cleanser,,INR,Aqua;Glycerin,https://www.cetaphil.in/x.html,dry;sensitive skin,\n"
        "Bad Co,No Ingredients,cleanser,,INR,,https://www.cetaphil.in/y.html,dry,\n"
        "Bad Co,No Url,cleanser,,INR,Aqua;Glycerin,,dry,\n",
        encoding="utf-8",
    )
    parsed = parse_products_csv(csv_path)
    assert len(parsed.rows) == 1
    assert parsed.rows[0].price is None
    assert len(parsed.rejected) == 2
