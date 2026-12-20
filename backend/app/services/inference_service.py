"""Bridge between backend and the ML inference package."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ml.src.inference.classifier import Prediction, SkinConcernClassifier
from ml.src.inference.detector import (
    DEFAULT_CONF_THRESHOLD,
    DEFAULT_MAX_BOXES,
    DEFAULT_NMS_IOU,
    SkinDetector,
)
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


def create_detector(
    artifacts_dir: Path,
    *,
    conf_threshold: float = DEFAULT_CONF_THRESHOLD,
    iou_threshold: float = DEFAULT_NMS_IOU,
    max_boxes: int = DEFAULT_MAX_BOXES,
) -> SkinDetector:
    """Create the optional YOLO detectors and load any weights once at startup."""

    detector = SkinDetector(
        artifacts_dir,
        conf_threshold=conf_threshold,
        iou_threshold=iou_threshold,
        max_boxes=max_boxes,
    )
    try:
        detector.load()
    except Exception as exc:  # startup must continue without detectors
        logger.exception("Detector initialization failed: %s", type(exc).__name__)

    statuses = detector.detector_statuses
    for name in ("dark_circle", "acne"):
        status = statuses.get(name, {}).get("status", "unavailable")
        filename = f"detector_{name}.pt"
        if status == "available":
            logger.info(
                "Detector loaded: %s (%s, model_version=%s)",
                filename,
                name,
                statuses.get(name, {}).get("model_version"),
            )
        else:
            logger.warning(
                "Detector unavailable: %s (%s): %s",
                filename,
                name,
                detector.errors.get(name, "weights not loaded"),
            )
    return detector


def _detector_can_run(detector: Any | None) -> bool:
    if detector is None:
        return False
    return bool(getattr(detector, "is_available", True))


def analyze_image_file(
    classifier: SkinConcernClassifier,
    image_path: Path,
    detector: Any | None = None,
) -> tuple[dict[str, Any], list[Prediction]]:
    """Validate an image file and run whichever models are available.

    The classifier and detectors are independent. If a model is unavailable or
    fails, its response block explicitly reports that state and no predictions
    or boxes are invented for it.

    Returns the response payload plus raw classifier predictions (empty when
    the classifier is unavailable).
    """

    try:
        warnings = validate_image_file(image_path)
    except Exception as exc:  # noqa: BLE001 - quality validation must not crash the upload
        logger.warning("Image quality validation failed: %s", type(exc).__name__)
        warnings = []

    classifier_ready = bool(getattr(classifier, "is_available", False))
    detector_ready = _detector_can_run(detector)
    if not classifier_ready and not detector_ready:
        return build_analysis_result(quality_warnings=warnings), []

    try:
        image = load_image_bgr(image_path)
        warnings = validate_image(image) or warnings
    except Exception as exc:  # noqa: BLE001 - report unavailable rather than fake results
        logger.warning("Image loading for inference failed: %s", type(exc).__name__)
        return build_analysis_result(quality_warnings=warnings), []

    predictions: list[Prediction] = []
    classifier_version: str | None = None
    if classifier_ready:
        try:
            predictions = list(classifier.predict(image, top_k=3))
            classifier_version = classifier.model_version
        except Exception as exc:  # noqa: BLE001 - never fake classifier results
            logger.warning("Classifier inference failed: %s", type(exc).__name__)
            predictions = []
            classifier_version = None

    detection_result: dict[str, Any] | None = None
    if detector_ready:
        try:
            detection_result = detector.detect(image)
        except Exception as exc:  # noqa: BLE001 - never fake detections
            logger.warning("Detector inference failed: %s", type(exc).__name__)
            detection_result = None

    result = build_analysis_result(
        quality_warnings=warnings,
        predictions=predictions if classifier_version is not None else None,
        model_version=classifier_version,
        detections=detection_result,
    )
    return result, predictions


__all__ = [
    "LIMITATION_NOTICE",
    "Prediction",
    "analyze_image_file",
    "create_classifier",
    "create_detector",
]
