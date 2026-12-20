"""Authentication business logic: users, access tokens, refresh-token rotation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.database import utcnow
from backend.app.core.errors import AppError
from backend.app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    verify_dummy_password,
    verify_password,
)
from backend.app.models.refresh_token import RefreshToken
from backend.app.models.user import User

INVALID_CREDENTIALS_DETAIL = "Invalid email or password"
INVALID_REFRESH_DETAIL = "Invalid or expired refresh token"


def _as_utc(value: datetime) -> datetime:
    # SQLite drops timezone information; treat stored values as UTC.
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def register_user(db: Session, email: str, password: str) -> User:
    existing_id = db.scalar(select(User.id).where(User.email == email))
    if existing_id is not None:
        raise AppError(409, "email_taken", "An account with this email already exists")

    user = User(email=email, password_hash=hash_password(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists") from None
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        # Equalize timing with the wrong-password path and return the same error.
        verify_dummy_password(password)
        raise AppError(401, "invalid_credentials", INVALID_CREDENTIALS_DETAIL)

    if not verify_password(password, user.password_hash):
        raise AppError(401, "invalid_credentials", INVALID_CREDENTIALS_DETAIL)

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        db.commit()
    return user


def _new_refresh_token(db: Session, user: User, settings: Settings) -> str:
    raw_token = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_token),
            expires_at=utcnow() + timedelta(days=settings.refresh_ttl_days),
        )
    )
    return raw_token


def start_session(db: Session, user: User, settings: Settings) -> tuple[str, str]:
    """Create a refresh token row and an access JWT. Returns (access, raw_refresh)."""
    raw_refresh = _new_refresh_token(db, user, settings)
    db.commit()
    return create_access_token(str(user.id), settings), raw_refresh


def _revoke_all_active_refresh_tokens(db: Session, user_id, now: datetime) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def rotate_refresh_token(
    db: Session, raw_refresh: str, settings: Settings
) -> tuple[User, str, str]:
    """Validate and rotate a refresh token.

    Reuse of an already-revoked token revokes every active refresh token for that
    user (theft/replay response). Returns (user, new_access, new_raw_refresh).
    """
    now = utcnow()
    token_hash = hash_refresh_token(raw_refresh)
    row = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )

    if row is None:
        raise AppError(401, "invalid_refresh_token", INVALID_REFRESH_DETAIL)

    if row.revoked_at is not None:
        # Reuse of a rotated/logged-out token: revoke the whole token family.
        _revoke_all_active_refresh_tokens(db, row.user_id, now)
        db.commit()
        raise AppError(401, "invalid_refresh_token", INVALID_REFRESH_DETAIL)

    if _as_utc(row.expires_at) <= now:
        row.revoked_at = now
        db.commit()
        raise AppError(401, "invalid_refresh_token", INVALID_REFRESH_DETAIL)

    user = db.get(User, row.user_id)
    if user is None:
        row.revoked_at = now
        db.commit()
        raise AppError(401, "invalid_refresh_token", INVALID_REFRESH_DETAIL)

    row.revoked_at = now
    new_raw_refresh = _new_refresh_token(db, user, settings)
    db.commit()
    return user, create_access_token(str(user.id), settings), new_raw_refresh


def revoke_refresh_token(db: Session, raw_refresh: str | None) -> None:
    """Revoke the presented refresh token (if it exists and is still active)."""
    if not raw_refresh:
        return
    row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_refresh))
    )
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()
        db.commit()
