"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]

DEFAULT_SECRET_KEY = "dev-only-insecure-secret-key-change-me"
EXAMPLE_SECRET_KEY = "replace-with-a-long-random-secret"
_INSECURE_EXAMPLE_KEYS = {
    EXAMPLE_SECRET_KEY,
    "replace-with-output-of-python-secrets-token_urlsafe-48",
}


class Settings(BaseSettings):
    """Runtime settings. Values can be overridden with environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "SkinWise API"
    api_v1_prefix: str = "/api/v1"
    app_env: str = "development"
    database_url: str = "sqlite:///./skinwise.db"
    secret_key: str = DEFAULT_SECRET_KEY
    access_ttl_min: int = 15
    refresh_ttl_days: int = 7
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5500,http://127.0.0.1:5500"
    )
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    auth_cookie_name: str = "access_token"
    refresh_cookie_name: str = "refresh_token"
    csrf_cookie_name: str = "csrf_token"

    upload_dir: str = "uploads"
    max_upload_mb: int = 8
    upload_rate_limit_per_minute: int = 20

    ml_artifacts_dir: Path = REPO_ROOT / "ml" / "artifacts"
    detector_conf_threshold: float = 0.30
    detector_iou_threshold: float = 0.5
    detector_max_boxes: int = 60

    @field_validator("app_env")
    @classmethod
    def normalize_app_env(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"development", "test", "production"}:
            raise ValueError("APP_ENV must be development, test, or production")
        return normalized

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        url = value.strip()
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        if url.startswith(("sqlite://", "postgresql+psycopg://")):
            return url
        raise ValueError("DATABASE_URL must be a SQLite or PostgreSQL (psycopg) URL")

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        raw = value.strip()
        if not raw:
            raise ValueError("CORS_ORIGINS must list at least one explicit origin")
        parts = [part.strip() for part in raw.split(",")]
        if any(not part for part in parts):
            raise ValueError("CORS_ORIGINS contains an empty origin")
        cleaned: list[str] = []
        for origin in parts:
            if "*" in origin:
                raise ValueError("CORS_ORIGINS must not contain wildcards")
            parsed = urlparse(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError(f"Invalid CORS origin: {origin}")
            cleaned.append(origin)
        return ",".join(cleaned)

    @model_validator(mode="after")
    def validate_production_safety(self) -> Settings:
        if self.app_env == "production":
            if (
                self.secret_key in {DEFAULT_SECRET_KEY, *_INSECURE_EXAMPLE_KEYS}
                or len(self.secret_key) < 32
            ):
                raise ValueError("SECRET_KEY must be a strong random value in production")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [part.strip() for part in self.cors_origins.split(",") if part.strip()]

    @property
    def upload_path(self) -> Path:
        return Path(self.upload_dir)

    @property
    def jwt_secret(self) -> str:
        return self.secret_key

    @property
    def access_token_minutes(self) -> int:
        return self.access_ttl_min


@lru_cache
def get_settings() -> Settings:
    return Settings()
