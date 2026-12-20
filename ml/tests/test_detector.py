"""Optional YOLO detector layer: missing weights, metadata, box normalisation."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime

import numpy as np
import pytest

from ml.colab.train_detectors import _detector_model_version
from ml.src.inference import detector as detector_module
from ml.src.inference.detector import (
    DEFAULT_CONF_THRESHOLD,
    DEFAULT_MAX_BOXES,
    DEFAULT_NMS_IOU,
    SkinDetector,
    normalize_xywh_to_top_left,
)
from ml.src.inference.response import build_detection_result


class _NoBoxesModel:
    def predict(self, **kwargs):
        return []


def _write_dummy_weight(path) -> None:
    path.write_bytes(b"not a real checkpoint; loader is monkeypatched")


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


def test_detectors_json_per_detector_version_matches_colab_writer(tmp_path, monkeypatch):
    monkeypatch.setattr(detector_module, "_load_yolo_model", lambda _path: _NoBoxesModel())
    _write_dummy_weight(tmp_path / "detector_dark_circle.pt")
    generated_at = datetime(2026, 12, 20, 10, 11, 17, tzinfo=UTC)
    version = _detector_model_version("dark_circle", generated_at)
    assert version == "detector_dark_circle-2026-12-20"
    (tmp_path / "detectors.json").write_text(
        json.dumps(
            {
                "generated_at": generated_at.isoformat(),
                "detectors": {
                    "detector_acne": {"status": "not_trained", "model_version": None},
                    "detector_dark_circle": {
                        "status": "trained",
                        "model_version": version,
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    detector = SkinDetector(tmp_path)
    detector.load()

    assert detector.detector_statuses == {
        "acne": {"status": "unavailable"},
        "dark_circle": {"status": "available", "model_version": version},
    }
    assert detector.model_versions == {"acne": None, "dark_circle": version}
    assert detector.model_version == version
    result = detector.detect(_blank_image())
    assert result["detectors"]["dark_circle"]["model_version"] == version
    assert result["boxes"] == []


def test_missing_detector_version_is_derived_from_weight_mtime(
    tmp_path, monkeypatch, caplog
):
    monkeypatch.setattr(detector_module, "_load_yolo_model", lambda _path: _NoBoxesModel())
    weight_path = tmp_path / "detector_dark_circle.pt"
    _write_dummy_weight(weight_path)
    modified = datetime(2026, 1, 2, 12, 0, 0, tzinfo=UTC).timestamp()
    os.utime(weight_path, (modified, modified))
    # Same shape as the real metadata written by train_detectors.py, without a
    # per-detector model_version (older runs): the detector must still load.
    (tmp_path / "detectors.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-12-20T10:11:17+00:00",
                "detectors": {
                    "detector_acne": {"status": "not_trained", "metrics": None},
                    "detector_dark_circle": {
                        "status": "trained",
                        "weights": "detector_dark_circle.pt",
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    with caplog.at_level(logging.WARNING, logger="ml.src.inference.detector"):
        detector = SkinDetector(tmp_path)
        detector.load()

    assert detector.detector_statuses == {
        "acne": {"status": "unavailable"},
        "dark_circle": {
            "status": "available",
            "model_version": "detector_dark_circle-2026-01-02",
        },
    }
    assert detector.model_version == "detector_dark_circle-2026-01-02"
    assert any(
        "no model_version" in record.getMessage()
        and "derived detector_dark_circle-2026-01-02" in record.getMessage()
        for record in caplog.records
    )
    assert "does not contain a string model_version" not in caplog.text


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
