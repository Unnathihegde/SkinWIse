"""Backend inference layer: missing checkpoint and real checkpoint behaviour."""

from __future__ import annotations

import json
from collections.abc import Iterator

import cv2
import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.core.database import Base
from backend.app.main import create_app
from backend.tests.conftest import TEST_SECRET_KEY
from backend.tests.utils import csrf_headers, register
from ml.src.inference.model_loader import SmallCNN


def _good_png() -> bytes:
    rng = np.random.default_rng(11)
    array = rng.integers(40, 220, size=(300, 300, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", array)
    assert ok
    return encoded.tobytes()


def _make_artifacts(tmp_path):
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    torch.manual_seed(0)
    model = SmallCNN(num_classes=3).eval()
    torch.save({"state_dict": model.state_dict()}, artifacts / "model.pt")
    (artifacts / "labels.json").write_text(
        json.dumps({"labels": ["dryness", "redness", "texture"]}), encoding="utf-8"
    )
    (artifacts / "config.json").write_text(
        json.dumps({"arch": "smallcnn", "model_version": "test-model-v1", "image_size": 32}),
        encoding="utf-8",
    )
    return artifacts


@pytest.fixture()
def checkpoint_client(tmp_path) -> Iterator[tuple[TestClient, object]]:
    artifacts = _make_artifacts(tmp_path)
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'ckpt.db').as_posix()}",
        secret_key=TEST_SECRET_KEY,
        cors_origins="http://testserver",
        upload_dir=str(tmp_path / "uploads"),
        ml_artifacts_dir=artifacts,
    )
    application = create_app(settings)
    Base.metadata.create_all(application.state.engine)
    with TestClient(application) as client:
        yield client, application
    Base.metadata.drop_all(application.state.engine)
    application.state.engine.dispose()


def test_checkpoint_is_loaded_once_and_returns_top_three_findings(checkpoint_client):
    client, application = checkpoint_client
    assert application.state.classifier.is_available is True
    assert application.state.classifier.model_version == "test-model-v1"

    register(client)
    response = client.post(
        "/api/v1/analysis",
        files={"file": ("face.png", _good_png(), "image/png")},
        headers=csrf_headers(client),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["model_version"] == "test-model-v1"
    findings = body["findings"]
    assert len(findings) == 3
    assert [item["rank"] for item in findings] == [1, 2, 3]
    assert {item["label"] for item in findings} <= {"dryness", "redness", "texture"}
    for item in findings:
        assert 0.0 <= item["confidence"] <= 1.0
    assert sum(item["confidence"] for item in findings) == pytest.approx(1.0, abs=1e-3)
    assert body["classifier"]["status"] == "available"
    assert body["classifier"]["findings"] == findings
    assert body["detections"]["status"] == "unavailable"
    assert body["detections"]["boxes"] == []
    assert body["quality_warnings"] == []
    assert body["limitation_notice"]


def test_corrupt_checkpoint_reports_model_unavailable_without_predictions(tmp_path):
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "model.pt").write_bytes(b"not a real checkpoint")
    (artifacts / "labels.json").write_text(json.dumps(["dryness"]), encoding="utf-8")
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'bad.db').as_posix()}",
        secret_key=TEST_SECRET_KEY,
        cors_origins="http://testserver",
        upload_dir=str(tmp_path / "uploads"),
        ml_artifacts_dir=artifacts,
    )
    application = create_app(settings)
    Base.metadata.create_all(application.state.engine)
    try:
        assert application.state.classifier.is_available is False
        with TestClient(application) as client:
            register(client)
            response = client.post(
                "/api/v1/analysis",
                files={"file": ("face.png", _good_png(), "image/png")},
                headers=csrf_headers(client),
            )
            assert response.status_code == 201, response.text
            body = response.json()
            assert body["status"] == "model_unavailable"
            assert body["model_version"] is None
            assert body["findings"] == []
            assert body["classifier"]["status"] == "unavailable"
            assert body["detections"]["status"] == "unavailable"
            assert body["detections"]["boxes"] == []
    finally:
        Base.metadata.drop_all(application.state.engine)
        application.state.engine.dispose()
