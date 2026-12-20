"""Skincare routine CRUD with ownership enforcement."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Product, RoutineItem, SkincareRoutine, User
from ..schemas.routine import (
    RoutineCreate,
    RoutineOut,
    RoutineStepIn,
    RoutineStepOut,
    RoutineUpdate,
)


class InvalidRoutineError(Exception):
    pass


def _routine_statement():
    return select(SkincareRoutine).options(selectinload(SkincareRoutine.items))


def serialize_routine(routine: SkincareRoutine) -> RoutineOut:
    steps = [
        RoutineStepOut(
            id=item.id,
            product_id=item.product_id,
            category=item.category,
            step_order=item.step_order,
            note=item.note,
        )
        for item in sorted(routine.items, key=lambda item: item.step_order)
    ]
    return RoutineOut(
        id=routine.id,
        name=routine.name,
        time_of_day=routine.time_of_day,
        steps=steps,
        created_at=routine.created_at,
        updated_at=routine.updated_at,
    )


def _validate_steps(db: Session, steps: list[RoutineStepIn]) -> None:
    product_ids = {step.product_id for step in steps if step.product_id is not None}
    if not product_ids:
        return
    found = set(
        db.scalars(select(Product.id).where(Product.id.in_(product_ids))).all()
    )
    missing = sorted(product_ids - found)
    if missing:
        raise InvalidRoutineError(
            "Unknown product_id(s): " + ", ".join(str(item) for item in missing)
        )


def _build_items(steps: list[RoutineStepIn]) -> list[RoutineItem]:
    return [
        RoutineItem(
            product_id=step.product_id,
            category=step.category,
            note=step.note,
            step_order=index,
        )
        for index, step in enumerate(steps, start=1)
    ]


def list_routines(db: Session, user_id: uuid.UUID) -> list[SkincareRoutine]:
    statement = (
        _routine_statement()
        .where(SkincareRoutine.user_id == user_id)
        .order_by(SkincareRoutine.created_at.desc(), SkincareRoutine.id.desc())
    )
    return list(db.scalars(statement).unique().all())


def get_routine(
    db: Session, user_id: uuid.UUID, routine_id: int
) -> SkincareRoutine | None:
    statement = _routine_statement().where(
        SkincareRoutine.id == routine_id, SkincareRoutine.user_id == user_id
    )
    return db.scalars(statement).unique().one_or_none()


def create_routine(
    db: Session, user: User, payload: RoutineCreate
) -> SkincareRoutine:
    _validate_steps(db, payload.steps)
    name = payload.name or f"{payload.time_of_day.title()} routine"
    routine = SkincareRoutine(
        user_id=user.id,
        name=name,
        time_of_day=payload.time_of_day,
        items=_build_items(payload.steps),
    )
    db.add(routine)
    db.commit()
    loaded = get_routine(db, user.id, routine.id)
    if loaded is None:  # pragma: no cover - defensive
        raise InvalidRoutineError("Routine could not be saved.")
    return loaded


def update_routine(
    db: Session, routine: SkincareRoutine, payload: RoutineUpdate
) -> SkincareRoutine:
    if payload.steps is not None:
        _validate_steps(db, payload.steps)
        routine.items.clear()
        routine.items.extend(_build_items(payload.steps))
    if payload.name is not None:
        routine.name = payload.name
    if payload.time_of_day is not None:
        routine.time_of_day = payload.time_of_day
    db.commit()
    loaded = get_routine(db, routine.user_id, routine.id)
    if loaded is None:  # pragma: no cover - defensive
        raise InvalidRoutineError("Routine could not be saved.")
    return loaded


def delete_routine(db: Session, routine: SkincareRoutine) -> None:
    db.delete(routine)
    db.commit()
