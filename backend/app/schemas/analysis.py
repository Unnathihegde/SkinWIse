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


class DetectorStateOut(BaseModel):
    status: str


class DetectionBoxOut(BaseModel):
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(gt=0.0, le=1.0)
    h: float = Field(gt=0.0, le=1.0)


class DetectionsOut(BaseModel):
    status: str
    model_version: str | None
    detectors: dict[str, DetectorStateOut]
    boxes: list[DetectionBoxOut]
    counts: dict[str, int]
    acne_count: int
    dark_circle_count: int
    message: str | None = None


class ClassifierResultOut(BaseModel):
    status: str
    model_version: str | None
    findings: list[FindingOut]


class AnalysisResponse(BaseModel):
    id: int
    status: str
    model_version: str | None
    findings: list[FindingOut]
    classifier: ClassifierResultOut
    detections: DetectionsOut
    quality_warnings: list[QualityWarningOut]
    limitation_notice: str
    created_at: datetime
    image_url: str
