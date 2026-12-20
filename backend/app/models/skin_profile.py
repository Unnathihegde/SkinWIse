"""User-reported skin profile model."""

from __future__ import annotations

import uuid
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import JSON, ForeignKey, Numeric, String, Uuid
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.models.user import User


class SkinType(str, Enum):
    dry = "dry"
    oily = "oily"
    combination = "combination"
    normal = "normal"
    sensitive = "sensitive"
    unsure = "unsure"


class SkinProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "skin_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    skin_type: Mapped[SkinType] = mapped_column(
        SAEnum(
            SkinType,
            name="skin_type",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    concerns: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    ingredient_exclusions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    preferred_categories: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    budget_max: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    routine_preference: Mapped[str | None] = mapped_column(String(120), nullable=True)

    user: Mapped[User] = relationship(back_populates="profile")
