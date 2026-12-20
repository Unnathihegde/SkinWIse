"""Optional YOLO detector layer: missing weights, metadata, box normalisation."""

from __future__ import annotations

import json

import numpy as np
import pytest

from ml.src.inference.detector import (
    DEFAULT_CONF_THRESHOLD,
    DEFAULT_MAX_BOXES,
    DEFAULT_NMS_IOU,
    SkinDetector,
    normalize_xywh_to_top_left,
)
from ml.src.inference.response import build_detection_result


def _blank_image() -> np.ndarray:
    return np.zeros((64, 64, 3), dtype=np.uint8)


def test_defaults_match_configured_thresholds():
    assert DEFAULT_CONF_THRESHOLD == 0.30
    assert DEFAULT_NMS_IOU == 0.5
    assert DEFAULT_MAX_BOXES == 60


def test_missing_weights_report_unavailable_and_no_boxes(tmp_path):
    detector = SkinDetector(tmp_path)
    detector.load()

    assert detector.is_available is False
    assert detector.model_version is None
    assert detector.detector_statuses == {
        "acne": {"status": "unavailable"},
        "dark_circle": {"status": "unavailable"},
    }

    result = detector.detect(_blank_image())
    assert result["model_version"] is None
    assert result["detectors"] == {
        "acne": {"status": "unavailable"},
        "dark_circle": {"status": "unavailable"},
    }
    assert result["boxes"] == []


def test_detectors_json_model_version_is_read_without_weights(tmp_path):
    (tmp_path / "detectors.json").write_text(
        json.dumps({"model_version": "detector-test-v3"}), encoding="utf-8"
    )
    detector = SkinDetector(tmp_path)
    result = detector.detect(_blank_image())
    assert result["model_version"] == "detector-test-v3"
    assert result["boxes"] == []


def test_invalid_detector_settings_are_rejected(tmp_path):
    with pytest.raises(ValueError):
        SkinDetector(tmp_path, conf_threshold=1.5)
    with pytest.raises(ValueError):
        SkinDetector(tmp_path, iou_threshold=-0.1)
    with pytest.raises(ValueError):
        SkinDetector(tmp_path, max_boxes=0)


def test_normalize_xywh_to_top_left_converts_and_clamps():
    assert normalize_xywh_to_top_left(0.5, 0.5, 0.2, 0.4) == pytest.approx(
        (0.4, 0.3, 0.2, 0.4)
    )
    assert normalize_xywh_to_top_left(0.95, 0.95, 0.2, 0.2) == pytest.approx(
        (0.85, 0.85, 0.15, 0.15)
    )
    assert normalize_xywh_to_top_left(0.01, 0.01, 0.1, 0.1) == pytest.approx(
        (0.0, 0.0, 0.06, 0.06)
    )
    assert normalize_xywh_to_top_left(0.5, 0.5, 0.0, 0.2) is None
    assert normalize_xywh_to_top_left(float("nan"), 0.5, 0.2, 0.2) is None


def test_build_detection_result_filters_unavailable_and_invalid_boxes():
    result = build_detection_result(
        {
            "model_version": "fake-v1",
            "detectors": {
                "acne": {"status": "available"},
                "dark_circle": {"status": "unavailable"},
            },
            "boxes": [
                {
                    "label": "acne",
                    "confidence": 0.8,
                    "x": -0.1,
                    "y": 0.2,
                    "w": 0.3,
                    "h": 0.2,
                },
                {
                    "label": "dark_circle",
                    "confidence": 0.9,
                    "x": 0.1,
                    "y": 0.1,
                    "w": 0.2,
                    "h": 0.2,
                },
                {
                    "label": "acne",
                    "confidence": 0.4,
                    "x": 0.95,
                    "y": 0.95,
                    "w": 0.2,
                    "h": 0.2,
                },
                {"label": "acne", "confidence": 0.5, "x": 0.2, "y": 0.2, "w": 0, "h": 0.2},
                {"label": "other", "confidence": 0.9, "x": 0.1, "y": 0.1, "w": 0.1, "h": 0.1},
            ],
        }
    )
    assert result["status"] == "partial"
    assert result["counts"] == {"acne": 2, "dark_circle": 0}
    assert result["acne_count"] == 2
    assert result["dark_circle_count"] == 0
    assert len(result["boxes"]) == 2
    assert all(box["label"] == "acne" for box in result["boxes"])
    for box in result["boxes"]:
        assert 0.0 <= box["x"] <= 1.0
        assert 0.0 <= box["y"] <= 1.0
        assert box["x"] + box["w"] <= 1.0 + 1e-6
        assert box["y"] + box["h"] <= 1.0 + 1e-6
    assert "unavailable" in result["message"].lower()


def test_build_detection_result_unavailable_has_no_boxes():
    result = build_detection_result(None)
    assert result["status"] == "unavailable"
    assert result["boxes"] == []
    assert result["counts"] == {"acne": 0, "dark_circle": 0}
    assert result["message"]
