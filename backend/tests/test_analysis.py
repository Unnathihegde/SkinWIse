"""Analysis upload validation, image storage, ownership isolation, and deletion."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select

from backend.app.models import AnalysisImage, SkinAnalysis
from backend.tests.utils import csrf_headers, register


def _png_bytes(array: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".png", array)
    assert ok
    return encoded.tobytes()


def _good_image(width: int = 320, height: int = 320, level: int = 128) -> bytes:
    rng = np.random.default_rng(7)
    noise = rng.integers(-25, 26, size=(height, width, 3), dtype=np.int16)
    array = np.clip(level + noise, 0, 255).astype(np.uint8)
    return _png_bytes(array)


def _flat_image(level: int, width: int = 320, height: int = 320) -> bytes:
    return _png_bytes(np.full((height, width, 3), level, dtype=np.uint8))


def _upload(client: TestClient, data: bytes, filename: str = "photo.png", mime: str = "image/png"):
    return client.post(
        "/api/v1/analysis",
        files={"file": (filename, data, mime)},
        headers=csrf_headers(client),
    )


def test_upload_requires_auth_and_csrf(client):
    response = client.post(
        "/api/v1/analysis",
        files={"file": ("photo.png", _good_image(), "image/png")},
        headers=csrf_headers(client),
    )
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"

    register(client)
    missing = client.post(
        "/api/v1/analysis",
        files={"file": ("photo.png", _good_image(), "image/png")},
    )
    assert missing.status_code == 403
    assert missing.json()["code"] == "csrf_failed"


def test_valid_upload_stores_private_jpeg_and_returns_model_unavailable(app, client):
    user = register(client)
    response = _upload(client, _good_image(), "my-secret-name.png", "image/png")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "model_unavailable"
    assert body["model_version"] is None
    assert body["findings"] == []
    assert isinstance(body["quality_warnings"], list)
    assert body["limitation_notice"]
    assert body["id"] > 0

    upload_root = Path(app.state.settings.upload_dir)
    files = list((upload_root / user["id"]).iterdir())
    assert len(files) == 1
    stored = files[0]
    assert stored.suffix == ".jpg"
    assert "secret" not in stored.name.lower()
    assert stored.read_bytes().startswith(b"\xff\xd8")  # JPEG magic bytes

    with Image.open(stored) as image:
        assert image.format == "JPEG"
        assert len(image.getexif()) == 0

    with app.state.session_factory() as db:
        row = db.scalar(select(AnalysisImage))
        assert row is not None
        assert row.stored_path == f"{user['id']}/{stored.name}"
        assert row.content_type == "image/jpeg"
        assert row.width > 0 and row.height > 0 and row.byte_size > 0
        analysis = db.scalar(select(SkinAnalysis))
        assert analysis is not None
        assert analysis.user_id is not None


def test_exif_metadata_is_stripped_from_stored_image(app, client):
    register(client)
    exif = Image.Exif()
    exif[0x010F] = "TestCameraMake"
    exif[0x0110] = "TestCameraModel"
    buffer = BytesIO()
    image = Image.fromarray(
        np.random.default_rng(3).integers(40, 220, size=(320, 320, 3), dtype=np.uint8)
    )
    image.save(buffer, format="JPEG", exif=exif.tobytes())
    raw = buffer.getvalue()
    assert b"TestCameraMake" in raw or len(Image.open(BytesIO(raw)).getexif()) > 0

    response = _upload(client, raw, "camera.jpg", "image/jpeg")
    assert response.status_code == 201, response.text
    stored = next(Path(app.state.settings.upload_dir).rglob("*.jpg"))
    with Image.open(stored) as stored_image:
        assert len(stored_image.getexif()) == 0
    assert b"TestCameraMake" not in stored.read_bytes()


def test_invalid_upload_types_and_content_are_rejected(client):
    register(client)
    bad_ext = _upload(client, _good_image(), "notes.txt", "text/plain")
    assert bad_ext.status_code == 415
    assert bad_ext.json()["code"] == "unsupported_file_type"

    bad_mime = _upload(client, _good_image(), "photo.jpg", "application/pdf")
    assert bad_mime.status_code == 415

    non_image = _upload(client, b"this is definitely not an image", "photo.jpg", "image/jpeg")
    assert non_image.status_code == 400
    assert non_image.json()["code"] == "invalid_image"

    empty = _upload(client, b"", "photo.jpg", "image/jpeg")
    assert empty.status_code == 400


def test_oversized_upload_is_rejected(app, client, monkeypatch):
    register(client)
    monkeypatch.setattr(app.state.settings, "max_upload_mb", 1)
    big = b"\x00" * (1024 * 1024 + 10)
    response = _upload(client, big, "big.png", "image/png")
    assert response.status_code == 413
    assert response.json()["code"] == "upload_too_large"


def test_quality_warnings_for_blurry_dark_bright_and_small_images(client):
    register(client)

    blurry = _upload(client, _flat_image(128)).json()
    assert "image_blurry" in {warning["code"] for warning in blurry["quality_warnings"]}
    assert blurry["status"] == "model_unavailable"
    assert blurry["findings"] == []

    dark = _upload(client, _flat_image(5)).json()
    assert "image_too_dark" in {warning["code"] for warning in dark["quality_warnings"]}

    bright = _upload(client, _flat_image(250)).json()
    assert "image_too_bright" in {warning["code"] for warning in bright["quality_warnings"]}

    small = _upload(client, _good_image(width=120, height=120)).json()
    assert "image_too_small" in {warning["code"] for warning in small["quality_warnings"]}

    clean = _upload(client, _good_image()).json()
    assert clean["quality_warnings"] == []


def test_analysis_ownership_isolation_and_deletion(app, client):
    register(client, "alice@example.com", "alice-long-password")
    created = _upload(client, _good_image()).json()
    analysis_id = created["id"]
    stored_file = next(Path(app.state.settings.upload_dir).rglob("*.jpg"))
    assert stored_file.is_file()

    listed = client.get("/api/v1/analysis")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == analysis_id

    fetched = client.get(f"/api/v1/analysis/{analysis_id}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == analysis_id

    image = client.get(f"/api/v1/analysis/{analysis_id}/image")
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/jpeg")
    assert image.content.startswith(b"\xff\xd8")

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
        assert bob.get(f"/api/v1/analysis/{analysis_id}/image").status_code == 404
    finally:
        bob.close()

    # Deletion needs CSRF and removes both the row and the stored file.
    blocked = client.delete(f"/api/v1/analysis/{analysis_id}")
    assert blocked.status_code == 403
    assert stored_file.is_file()

    deleted = client.delete(
        f"/api/v1/analysis/{analysis_id}", headers=csrf_headers(client)
    )
    assert deleted.status_code == 204
    assert not stored_file.exists()
    assert client.get(f"/api/v1/analysis/{analysis_id}").status_code == 404

    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(SkinAnalysis)) == 0
        assert db.scalar(select(func.count()).select_from(AnalysisImage)) == 0


def test_account_deletion_removes_analysis_and_upload_directory(app, client):
    user = register(client)
    assert _upload(client, _good_image()).status_code == 201
    user_dir = Path(app.state.settings.upload_dir) / user["id"]
    assert user_dir.is_dir()

    deleted = client.delete("/api/v1/users/me", headers=csrf_headers(client))
    assert deleted.status_code == 204
    assert not user_dir.exists()
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(SkinAnalysis)) == 0
