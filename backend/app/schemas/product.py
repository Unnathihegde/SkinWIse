"""Product catalog schemas."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator


def validate_source_url(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("source_url must be a string")  # noqa: TRY004 - pydantic validator
    url = value.strip()
    if not url:
        raise ValueError("source_url is required")
    if len(url) > 1024:
        raise ValueError("source_url must be at most 1024 characters")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("source_url must be a valid http(s) URL")
    return url


def clean_ingredients(value: object) -> list[str]:
    if value is None or not isinstance(value, list):
        raise ValueError("ingredients must be a list of strings")
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            raise ValueError("ingredients must be strings")  # noqa: TRY004 - pydantic validator
        name = item.strip()
        if not name:
            raise ValueError("ingredients must not contain empty items")
        if len(name) > 200:
            raise ValueError("Each ingredient must be at most 200 characters")
        key = " ".join(name.lower().replace("_", " ").split())
        if key not in seen:
            seen.add(key)
            cleaned.append(name)
    if not cleaned:
        raise ValueError("At least one ingredient is required")
    if len(cleaned) > 100:
        raise ValueError("At most 100 ingredients are allowed")
    return cleaned


def clean_price(value: object) -> Decimal | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        price = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("price must be a number") from exc
    if not price.is_finite() or price < 0:
        raise ValueError("price must be a non-negative finite number")
    if price > Decimal("99999999.99"):
        raise ValueError("price is too large")
    return price.quantize(Decimal("0.01"))


def clean_concern_tags(value: object) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("concern_tags must be a list of strings")  # noqa: TRY004 - pydantic validator
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            raise ValueError("concern_tags must be strings")  # noqa: TRY004 - pydantic validator
        tag = " ".join(item.strip().split())
        if not tag:
            continue
        if len(tag) > 100:
            raise ValueError("Each concern tag must be at most 100 characters")
        key = tag.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(tag)
    return cleaned


def clean_price_checked_at(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("price_checked_at must be a string")  # noqa: TRY004 - pydantic validator
    text = value.strip()
    if not text:
        return None
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("price_checked_at must be an ISO date (YYYY-MM-DD)") from exc
    return text


class ProductCreate(BaseModel):
    brand: str = Field(min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=64)
    price: Decimal | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    ingredients: list[str]
    source_url: str
    concern_tags: list[str] = Field(default_factory=list)
    price_checked_at: str | None = None

    @field_validator("brand", "name", "category", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Text value is required")
        return value.strip()

    @field_validator("currency", mode="before")
    @classmethod
    def _normalize_currency(cls, value: object) -> str:
        if value is None:
            return "USD"
        if not isinstance(value, str) or not value.strip():
            raise ValueError("currency must be a 3-letter code")
        return value.strip().upper()

    @field_validator("price", mode="before")
    @classmethod
    def _validate_price(cls, value: object) -> Decimal | None:
        return clean_price(value)

    @field_validator("ingredients", mode="before")
    @classmethod
    def _validate_ingredients(cls, value: object) -> list[str]:
        return clean_ingredients(value)

    @field_validator("source_url", mode="before")
    @classmethod
    def _validate_source_url(cls, value: object) -> str:
        return validate_source_url(value)

    @field_validator("concern_tags", mode="before")
    @classmethod
    def _validate_concern_tags(cls, value: object) -> list[str]:
        return clean_concern_tags(value)

    @field_validator("price_checked_at", mode="before")
    @classmethod
    def _validate_price_checked_at(cls, value: object) -> str | None:
        return clean_price_checked_at(value)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    brand: str
    name: str
    category: str
    price: float | None = None
    currency: str
    ingredients: list[str]
    source_url: str
    concern_tags: list[str] = Field(default_factory=list)
    price_checked_at: str | None = None
    created_at: datetime

    @field_validator("ingredients", mode="before")
    @classmethod
    def _ingredient_names(cls, value: object) -> list[str]:
        if value is None:
            return []
        names: list[str] = []
        for item in value:
            if isinstance(item, str):
                names.append(item)
            else:
                name = getattr(item, "name", None)
                if name is not None:
                    names.append(str(name))
        return names

    @computed_field  # type: ignore[prop-decorator]
    @property
    def price_display(self) -> str:
        if self.price is None:
            return "Price not shown on the official site"
        return f"{self.currency} {Decimal(str(self.price)):.2f}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def url(self) -> str:
        return self.source_url
