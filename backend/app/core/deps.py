"""Authentication, CSRF, and settings dependencies."""

from __future__ import annotations

import hmac
import math
import uuid
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from ..models import User
from .config import Settings
from .database import get_db
from .errors import AppError
from .security import decode_access_token


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_detector(request: Request):
    """Return the optional YOLO detector layer; overridable in tests."""

    return getattr(request.app.state, "detector", None)


def get_current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    token = request.cookies.get(settings.auth_cookie_name)
    if not token:
        raise AppError(401, "not_authenticated", "Authentication required")
    payload = decode_access_token(token, settings)
    if payload is None:
        raise AppError(401, "invalid_token", "Invalid or expired session")
    try:
        user_id = uuid.UUID(str(payload["sub"]))
        user = db.get(User, user_id)
    except (ValueError, TypeError):
        user = None
    if user is None:
        raise AppError(401, "invalid_token", "Invalid or expired session")
    request.state.auth_payload = payload
    return user


def require_csrf_only(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> None:
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    if (
        not csrf_token
        or not cookie_token
        or not hmac.compare_digest(csrf_token, cookie_token)
    ):
        raise AppError(403, "csrf_failed", "CSRF validation failed")


def require_csrf(
    user: Annotated[User, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf_only)],
) -> User:
    """Require an authenticated session and a valid CSRF double-submit token."""

    return user


def auth_rate_limit(request: Request) -> None:
    """Limit /auth/register and /auth/login to 10 requests/minute per IP and path."""
    limiter = request.app.state.rate_limiter
    client_host = request.client.host if request.client else "unknown"
    key = f"{request.url.path}:{client_host}"
    allowed, retry_after = limiter.check(key)
    if not allowed:
        raise AppError(
            429,
            "rate_limited",
            "Too many requests. Please try again later.",
            headers={"Retry-After": str(max(1, math.ceil(retry_after)))},
        )


def upload_rate_limit(request: Request) -> None:
    """Rate-limit analysis uploads per client IP."""
    limiter = request.app.state.upload_rate_limiter
    client_host = request.client.host if request.client else "unknown"
    allowed, retry_after = limiter.check(f"upload:{client_host}")
    if not allowed:
        raise AppError(
            429,
            "rate_limited",
            "Too many uploads. Please try again later.",
            headers={"Retry-After": str(max(1, math.ceil(retry_after)))},
        )


CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
