"""User-reported skin profile schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.models.skin_profile import SkinType


class SkinProfileIn(BaseModel):
    skin_type: SkinType
    concerns: list[str] = Field(default_factory=list, max_length=20)
    ingredient_exclusions: list[str] = Field(default_factory=list, max_length=20)
    preferred_categories: list[str] = Field(default_factory=list, max_length=20)
    budget_max: float | None = Field(default=None, ge=0, le=1_000_000)
    routine_preference: str | None = Field(default=None, max_length=120)

    @field_validator(
        "concerns", "ingredient_exclusions", "preferred_categories", mode="before"
    )
    @classmethod
    def _clean_string_list(cls, value: object) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("Must be a list of strings")  # noqa: TRY004 - pydantic validator
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in value:
            if not isinstance(item, str):
                raise ValueError("List items must be strings")  # noqa: TRY004
            text = item.strip()
            if not text:
                raise ValueError("List items must not be empty")
            if len(text) > 60:
                raise ValueError("Each list item must be at most 60 characters")
            key = text.lower()
            if key not in seen:
                seen.add(key)
                cleaned.append(text)
        return cleaned

    @field_validator("routine_preference")
    @classmethod
    def _clean_routine_preference(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class SkinProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    skin_type: SkinType
    concerns: list[str]
    ingredient_exclusions: list[str]
    preferred_categories: list[str]
    budget_max: float | None
    routine_preference: str | None
    created_at: datetime
    updated_at: datetime
