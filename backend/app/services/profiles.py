"""Skin profile persistence scoped to the authenticated user."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.skin_profile import SkinProfile
from backend.app.models.user import User
from backend.app.schemas.profile import SkinProfileIn


def get_profile(db: Session, user_id: uuid.UUID) -> SkinProfile | None:
    return db.scalar(select(SkinProfile).where(SkinProfile.user_id == user_id))


def upsert_profile(db: Session, user: User, payload: SkinProfileIn) -> SkinProfile:
    profile = get_profile(db, user.id)
    budget = Decimal(str(payload.budget_max)) if payload.budget_max is not None else None

    if profile is None:
        profile = SkinProfile(
            user_id=user.id,
            skin_type=payload.skin_type,
            concerns=list(payload.concerns),
            ingredient_exclusions=list(payload.ingredient_exclusions),
            preferred_categories=list(payload.preferred_categories),
            budget_max=budget,
            routine_preference=payload.routine_preference,
        )
        db.add(profile)
    else:
        profile.skin_type = payload.skin_type
        profile.concerns = list(payload.concerns)
        profile.ingredient_exclusions = list(payload.ingredient_exclusions)
        profile.preferred_categories = list(payload.preferred_categories)
        profile.budget_max = budget
        profile.routine_preference = payload.routine_preference

    db.commit()
    db.refresh(profile)
    return profile
