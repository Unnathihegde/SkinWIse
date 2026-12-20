"""Rule-based recommendation endpoint."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.deps import get_current_user
from ..models import SkinProfile, User
from ..schemas.recommendation import RecommendationResponse
from ..services.recommendation_service import generate_recommendations

router = APIRouter(prefix="/recommendations", tags=["recommendations"])

ReadUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=RecommendationResponse)
def get_recommendations(
    user: ReadUser,
    db: DbSession,
    concerns: Annotated[list[str] | None, Query()] = None,
    exclude: Annotated[list[str] | None, Query()] = None,
    brand: Annotated[str | None, Query(max_length=160)] = None,
    category: Annotated[str | None, Query(max_length=64)] = None,
) -> RecommendationResponse:
    profile = db.scalar(select(SkinProfile).where(SkinProfile.user_id == user.id))
    return generate_recommendations(
        db,
        user,
        profile,
        ticked_concerns=concerns,
        excluded_ingredients=exclude,
        brand_filter=brand,
        category_filter=category,
    )
