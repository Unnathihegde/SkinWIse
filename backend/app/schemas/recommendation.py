"""Rule-based recommendation response schemas."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, computed_field


class RecommendationItem(BaseModel):
    product_id: int
    brand: str
    name: str
    category: str
    price: float | None = None
    currency: str
    ingredients: list[str]
    source_url: str
    concern_tags: list[str] = Field(default_factory=list)
    price_checked_at: str | None = None
    reason: str
    rank: int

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


class RecommendationResponse(BaseModel):
    recommendations: list[RecommendationItem]
    items: list[RecommendationItem]
    total: int
    catalogue_empty: bool = False
    missing_concern_notices: list[str] = Field(default_factory=list)
    limitation_notice: str
    generated_at: datetime
