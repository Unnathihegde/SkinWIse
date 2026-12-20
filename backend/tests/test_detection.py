"""Detection boxes: fake detector injection, missing weights, persistence, ownership."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.core.deps import get_detector
from backend.app.models import DetectedConcern
from backend.tests.utils import csrf_headers, register


def _good_png(width: int = 300, height: int = 300) -> bytes:
    import cv2
    import numpy as np

    rng = np.random.default_rng(17)
    array = rng.integers(40, 220, size=(height, width, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", array)
    assert ok
    return encoded.tobytes()


def _upload(client: TestClient, data: bytes | None = None, filename: str = "face.png"):
    return client.post(
        "/api/v1/analysis",
        files={"file": (filename, data or _good_png(), "image/png")},
        headers=csrf_headers(client),
    )


class FakeDetector:
    """Tiny deterministic detector injected through FastAPI dependency_overrides."""

    is_available = True
    model_version = "fake-detector-v1"

    def __init__(self) -> None:
        self.calls = 0

    def detect(self, image_bgr):
        self.calls += 1
        assert getattr(image_bgr, "ndim", 0) == 3
        return {
            "model_version": self.model_version,
            "detectors": {
                "acne": {"status": "available"},
                "dark_circle": {"status": "available"},
            },
            "boxes": [
                {
                    "label": "acne",
                    "confidence": 0.82,
                    "x": 0.10,
                    "y": 0.20,
                    "w": 0.15,
                    "h": 0.12,
                },
                {
                    "label": "dark_circle",
                    "confidence": 0.74,
                    "x": 0.30,
                    "y": 0.45,
                    "w": 0.20,
                    "h": 0.10,
                },
                {
                    "label": "acne",
                    "confidence": 0.55,
                    "x": 0.55,
                    "y": 0.60,
                    "w": 0.10,
                    "h": 0.10,
                },
            ],
        }


def test_fake_detector_response_shape_and_normalised_coordinates(app, client):
    fake = FakeDetector()
    app.dependency_overrides[get_detector] = lambda: fake
    register(client)

    response = _upload(client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["model_version"] is None
    assert body["findings"] == []
    assert body["classifier"]["status"] == "unavailable"
    assert body["classifier"]["findings"] == []

    detections = body["detections"]
    assert detections["status"] == "available"
    assert detections["model_version"] == "fake-detector-v1"
    assert detections["detectors"] == {
        "acne": {"status": "available"},
        "dark_circle": {"status": "available"},
    }
    assert detections["counts"] == {"acne": 2, "dark_circle": 1}
    assert detections["acne_count"] == 2
    assert detections["dark_circle_count"] == 1
    assert detections["message"] is None

    boxes = detections["boxes"]
    assert len(boxes) == 3
    assert [box["label"] for box in boxes] == ["acne", "dark_circle", "acne"]
    for box in boxes:
        assert set(box) == {"label", "confidence", "x", "y", "w", "h"}
        assert 0.0 <= box["confidence"] <= 1.0
        assert 0.0 <= box["x"] < 1.0
        assert 0.0 <= box["y"] < 1.0
        assert 0.0 < box["w"] <= 1.0
        assert 0.0 < box["h"] <= 1.0
        assert box["x"] + box["w"] <= 1.0 + 1e-6
        assert box["y"] + box["h"] <= 1.0 + 1e-6
    assert fake.calls == 1
    assert body["limitation_notice"]
    assert body["image_url"] == f"/api/v1/analysis/{body['id']}/image"

    # Detections are persisted with geometry and returned on later reads
    # without needing the detector dependency again.
    app.dependency_overrides.clear()
    fetched = client.get(f"/api/v1/analysis/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["detections"]["boxes"] == boxes
    listed = client.get("/api/v1/analysis")
    assert listed.status_code == 200
    assert listed.json()[0]["detections"]["counts"] == {"acne": 2, "dark_circle": 1}

    with app.state.session_factory() as db:
        rows = db.scalars(
            select(DetectedConcern).where(DetectedConcern.kind == "detection")
        ).all()
        assert len(rows) == 3
        assert all(row.x is not None and row.y is not None for row in rows)
        assert all(row.w is not None and row.h is not None for row in rows)
        assert {row.label for row in rows} == {"acne", "dark_circle"}


def test_detection_boxes_obey_analysis_ownership(app, client):
    fake = FakeDetector()
    app.dependency_overrides[get_detector] = lambda: fake
    register(client, "alice@example.com", "alice-long-password")
    created = _upload(client).json()
    analysis_id = created["id"]
    assert len(created["detections"]["boxes"]) == 3

    bob = TestClient(app)
    try:
        register(bob, "bob@example.com", "bob-long-password-123")
        assert bob.get("/api/v1/analysis").json() == []
        assert bob.get(f"/api/v1/analysis/{analysis_id}").status_code == 404
        assert bob.get(f"/api/v1/analysis/{analysis_id}/image").status_code == 404
        assert (
            bob.delete(
                f"/api/v1/analysis/{analysis_id}", headers=csrf_headers(bob)
            ).status_code
            == 404
        )
    finally:
        bob.close()

    assert client.get(f"/api/v1/analysis/{analysis_id}").status_code == 200


def test_missing_detector_weights_report_unavailable_without_boxes(app, client):
    detector = app.state.detector
    assert detector is not None
    assert detector.is_available is False
    assert detector.detector_statuses == {
        "acne": {"status": "unavailable"},
        "dark_circle": {"status": "unavailable"},
    }
    register(client)
    response = _upload(client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "model_unavailable"
    assert body["findings"] == []
    assert body["classifier"]["status"] == "unavailable"
    detections = body["detections"]
    assert detections["status"] == "unavailable"
    assert detections["detectors"] == {
        "acne": {"status": "unavailable"},
        "dark_circle": {"status": "unavailable"},
    }
    assert detections["boxes"] == []
    assert detections["counts"] == {"acne": 0, "dark_circle": 0}
    assert detections["acne_count"] == 0
    assert detections["dark_circle_count"] == 0
    assert "not available" in detections["message"].lower()
    assert body["image_url"]


def test_partial_detector_keeps_available_boxes_only(app, client):
    class PartialDetector(FakeDetector):
        def detect(self, image_bgr):
            result = super().detect(image_bgr)
            result["detectors"]["dark_circle"] = {"status": "unavailable"}
            return result

    app.dependency_overrides[get_detector] = lambda: PartialDetector()
    register(client)
    body = _upload(client).json()
    detections = body["detections"]
    assert detections["status"] == "partial"
    assert detections["counts"] == {"acne": 2, "dark_circle": 0}
    assert all(box["label"] == "acne" for box in detections["boxes"])
    assert "unavailable" in detections["message"].lower()
    assert "dark_circle" in detections["message"]


def test_corrupt_detector_weights_keep_app_running_and_log_real_error(
    tmp_path, monkeypatch, caplog
):
    from backend.app.core.config import Settings
    from backend.app.main import create_app
    from backend.tests.conftest import TEST_SECRET_KEY
    from ml.src.inference import detector as detector_module

    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "detector_dark_circle.pt").write_bytes(b"not a real checkpoint")

    def _fail(_path):
        raise RuntimeError("weights could not be parsed")

    monkeypatch.setattr(detector_module, "_load_yolo_model", _fail)
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'det.db').as_posix()}",
        secret_key=TEST_SECRET_KEY,
        cors_origins="http://testserver",
        upload_dir=str(tmp_path / "uploads"),
        ml_artifacts_dir=artifacts,
    )
    with caplog.at_level("INFO"):
        application = create_app(settings)
    try:
        detector = application.state.detector
        assert detector.is_available is False
        assert detector.detector_statuses == {
            "acne": {"status": "unavailable"},
            "dark_circle": {"status": "unavailable"},
        }
        assert "weights could not be parsed" in detector.errors["dark_circle"]
        assert "detector_dark_circle.pt" in caplog.text
        assert "weights could not be parsed" in caplog.text
    finally:
        application.state.engine.dispose()


def test_detector_dependency_override_is_not_real_files(app, client):
    # The default app fixture has no detector artifacts; overriding with a fake
    # proves tests do not depend on weights existing in ml/artifacts.
    fake = FakeDetector()
    app.dependency_overrides[get_detector] = lambda: fake
    register(client)
    response = _upload(client)
    assert response.status_code == 201
    assert response.json()["detections"]["boxes"]
    assert not Path(app.state.settings.ml_artifacts_dir).exists()
