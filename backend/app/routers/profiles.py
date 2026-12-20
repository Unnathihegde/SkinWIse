"""Skin profile routes. Every query is scoped to the authenticated user."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.core.deps import CurrentUser, DbSession
from backend.app.core.errors import AppError
from backend.app.models.skin_profile import SkinProfile
from backend.app.schemas.profile import SkinProfileIn, SkinProfileOut
from backend.app.services import profiles as profile_service

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=SkinProfileOut)
def read_profile(current_user: CurrentUser, db: DbSession) -> SkinProfile:
    profile = profile_service.get_profile(db, current_user.id)
    if profile is None:
        raise AppError(404, "profile_not_found", "Profile not found")
    return profile


@router.put("", response_model=SkinProfileOut)
def put_profile(
    payload: SkinProfileIn, current_user: CurrentUser, db: DbSession
) -> SkinProfile:
    return profile_service.upsert_profile(db, current_user, payload)
