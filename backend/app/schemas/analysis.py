"""Analysis response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class QualityWarningOut(BaseModel):
    code: str
    message: str


class FindingOut(BaseModel):
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    rank: int = Field(ge=1)


class AnalysisResponse(BaseModel):
    id: int
    status: str
    model_version: str | None
    findings: list[FindingOut]
    quality_warnings: list[QualityWarningOut]
    limitation_notice: str
    created_at: datetime
    image_url: str
