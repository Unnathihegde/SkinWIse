"""Inference layer for SkinWise.

This package is model-architecture agnostic where possible. It validates
images with OpenCV, loads a checkpoint only if one actually exists in
``ml/artifacts/``, and never fabricates predictions.
"""

from .classifier import ModelUnavailableError, Prediction, SkinConcernClassifier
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
    format_findings,
    warning_to_dict,
)

__all__ = [
    "LIMITATION_NOTICE",
    "LoadedModel",
    "ModelLoadError",
    "ModelLoader",
    "ModelUnavailableError",
    "Prediction",
    "QualityWarning",
    "SkinConcernClassifier",
    "build_analysis_result",
    "format_findings",
    "load_image_bgr",
    "validate_image",
    "validate_image_file",
    "warning_to_dict",
]
