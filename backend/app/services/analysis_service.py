"""Analysis upload, listing, retrieval, and deletion business logic."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ml.src.inference.response import build_detection_result

from ..core.config import Settings
from ..core.errors import AppError
from ..models import AnalysisImage, DetectedConcern, SkinAnalysis, User
from ..schemas.analysis import (
    AnalysisResponse,
    ClassifierResultOut,
    DetectionsOut,
    FindingOut,
    QualityWarningOut,
)
from . import image_storage
from .inference_service import SkinConcernClassifier, analyze_image_file

logger = logging.getLogger(__name__)

_LOAD_OPTIONS = (
    selectinload(SkinAnalysis.image),
    selectinload(SkinAnalysis.detected_concerns),
)


def _serialize(analysis: SkinAnalysis) -> AnalysisResponse:
    rows = sorted(analysis.detected_concerns, key=lambda item: item.rank)
    findings = [
        FindingOut(label=item.label, confidence=item.confidence, rank=item.rank)
        for item in rows
        if item.kind != "detection"
    ]
    detection_boxes = [
        {
            "label": item.label,
            "confidence": item.confidence,
            "x": item.x,
            "y": item.y,
            "w": item.w,
            "h": item.h,
        }
        for item in rows
        if item.kind == "detection"
        and None not in (item.x, item.y, item.w, item.h)
    ]
    info = analysis.detector_info if isinstance(analysis.detector_info, dict) else {}
    detections = build_detection_result(
        {
            "model_version": info.get("model_version"),
            "detectors": info.get("detectors"),
            "boxes": detection_boxes,
            "message": info.get("message"),
        }
    )
    warnings = [
        QualityWarningOut(code=str(item.get("code", "")), message=str(item.get("message", "")))
        for item in (analysis.quality_warnings or [])
        if isinstance(item, dict)
    ]
    return AnalysisResponse(
        id=analysis.id,
        status=analysis.status,
        model_version=analysis.model_version,
        findings=findings,
        classifier=ClassifierResultOut(
            status="available" if analysis.model_version is not None else "unavailable",
            model_version=analysis.model_version,
            findings=findings,
        ),
        detections=DetectionsOut.model_validate(detections),
        quality_warnings=warnings,
        limitation_notice=analysis.limitation_notice,
        created_at=analysis.created_at,
        image_url=f"/api/v1/analysis/{analysis.id}/image",
    )


def _get_statement():
    return select(SkinAnalysis).options(*_LOAD_OPTIONS)


async def create_analysis(
    db: Session,
    user: User,
    upload: UploadFile,
    settings: Settings,
    classifier: SkinConcernClassifier,
    detector: Any | None = None,
) -> AnalysisResponse:
    """Validate, strip metadata, store, and analyse an uploaded portrait."""

    extension = image_storage.validate_upload_metadata(upload.filename, upload.content_type)
    # Re-check extension after validation so unsupported formats fail before reading.
    del extension
    max_bytes = settings.max_upload_mb * 1024 * 1024
    raw = await image_storage.read_upload_limited(upload, max_bytes)
    prepared = image_storage.reencode_image(raw)
    upload_root = Path(settings.upload_dir)
    relative_path, absolute_path = image_storage.store_reencoded_image(
        upload_root, user.id, prepared
    )

    try:
        result, _predictions = analyze_image_file(classifier, absolute_path, detector)
        analysis = SkinAnalysis(
            user_id=user.id,
            status=result["status"],
            model_version=result.get("model_version"),
            quality_warnings=result.get("quality_warnings", []),
            limitation_notice=result["limitation_notice"],
        )
        detections = result.get("detections") or {}
        analysis.detector_info = {
            "model_version": detections.get("model_version"),
            "detectors": detections.get("detectors"),
        }
        analysis.image = AnalysisImage(
            user_id=user.id,
            stored_path=relative_path,
            content_type=prepared.content_type,
            byte_size=prepared.byte_size,
            width=prepared.width,
            height=prepared.height,
        )
        concerns: list[DetectedConcern] = [
            DetectedConcern(
                kind="classifier",
                label=str(finding["label"]),
                confidence=float(finding["confidence"]),
                rank=int(finding["rank"]),
            )
            for finding in result.get("findings", [])
        ]
        for index, box in enumerate(detections.get("boxes", []), start=1):
            concerns.append(
                DetectedConcern(
                    kind="detection",
                    label=str(box["label"]),
                    confidence=float(box["confidence"]),
                    rank=index,
                    x=float(box["x"]),
                    y=float(box["y"]),
                    w=float(box["w"]),
                    h=float(box["h"]),
                )
            )
        analysis.detected_concerns = concerns
        db.add(analysis)
        db.commit()
        saved = db.scalar(_get_statement().where(SkinAnalysis.id == analysis.id))
        if saved is None:  # pragma: no cover - defensive
            raise AppError(500, "analysis_failed", "Analysis could not be saved.")
        return _serialize(saved)
    except Exception:
        image_storage.delete_stored_file(upload_root, relative_path)
        db.rollback()
        raise


def list_analyses(db: Session, user_id: uuid.UUID) -> list[AnalysisResponse]:
    statement = (
        _get_statement()
        .where(SkinAnalysis.user_id == user_id)
        .order_by(SkinAnalysis.created_at.desc(), SkinAnalysis.id.desc())
    )
    rows = db.scalars(statement).unique().all()
    return [_serialize(row) for row in rows]


def get_analysis(
    db: Session, user_id: uuid.UUID, analysis_id: int
) -> SkinAnalysis | None:
    statement = _get_statement().where(
        SkinAnalysis.id == analysis_id, SkinAnalysis.user_id == user_id
    )
    return db.scalars(statement).unique().one_or_none()


def serialize(analysis: SkinAnalysis) -> AnalysisResponse:
    return _serialize(analysis)


def delete_analysis(
    db: Session, user_id: uuid.UUID, analysis_id: int, settings: Settings
) -> bool:
    analysis = get_analysis(db, user_id, analysis_id)
    if analysis is None:
        return False
    stored_path = analysis.image.stored_path if analysis.image is not None else None
    db.delete(analysis)
    db.commit()
    if stored_path:
        image_storage.delete_stored_file(Path(settings.upload_dir), stored_path)
    return True


def get_image_path(
    db: Session, user_id: uuid.UUID, analysis_id: int, settings: Settings
) -> Path:
    analysis = get_analysis(db, user_id, analysis_id)
    if analysis is None or analysis.image is None:
        raise AppError(404, "analysis_not_found", "Analysis not found.")
    path = image_storage.resolve_stored_path(Path(settings.upload_dir), analysis.image.stored_path)
    if not path.is_file():
        raise AppError(404, "image_not_found", "Image not found.")
    return path
