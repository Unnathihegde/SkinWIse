"""Product catalog schemas."""

from __future__ import annotations

from datetime import datetime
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


def clean_price(value: object) -> Decimal:
    try:
        price = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("price must be a number") from exc
    if not price.is_finite() or price < 0:
        raise ValueError("price must be a non-negative finite number")
    if price > Decimal("99999999.99"):
        raise ValueError("price is too large")
    return price.quantize(Decimal("0.01"))


class ProductCreate(BaseModel):
    brand: str = Field(min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=64)
    price: Decimal
    currency: str = Field(default="USD", min_length=3, max_length=3)
    ingredients: list[str]
    source_url: str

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
    def _validate_price(cls, value: object) -> Decimal:
        return clean_price(value)

    @field_validator("ingredients", mode="before")
    @classmethod
    def _validate_ingredients(cls, value: object) -> list[str]:
        return clean_ingredients(value)

    @field_validator("source_url", mode="before")
    @classmethod
    def _validate_source_url(cls, value: object) -> str:
        return validate_source_url(value)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    brand: str
    name: str
    category: str
    price: float
    currency: str
    ingredients: list[str]
    source_url: str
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
        return f"{self.currency} {Decimal(str(self.price)):.2f}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def url(self) -> str:
        return self.source_url
