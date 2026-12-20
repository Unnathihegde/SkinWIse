"""Product catalog service, duplicate checks, and CSV import parsing."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Product, ProductIngredient
from ..schemas.product import (
    ProductCreate,
    clean_concern_tags,
    clean_ingredients,
    clean_price,
    clean_price_checked_at,
    validate_source_url,
)

REQUIRED_CSV_COLUMNS = (
    "brand",
    "name",
    "category",
    "price",
    "currency",
    "ingredients",
    "source_url",
)
_INGREDIENT_SPLIT_RE = re.compile(r"[;,|]")


class DuplicateProductError(Exception):
    pass


@dataclass(frozen=True)
class ProductInput:
    brand: str
    name: str
    category: str
    price: Decimal | None
    currency: str
    ingredients: list[str]
    source_url: str
    concern_tags: list[str] = field(default_factory=list)
    price_checked_at: str | None = None


@dataclass(frozen=True)
class RejectedRow:
    line_number: int
    reason: str
    row: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedProducts:
    rows: list[ProductInput]
    rejected: list[RejectedRow]
    skipped_examples: int


def normalize_ingredient(value: str) -> str:
    return " ".join(value.strip().lower().replace("_", " ").replace("-", " ").split())


def _normalize_text(value: str) -> str:
    return " ".join(value.strip().split())


def _ingredient_objects(ingredients: list[str]) -> list[ProductIngredient]:
    objects: list[ProductIngredient] = []
    seen: set[str] = set()
    for name in ingredients:
        normalized = normalize_ingredient(name)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        objects.append(ProductIngredient(name=name.strip(), normalized_name=normalized))
    return objects


def _find_existing(db: Session, brand: str, name: str) -> Product | None:
    statement = (
        select(Product)
        .options(selectinload(Product.ingredients))
        .where(
            Product.brand.ilike(brand),
            Product.name.ilike(name),
        )
    )
    return db.scalars(statement).unique().first()


def create_product(db: Session, payload: ProductCreate) -> Product:
    brand = _normalize_text(payload.brand)
    name = _normalize_text(payload.name)
    if _find_existing(db, brand, name) is not None:
        raise DuplicateProductError("A product with this brand and name already exists.")
    product = Product(
        brand=brand,
        name=name,
        category=_normalize_text(payload.category),
        price=payload.price,
        currency=payload.currency,
        source_url=payload.source_url,
        concern_tags=payload.concern_tags,
        price_checked_at=payload.price_checked_at,
        ingredients=_ingredient_objects(payload.ingredients),
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    loaded = db.scalar(
        select(Product)
        .options(selectinload(Product.ingredients))
        .where(Product.id == product.id)
    )
    return loaded or product


def list_products(
    db: Session,
    *,
    category: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[Product]:
    statement = (
        select(Product)
        .options(selectinload(Product.ingredients))
        .order_by(Product.brand.asc(), Product.name.asc(), Product.id.asc())
    )
    if category and category.strip():
        statement = statement.where(Product.category.ilike(category.strip()))
    if offset:
        statement = statement.offset(max(0, offset))
    if limit is not None:
        statement = statement.limit(max(0, limit))
    return list(db.scalars(statement).unique().all())


def parse_products_csv(path: str | Path) -> ParsedProducts:
    """Parse and validate a product CSV, collecting rejected rows with reasons."""

    rows: list[ProductInput] = []
    rejected: list[RejectedRow] = []
    skipped_examples = 0

    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        raw_reader = csv.reader(handle)
        try:
            raw_header = next(raw_reader)
        except StopIteration as exc:
            raise ValueError("CSV file is empty") from exc
        header = [column.strip() for column in raw_header]
        missing_columns = [column for column in REQUIRED_CSV_COLUMNS if column not in header]
        if missing_columns:
            raise ValueError(
                "CSV is missing required column(s): " + ", ".join(missing_columns)
            )

        for line_number, values in enumerate(raw_reader, start=2):
            if not any(value.strip() for value in values):
                continue
            padded = list(values) + [""] * max(0, len(header) - len(values))
            raw_row = {
                column: (padded[index].strip() if index < len(padded) else "")
                for index, column in enumerate(header)
            }
            row = {column: raw_row.get(column, "") for column in REQUIRED_CSV_COLUMNS}
            raw_concern_tags = raw_row.get("concern_tags", "")
            raw_price_checked_at = raw_row.get("price_checked_at", "")

            brand = row["brand"]
            name = row["name"]
            if brand.upper() == "EXAMPLE" or name.upper().startswith("EXAMPLE"):
                skipped_examples += 1
                continue

            reasons: list[str] = []
            for required in ("brand", "name", "category"):
                if not row[required]:
                    reasons.append(f"missing {required}")
            if row["price"] and not row["currency"]:
                reasons.append("missing currency")
            if not row["ingredients"]:
                reasons.append("missing ingredients")
            if not row["source_url"]:
                reasons.append("missing source_url")

            price: Decimal | None = None
            if row["price"]:
                try:
                    price = clean_price(row["price"])
                except ValueError as exc:
                    reasons.append(str(exc))

            source_url = row["source_url"]
            if source_url:
                try:
                    source_url = validate_source_url(source_url)
                except ValueError as exc:
                    reasons.append(str(exc))

            ingredients: list[str] = []
            if row["ingredients"]:
                parts = [part.strip() for part in _INGREDIENT_SPLIT_RE.split(row["ingredients"])]
                parts = [part for part in parts if part]
                try:
                    ingredients = clean_ingredients(parts)
                except ValueError as exc:
                    reasons.append(str(exc))

            concern_tags: list[str] = []
            if raw_concern_tags:
                tag_parts = [part.strip() for part in _INGREDIENT_SPLIT_RE.split(raw_concern_tags)]
                tag_parts = [part for part in tag_parts if part]
                try:
                    concern_tags = clean_concern_tags(tag_parts)
                except ValueError as exc:
                    reasons.append(str(exc))

            price_checked_at: str | None = None
            if raw_price_checked_at:
                try:
                    price_checked_at = clean_price_checked_at(raw_price_checked_at)
                except ValueError as exc:
                    reasons.append(str(exc))

            if reasons:
                rejected.append(RejectedRow(line_number, "; ".join(reasons), row))
                continue

            currency = (row["currency"] or "INR").upper()
            if len(currency) != 3 or not currency.isalpha():
                rejected.append(RejectedRow(line_number, "currency must be a 3-letter code", row))
                continue

            rows.append(
                ProductInput(
                    brand=_normalize_text(brand),
                    name=_normalize_text(name),
                    category=_normalize_text(row["category"]),
                    price=price,
                    currency=currency,
                    ingredients=ingredients,
                    source_url=source_url,
                    concern_tags=concern_tags,
                    price_checked_at=price_checked_at,
                )
            )

    return ParsedProducts(rows=rows, rejected=rejected, skipped_examples=skipped_examples)


def import_products(db: Session, rows: list[ProductInput]) -> tuple[int, int]:
    """Insert or update valid product rows. Returns (inserted, updated)."""

    inserted = 0
    updated = 0
    for row in rows:
        existing = _find_existing(db, row.brand, row.name)
        if existing is None:
            product = Product(
                brand=row.brand,
                name=row.name,
                category=row.category,
                price=row.price,
                currency=row.currency,
                source_url=row.source_url,
                concern_tags=row.concern_tags,
                price_checked_at=row.price_checked_at,
                ingredients=_ingredient_objects(row.ingredients),
            )
            db.add(product)
            inserted += 1
        else:
            existing.category = row.category
            existing.price = row.price
            existing.currency = row.currency
            existing.source_url = row.source_url
            existing.concern_tags = row.concern_tags
            existing.price_checked_at = row.price_checked_at
            existing.ingredients.clear()
            db.flush()
            existing.ingredients.extend(_ingredient_objects(row.ingredients))
            updated += 1
    db.commit()
    return inserted, updated
