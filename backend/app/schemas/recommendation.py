"""Rule-based recommendation response schemas."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, computed_field


class RecommendationItem(BaseModel):
    product_id: int
    brand: str
    name: str
    category: str
    price: float
    currency: str
    ingredients: list[str]
    source_url: str
    reason: str
    rank: int

    @computed_field  # type: ignore[prop-decorator]
    @property
    def price_display(self) -> str:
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
    limitation_notice: str
    generated_at: datetime
