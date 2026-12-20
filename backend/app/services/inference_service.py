"""Bridge between backend and the ML inference package."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ml.src.inference.classifier import Prediction, SkinConcernClassifier
from ml.src.inference.image_validator import (
    load_image_bgr,
    validate_image,
    validate_image_file,
)
from ml.src.inference.model_loader import ModelLoader
from ml.src.inference.response import LIMITATION_NOTICE, build_analysis_result

logger = logging.getLogger(__name__)


def create_classifier(artifacts_dir: Path) -> SkinConcernClassifier:
    """Create the classifier and load any checkpoint once at startup."""

    classifier = SkinConcernClassifier(ModelLoader(artifacts_dir))
    classifier.load()
    return classifier


def analyze_image_file(
    classifier: SkinConcernClassifier, image_path: Path
) -> tuple[dict[str, Any], list[Prediction]]:
    """Validate an image file and run inference if a checkpoint is loaded.

    Returns the response payload plus raw predictions (empty when the model is
    unavailable). Never invents predictions.
    """

    try:
        warnings = validate_image_file(image_path)
    except Exception as exc:  # noqa: BLE001 - quality validation must not crash the upload
        logger.warning("Image quality validation failed: %s", type(exc).__name__)
        warnings = []

    if not classifier.is_available:
        return build_analysis_result(quality_warnings=warnings), []

    try:
        image = load_image_bgr(image_path)
        warnings = validate_image(image) or warnings
        predictions = classifier.predict(image, top_k=3)
        model_version = classifier.model_version
    except Exception as exc:  # noqa: BLE001 - report unavailable rather than fake results
        logger.warning("Inference failed: %s", type(exc).__name__)
        return build_analysis_result(quality_warnings=warnings), []

    result = build_analysis_result(
        quality_warnings=warnings,
        predictions=predictions,
        model_version=model_version,
    )
    return result, predictions


__all__ = ["LIMITATION_NOTICE", "Prediction", "analyze_image_file", "create_classifier"]
