"""OpenCV-based image quality checks for skin photos.

The validator does not reject an upload. It reports coded warnings that are
returned alongside analysis results so the user can understand whether image
quality may reduce reliability.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

DEFAULT_MIN_RESOLUTION = 256
DEFAULT_BLUR_THRESHOLD = 100.0
DEFAULT_DARK_THRESHOLD = 50.0
DEFAULT_BRIGHT_THRESHOLD = 205.0


@dataclass(frozen=True)
class QualityWarning:
    """A single image quality warning with a stable machine-readable code."""

    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


def _to_gray(image_bgr: np.ndarray) -> np.ndarray:
    if image_bgr.ndim == 2:
        return image_bgr
    if image_bgr.ndim == 3 and image_bgr.shape[2] == 3:
        return cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    if image_bgr.ndim == 3 and image_bgr.shape[2] == 4:
        return cv2.cvtColor(image_bgr, cv2.COLOR_BGRA2GRAY)
    raise ValueError("image must be a 2D grayscale or 3/4-channel BGR image")


def validate_image(
    image_bgr: np.ndarray,
    *,
    min_resolution: int = DEFAULT_MIN_RESOLUTION,
    blur_threshold: float = DEFAULT_BLUR_THRESHOLD,
    dark_threshold: float = DEFAULT_DARK_THRESHOLD,
    bright_threshold: float = DEFAULT_BRIGHT_THRESHOLD,
) -> list[QualityWarning]:
    """Return quality warnings for an image array.

    Checks:
      - minimum resolution on the shorter side,
      - blur via variance of the Laplacian,
      - too dark / too bright via mean grayscale level.
    """

    if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
        raise ValueError("image is empty")

    gray = _to_gray(image_bgr)
    height, width = gray.shape[:2]
    warnings: list[QualityWarning] = []

    if min(height, width) < min_resolution:
        warnings.append(
            QualityWarning(
                code="image_too_small",
                message=(
                    f"Image resolution {width}x{height} is below the recommended minimum "
                    f"of {min_resolution}px on the shorter side."
                ),
            )
        )

    laplacian_variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if laplacian_variance < blur_threshold:
        warnings.append(
            QualityWarning(
                code="image_blurry",
                message=(
                    "Image appears blurry or low in detail, which may reduce the "
                    "reliability of the analysis."
                ),
            )
        )

    mean_gray = float(gray.mean())
    if mean_gray < dark_threshold:
        warnings.append(
            QualityWarning(
                code="image_too_dark",
                message=(
                    "Image is too dark. Better lighting improves the reliability of "
                    "the analysis."
                ),
            )
        )
    elif mean_gray > bright_threshold:
        warnings.append(
            QualityWarning(
                code="image_too_bright",
                message=(
                    "Image is too bright or overexposed. Softer lighting improves the "
                    "reliability of the analysis."
                ),
            )
        )

    return warnings


def load_image_bgr(path: str | Path) -> np.ndarray:
    """Read an image from disk as a BGR array using OpenCV."""

    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Could not decode image with OpenCV")
    return image


def validate_image_file(path: str | Path) -> list[QualityWarning]:
    """Load an image file with OpenCV and return quality warnings."""

    return validate_image(load_image_bgr(path))
