"""Shared pytest fixtures. Each test gets a fresh temp SQLite database and app."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.core.database import Base
from backend.app.main import create_app

TEST_SECRET_KEY = "test-secret-key-at-least-32-characters-long-0123456789"


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        secret_key=TEST_SECRET_KEY,
        access_ttl_min=15,
        refresh_ttl_days=7,
        cors_origins="http://testserver",
        cookie_secure=False,
        upload_dir=str(tmp_path / "uploads"),
        max_upload_mb=8,
        # Isolate tests from any real checkpoint in ml/artifacts so the
        # model_unavailable path is deterministic.
        ml_artifacts_dir=tmp_path / "artifacts",
    )


@pytest.fixture()
def app(settings: Settings) -> Iterator[FastAPI]:
    application = create_app(settings)
    Base.metadata.create_all(application.state.engine)
    yield application
    Base.metadata.drop_all(application.state.engine)
    application.state.engine.dispose()


@pytest.fixture()
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
