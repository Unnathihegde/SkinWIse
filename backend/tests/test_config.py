"""Environment-driven settings and startup safety checks."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.app.core.config import (
    DEFAULT_SECRET_KEY,
    EXAMPLE_SECRET_KEY,
    Settings,
)
from backend.app.main import create_app

ENV_KEYS = (
    "APP_ENV",
    "DATABASE_URL",
    "SECRET_KEY",
    "ACCESS_TTL_MIN",
    "REFRESH_TTL_DAYS",
    "CORS_ORIGINS",
    "COOKIE_SECURE",
    "UPLOAD_DIR",
    "MAX_UPLOAD_MB",
)


@pytest.fixture()
def clean_env(monkeypatch):
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_defaults_are_development_friendly(clean_env):
    settings = Settings(_env_file=None)
    assert settings.app_env == "development"
    assert settings.database_url == "sqlite:///./skinwise.db"
    assert settings.secret_key == DEFAULT_SECRET_KEY
    assert settings.access_ttl_min == 15
    assert settings.refresh_ttl_days == 7
    assert settings.max_upload_mb == 8
    assert "http://localhost:5500" in settings.cors_origin_list


def test_settings_read_environment_variables(clean_env, monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./from-env.db")
    monkeypatch.setenv("SECRET_KEY", "s" * 48)
    monkeypatch.setenv("ACCESS_TTL_MIN", "5")
    monkeypatch.setenv("REFRESH_TTL_DAYS", "30")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5500, http://127.0.0.1:5500")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("UPLOAD_DIR", "private-uploads")
    monkeypatch.setenv("MAX_UPLOAD_MB", "12")

    settings = Settings(_env_file=None)
    assert settings.app_env == "test"
    assert settings.database_url == "sqlite:///./from-env.db"
    assert settings.access_ttl_min == 5
    assert settings.refresh_ttl_days == 30
    assert settings.cors_origin_list == [
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ]
    assert settings.cookie_secure is True
    assert settings.upload_dir == "private-uploads"
    assert settings.max_upload_mb == 12


@pytest.mark.parametrize(
    "url",
    [
        "postgres://user:pass@localhost:5432/skinwise",
        "postgresql://user:pass@localhost:5432/skinwise",
        "postgresql+psycopg://user:pass@localhost:5432/skinwise",
    ],
)
def test_postgres_urls_normalise_to_installed_psycopg_driver(url):
    settings = Settings(_env_file=None, database_url=url)
    assert settings.database_url == "postgresql+psycopg://user:pass@localhost:5432/skinwise"


def test_unsupported_database_url_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="mysql://localhost/skinwise")


@pytest.mark.parametrize("secret_key", [DEFAULT_SECRET_KEY, EXAMPLE_SECRET_KEY, "too-short"])
def test_production_refuses_default_or_weak_secret_key(clean_env, secret_key):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", secret_key=secret_key)


def test_production_refuses_startup_with_default_secret_from_environment(
    clean_env, monkeypatch
):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", DEFAULT_SECRET_KEY)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    with pytest.raises(ValidationError):
        create_app()


def test_production_accepts_strong_secret_key(clean_env):
    settings = Settings(
        _env_file=None,
        app_env="production",
        secret_key="k" * 48,
        cookie_secure=True,
    )
    assert settings.app_env == "production"
    assert settings.cookie_secure is True


@pytest.mark.parametrize(
    "origins",
    ["*", "http://localhost:5173,*", " , "],
)
def test_cors_origin_wildcard_or_empty_is_rejected(origins):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=origins)
