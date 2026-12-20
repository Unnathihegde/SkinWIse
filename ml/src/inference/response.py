"""Response builders shared by the inference layer and API."""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

from .classifier import Prediction
from .image_validator import QualityWarning

LIMITATION_NOTICE = (
    "SkinWise provides general, non-medical cosmetic skin information only. "
    "It does not diagnose skin conditions, does not replace a dermatologist, "
    "and does not claim to treat any medical condition. Results are estimates "
    "and should not be used for medical decisions."
)


def warning_to_dict(warning: QualityWarning | dict[str, Any]) -> dict[str, str]:
    if isinstance(warning, dict):
        return {
            "code": str(warning.get("code", "")),
            "message": str(warning.get("message", "")),
        }
    return warning.to_dict()


DETECTOR_LABELS = ("acne", "dark_circle")
DETECTION_MESSAGES = {
    "available": None,
    "partial": "Some detection models are unavailable. Only available detector results are shown.",
    "unavailable": "Detection models are not available. No boxes were drawn.",
}


def _normalized_status(value: Any) -> str:
    return "available" if str(value or "").strip().lower() == "available" else "unavailable"


def _normalize_box(box: Any) -> dict[str, Any] | None:
    if not isinstance(box, dict):
        return None
    label = str(box.get("label") or "").strip()
    if label not in DETECTOR_LABELS:
        return None
    try:
        confidence = float(box.get("confidence"))
        x = float(box.get("x"))
        y = float(box.get("y"))
        width = float(box.get("w"))
        height = float(box.get("h"))
    except (TypeError, ValueError):
        return None
    numbers = (confidence, x, y, width, height)
    if not all(math.isfinite(value) for value in numbers):
        return None
    confidence = min(max(confidence, 0.0), 1.0)
    x = min(max(x, 0.0), 1.0)
    y = min(max(y, 0.0), 1.0)
    width = min(max(width, 0.0), 1.0 - x)
    height = min(max(height, 0.0), 1.0 - y)
    if width <= 0.0 or height <= 0.0:
        return None
    return {
        "label": label,
        "confidence": round(confidence, 6),
        "x": round(x, 6),
        "y": round(y, 6),
        "w": round(width, 6),
        "h": round(height, 6),
    }


def build_detection_result(detector_result: dict[str, Any] | None) -> dict[str, Any]:
    """Normalise detector output into a stable, explicit response block.

    Missing loaders, missing weights, or failed detectors report
    ``unavailable``; boxes are only kept for detectors that reported
    ``available`` and only when coordinates are valid and normalised 0..1.
    """

    raw = detector_result if isinstance(detector_result, dict) else {}
    raw_detectors = raw.get("detectors")
    if not isinstance(raw_detectors, dict):
        raw_detectors = {}

    detectors: dict[str, dict[str, str]] = {}
    for name in DETECTOR_LABELS:
        item = raw_detectors.get(name)
        status = _normalized_status(item.get("status") if isinstance(item, dict) else item)
        detectors[name] = {"status": status}

    raw_boxes = raw.get("boxes")
    boxes: list[dict[str, Any]] = []
    if isinstance(raw_boxes, list):
        for item in raw_boxes:
            box = _normalize_box(item)
            if box is None:
                continue
            if detectors[box["label"]]["status"] != "available":
                continue
            boxes.append(box)
    boxes.sort(
        key=lambda box: (-box["confidence"], box["label"], box["x"], box["y"])
    )
    boxes = boxes[:60]

    counts = {name: 0 for name in DETECTOR_LABELS}
    for box in boxes:
        counts[box["label"]] += 1

    available = [name for name, state in detectors.items() if state["status"] == "available"]
    if len(available) == len(DETECTOR_LABELS):
        status = "available"
    elif available:
        status = "partial"
    else:
        status = "unavailable"

    version = raw.get("model_version")
    model_version = version.strip() if isinstance(version, str) and version.strip() else None
    message = raw.get("message")
    if not isinstance(message, str) or not message.strip():
        if status == "partial":
            missing = [
                name for name in DETECTOR_LABELS if detectors[name]["status"] == "unavailable"
            ]
            message = (
                f"Unavailable detector(s): {', '.join(missing)}. "
                "Only available detector results are shown."
            )
        else:
            message = DETECTION_MESSAGES[status]

    return {
        "status": status,
        "model_version": model_version,
        "detectors": detectors,
        "boxes": boxes,
        "counts": counts,
        "acne_count": counts["acne"],
        "dark_circle_count": counts["dark_circle"],
        "message": message,
    }


def format_findings(predictions: Iterable[Prediction], top_k: int = 3) -> list[dict[str, Any]]:
    ordered = sorted(predictions, key=lambda prediction: prediction.rank)[:top_k]
    return [
        {
            "label": prediction.label,
            "confidence": float(prediction.confidence),
            "rank": prediction.rank,
        }
        for prediction in ordered
    ]


def build_analysis_result(
    *,
    quality_warnings: Iterable[QualityWarning | dict[str, Any]],
    predictions: Iterable[Prediction] | None = None,
    model_version: str | None = None,
    detections: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the analysis payload with separate classifier and detector blocks.

    The optional SCIN classifier and the YOLO detectors are independent:
    either can be unavailable without inventing the other's output. The
    overall status is ``completed`` when at least one of them produced output.
    """

    warnings = [warning_to_dict(warning) for warning in quality_warnings]
    detection_block = build_detection_result(detections)
    classifier_available = predictions is not None and model_version is not None
    classifier_findings = (
        format_findings(predictions) if classifier_available else []
    )
    classifier_block = {
        "status": "available" if classifier_available else "unavailable",
        "model_version": model_version if classifier_available else None,
        "findings": classifier_findings,
    }
    completed = classifier_available or detection_block["status"] != "unavailable"
    return {
        "status": "completed" if completed else "model_unavailable",
        "model_version": model_version if classifier_available else None,
        "findings": classifier_findings,
        "classifier": classifier_block,
        "detections": detection_block,
        "quality_warnings": warnings,
        "limitation_notice": LIMITATION_NOTICE,
    }
