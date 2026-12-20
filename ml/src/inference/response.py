"""Response builders shared by the inference layer and API."""

from __future__ import annotations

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
) -> dict[str, Any]:
    """Build the analysis payload.

    When no model checkpoint is available, the status is explicitly
    ``model_unavailable`` with empty findings. Warnings are still included.
    """

    warnings = [warning_to_dict(warning) for warning in quality_warnings]
    if predictions is None or model_version is None:
        return {
            "status": "model_unavailable",
            "model_version": None,
            "findings": [],
            "quality_warnings": warnings,
            "limitation_notice": LIMITATION_NOTICE,
        }
    return {
        "status": "completed",
        "model_version": model_version,
        "findings": format_findings(predictions),
        "quality_warnings": warnings,
        "limitation_notice": LIMITATION_NOTICE,
    }
