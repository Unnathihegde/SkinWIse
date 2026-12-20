"""Inference layer for SkinWise.

This package is model-architecture agnostic where possible. It validates
images with OpenCV, loads a checkpoint only if one actually exists in
``ml/artifacts/``, and never fabricates predictions.
"""

from .classifier import ModelUnavailableError, Prediction, SkinConcernClassifier
from .detector import (
    DEFAULT_CONF_THRESHOLD,
    DEFAULT_MAX_BOXES,
    DEFAULT_NMS_IOU,
    DETECTOR_FILES,
    SkinDetector,
)
from .image_validator import (
    QualityWarning,
    load_image_bgr,
    validate_image,
    validate_image_file,
)
from .model_loader import LoadedModel, ModelLoader, ModelLoadError
from .response import (
    LIMITATION_NOTICE,
    build_analysis_result,
    build_detection_result,
    format_findings,
    warning_to_dict,
)

__all__ = [
    "DEFAULT_CONF_THRESHOLD",
    "DEFAULT_MAX_BOXES",
    "DEFAULT_NMS_IOU",
    "DETECTOR_FILES",
    "LIMITATION_NOTICE",
    "LoadedModel",
    "ModelLoadError",
    "ModelLoader",
    "ModelUnavailableError",
    "Prediction",
    "QualityWarning",
    "SkinConcernClassifier",
    "SkinDetector",
    "build_analysis_result",
    "build_detection_result",
    "format_findings",
    "load_image_bgr",
    "validate_image",
    "validate_image_file",
    "warning_to_dict",
]
