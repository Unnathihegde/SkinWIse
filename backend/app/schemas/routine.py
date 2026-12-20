"""Skincare routine request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RoutineStepIn(BaseModel):
    product_id: int | None = None
    category: str = Field(min_length=1, max_length=64)
    note: str | None = Field(default=None, max_length=500)

    @field_validator("category", mode="before")
    @classmethod
    def _clean_category(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("category is required")
        return value.strip()

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class RoutineCreate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    time_of_day: Literal["morning", "evening"]
    steps: list[RoutineStepIn] = Field(default_factory=list, max_length=50)

    @model_validator(mode="before")
    @classmethod
    def _accept_period_alias(cls, data: object) -> object:
        if isinstance(data, dict) and "time_of_day" not in data and "period" in data:
            data = {**data, "time_of_day": data["period"]}
        return data

    @field_validator("time_of_day", mode="before")
    @classmethod
    def _normalize_time_of_day(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("time_of_day must be morning or evening")  # noqa: TRY004
        normalized = value.strip().lower()
        if normalized not in {"morning", "evening"}:
            raise ValueError("time_of_day must be morning or evening")
        return normalized

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("name must be a string")  # noqa: TRY004 - pydantic validator
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped


class RoutineUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    time_of_day: Literal["morning", "evening"] | None = None
    steps: list[RoutineStepIn] | None = Field(default=None, max_length=50)

    @model_validator(mode="before")
    @classmethod
    def _accept_period_alias(cls, data: object) -> object:
        if isinstance(data, dict) and "time_of_day" not in data and "period" in data:
            data = {**data, "time_of_day": data["period"]}
        return data

    @field_validator("time_of_day", mode="before")
    @classmethod
    def _normalize_time_of_day(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("time_of_day must be morning or evening")  # noqa: TRY004
        normalized = value.strip().lower()
        if normalized not in {"morning", "evening"}:
            raise ValueError("time_of_day must be morning or evening")
        return normalized

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("name must be a string")  # noqa: TRY004 - pydantic validator
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped


class RoutineStepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int | None
    category: str
    step_order: int
    note: str | None = None


class RoutineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    time_of_day: str
    steps: list[RoutineStepOut]
    created_at: datetime
    updated_at: datetime
