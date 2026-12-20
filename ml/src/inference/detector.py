"""Optional Ultralytics YOLO detectors for visible acne and dark-circle spots.

Artifact contract in ``ml/artifacts/``:
  - ``detector_acne.pt`` — optional single-class acne detector weights;
  - ``detector_dark_circle.pt`` — optional single-class dark-circle weights;
  - ``detectors.json`` — metadata with per-detector ``model_version`` entries,
    for example ``{"detectors": {"detector_dark_circle": {"model_version":
    "detector_dark_circle-2026-12-20"}}}``. The legacy top-level
    ``{"model_version": "..."}`` field is also accepted.

A missing or unreadable weight file makes that detector report
``{"status": "unavailable"}``. No boxes are ever invented or substituted.
If a weight file exists but its metadata has no version, a version is derived
from the weight file's modified time (with a warning); the detector still
loads. This module uses CPU inference only and does not perform face detection.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_CONF_THRESHOLD = 0.30
DEFAULT_NMS_IOU = 0.50
DEFAULT_MAX_BOXES = 60

DETECTOR_FILES: dict[str, str] = {
    "acne": "detector_acne.pt",
    "dark_circle": "detector_dark_circle.pt",
}
DETECTORS_CONFIG_FILENAME = "detectors.json"


def _clamp(value: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    return min(max(value, minimum), maximum)


def normalize_xywh_to_top_left(
    cx: float, cy: float, w: float, h: float
) -> tuple[float, float, float, float] | None:
    """Convert a normalized Ultralytics center box to top-left ``x, y, w, h``.

    All values are clipped to the 0..1 image range. Invalid or degenerate
    boxes return ``None`` so callers skip them instead of fabricating geometry.
    """

    values = (float(cx), float(cy), float(w), float(h))
    if not all(np.isfinite(value) for value in values):
        return None

    _cx, _cy, width, height = values
    width = _clamp(width)
    height = _clamp(height)
    if width <= 0.0 or height <= 0.0:
        return None

    left = _clamp(_cx - width / 2.0)
    top = _clamp(_cy - height / 2.0)
    right = _clamp(_cx + width / 2.0)
    bottom = _clamp(_cy + height / 2.0)
    width = right - left
    height = bottom - top
    if width <= 0.0 or height <= 0.0:
        return None

    x = round(left, 6)
    y = round(top, 6)
    width = round(max(0.0, min(width, 1.0 - x)), 6)
    height = round(max(0.0, min(height, 1.0 - y)), 6)
    if width <= 0.0 or height <= 0.0 or x + width > 1.0 or y + height > 1.0:
        return None
    return (x, y, width, height)


def _to_numpy(value: Any) -> np.ndarray | None:
    if value is None:
        return None
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "numpy"):
        value = value.numpy()
    try:
        return np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError):
        return None


def _load_yolo_model(path: Path) -> Any:
    """Load one local Ultralytics YOLO checkpoint (no download attempted here)."""

    from ultralytics import YOLO

    return YOLO(str(path), task="detect")


class SkinDetector:
    """Loads and runs both optional detectors once per process on CPU."""

    def __init__(
        self,
        artifacts_dir: str | Path,
        *,
        conf_threshold: float = DEFAULT_CONF_THRESHOLD,
        iou_threshold: float = DEFAULT_NMS_IOU,
        max_boxes: int = DEFAULT_MAX_BOXES,
    ) -> None:
        if not 0.0 <= float(conf_threshold) <= 1.0:
            raise ValueError("conf_threshold must be between 0 and 1")
        if not 0.0 <= float(iou_threshold) <= 1.0:
            raise ValueError("iou_threshold must be between 0 and 1")
        if int(max_boxes) < 1:
            raise ValueError("max_boxes must be at least 1")

        self.artifacts_dir = Path(artifacts_dir)
        self.conf_threshold = float(conf_threshold)
        self.iou_threshold = float(iou_threshold)
        self.max_boxes = int(max_boxes)

        self.model_version: str | None = None
        self._versions: dict[str, str | None] = {
            name: None for name in DETECTOR_FILES
        }
        self._load_attempted = False
        self._models: dict[str, Any] = {}
        self._statuses: dict[str, str] = {
            name: "unavailable" for name in DETECTOR_FILES
        }
        self._errors: dict[str, str] = {}

    def load(self) -> None:
        """Load ``detectors.json`` and each available weight file exactly once."""

        if self._load_attempted:
            return
        self._load_attempted = True
        self._load_metadata()

        for name, filename in DETECTOR_FILES.items():
            path = self.artifacts_dir / filename
            if not path.is_file():
                self._statuses[name] = "unavailable"
                self._errors[name] = f"{filename} was not found at startup."
                logger.warning("Detector '%s' unavailable: %s not found", name, filename)
                continue
            if self._versions.get(name) is None:
                version = self._derive_version(name, path)
                self._versions[name] = version
                logger.warning(
                    "Detector '%s' has no model_version in %s; derived %s from %s "
                    "modified time",
                    name,
                    DETECTORS_CONFIG_FILENAME,
                    version,
                    filename,
                )
            try:
                self._models[name] = _load_yolo_model(path)
                self._statuses[name] = "available"
                self._errors.pop(name, None)
            except Exception as exc:  # noqa: BLE001 - unavailable is an explicit state
                self._models.pop(name, None)
                self._statuses[name] = "unavailable"
                self._errors[name] = (
                    f"{filename} could not be loaded: {type(exc).__name__}: {exc}"
                )
                logger.warning(
                    "Detector '%s' unavailable: %s could not be loaded (%s: %s)",
                    name,
                    filename,
                    type(exc).__name__,
                    exc,
                )

        available = [
            name for name, status in self._statuses.items() if status == "available"
        ]
        if self.model_version is None:
            for name in DETECTOR_FILES:
                if name in available and self._versions.get(name):
                    self.model_version = self._versions[name]
                    break
        logger.info(
            "Skin detectors at startup: available=%s; model_versions=%s; model_version=%s",
            available,
            self.model_versions,
            self.model_version,
        )

    def _load_metadata(self) -> None:
        path = self.artifacts_dir / DETECTORS_CONFIG_FILENAME
        if not path.is_file():
            logger.warning(
                "Detector metadata %s not found; model_version is unavailable",
                DETECTORS_CONFIG_FILENAME,
            )
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning(
                "Detector metadata could not be read (%s)", type(exc).__name__
            )
            return
        if not isinstance(data, Mapping):
            logger.warning(
                "%s does not contain a JSON object; model_version is unavailable",
                DETECTORS_CONFIG_FILENAME,
            )
            return

        # Legacy top-level version remains supported for older metadata files.
        version = data.get("model_version")
        if isinstance(version, str) and version.strip():
            self.model_version = version.strip()

        detector_entries = data.get("detectors")
        if not isinstance(detector_entries, Mapping):
            return
        for name in DETECTOR_FILES:
            entry = detector_entries.get(f"detector_{name}")
            if not isinstance(entry, Mapping):
                entry = detector_entries.get(name)
            if not isinstance(entry, Mapping):
                continue
            detected_version = entry.get("model_version")
            if isinstance(detected_version, str) and detected_version.strip():
                self._versions[name] = detected_version.strip()

    @staticmethod
    def _derive_version(name: str, weight_path: Path) -> str:
        """Derive a deterministic per-detector version from the weight file mtime."""

        try:
            modified = weight_path.stat().st_mtime
            modified_date = datetime.fromtimestamp(modified, tz=UTC).strftime("%Y-%m-%d")
        except OSError:
            modified_date = datetime.now(UTC).strftime("%Y-%m-%d")
        return f"detector_{name}-{modified_date}"

    @property
    def attempted(self) -> bool:
        return self._load_attempted

    @property
    def is_available(self) -> bool:
        return any(status == "available" for status in self._statuses.values())

    @property
    def model_versions(self) -> dict[str, str | None]:
        return dict(self._versions)

    @property
    def detector_statuses(self) -> dict[str, dict[str, str]]:
        return {name: self._status_entry(name) for name in DETECTOR_FILES}

    def _status_entry(self, name: str) -> dict[str, str]:
        entry = {"status": self._statuses[name]}
        version = self._versions.get(name)
        if self._statuses[name] == "available" and version:
            entry["model_version"] = version
        return entry

    @property
    def errors(self) -> dict[str, str]:
        return dict(self._errors)

    def _predict_one(
        self, name: str, model: Any, image_bgr: np.ndarray
    ) -> list[dict[str, Any]]:
        results = model.predict(
            source=image_bgr,
            conf=self.conf_threshold,
            iou=self.iou_threshold,
            max_det=self.max_boxes,
            device="cpu",
            verbose=False,
            save=False,
        )
        if results is None:
            return []
        if isinstance(results, (list, tuple)):
            result_list = list(results)
        else:
            result_list = [results]

        detections: list[dict[str, Any]] = []
        for result in result_list:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            xywhn = _to_numpy(getattr(boxes, "xywhn", None))
            conf = _to_numpy(getattr(boxes, "conf", None))
            if xywhn is None or conf is None:
                continue
            xywhn = np.asarray(xywhn, dtype=np.float64).reshape(-1, 4)
            conf = np.asarray(conf, dtype=np.float64).reshape(-1)
            count = min(len(xywhn), len(conf))
            for index in range(count):
                score = float(conf[index])
                if not np.isfinite(score) or score < self.conf_threshold:
                    continue
                score = _clamp(score)
                normalized = normalize_xywh_to_top_left(*xywhn[index])
                if normalized is None:
                    continue
                x, y, width, height = normalized
                detections.append(
                    {
                        "label": name,
                        "confidence": round(score, 6),
                        "x": x,
                        "y": y,
                        "w": width,
                        "h": height,
                    }
                )
        return detections

    def detect(self, image_bgr: np.ndarray) -> dict[str, Any]:
        """Run every loaded detector on a validated BGR image.

        Returns ``{"model_version", "detectors", "boxes"}`` where each box uses
        ``{"label", "confidence", "x", "y", "w", "h"}`` with normalized
        top-left coordinates. Boxes are sorted by confidence and capped.
        """

        if not self._load_attempted:
            self.load()
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            raise ValueError("image is empty")

        statuses: dict[str, dict[str, str]] = {
            name: self._status_entry(name) for name in DETECTOR_FILES
        }
        all_boxes: list[dict[str, Any]] = []

        for name, model in self._models.items():
            try:
                all_boxes.extend(self._predict_one(name, model, image_bgr))
            except Exception as exc:  # noqa: BLE001 - never fake detections on failure
                logger.warning(
                    "Detector '%s' inference failed (%s)", name, type(exc).__name__
                )
                statuses[name] = {"status": "unavailable"}

        all_boxes.sort(key=lambda box: (-box["confidence"], box["label"], box["x"], box["y"]))
        if len(all_boxes) > self.max_boxes:
            all_boxes = all_boxes[: self.max_boxes]

        return {
            "model_version": self.model_version,
            "model_versions": self.model_versions,
            "detectors": statuses,
            "boxes": all_boxes,
        }


__all__ = [
    "DEFAULT_CONF_THRESHOLD",
    "DEFAULT_MAX_BOXES",
    "DEFAULT_NMS_IOU",
    "DETECTORS_CONFIG_FILENAME",
    "DETECTOR_FILES",
    "SkinDetector",
    "normalize_xywh_to_top_left",
]
