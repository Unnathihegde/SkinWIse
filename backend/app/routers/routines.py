"""Skincare routine CRUD endpoints with ownership enforcement."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.deps import get_current_user, require_csrf
from ..core.errors import AppError
from ..models import User
from ..schemas.routine import RoutineCreate, RoutineOut, RoutineUpdate
from ..services import routine_service

router = APIRouter(prefix="/routines", tags=["routines"])

ReadUser = Annotated[User, Depends(get_current_user)]
WriteUser = Annotated[User, Depends(require_csrf)]
DbSession = Annotated[Session, Depends(get_db)]


def _get_owned_or_404(db: Session, user: User, routine_id: int):
    routine = routine_service.get_routine(db, user.id, routine_id)
    if routine is None:
        raise AppError(404, "routine_not_found", "Routine not found.")
    return routine


@router.get("", response_model=list[RoutineOut])
def list_routines_endpoint(
    user: ReadUser,
    db: DbSession,
) -> list[RoutineOut]:
    return [
        routine_service.serialize_routine(routine)
        for routine in routine_service.list_routines(db, user.id)
    ]


@router.post("", response_model=RoutineOut, status_code=status.HTTP_201_CREATED)
def create_routine_endpoint(
    payload: RoutineCreate,
    user: WriteUser,
    db: DbSession,
) -> RoutineOut:
    try:
        routine = routine_service.create_routine(db, user, payload)
    except routine_service.InvalidRoutineError as exc:
        raise AppError(422, "validation_error", str(exc)) from exc
    return routine_service.serialize_routine(routine)


@router.get("/{routine_id}", response_model=RoutineOut)
def get_routine_endpoint(
    routine_id: int,
    user: ReadUser,
    db: DbSession,
) -> RoutineOut:
    routine = _get_owned_or_404(db, user, routine_id)
    return routine_service.serialize_routine(routine)


@router.put("/{routine_id}", response_model=RoutineOut)
def update_routine_endpoint(
    routine_id: int,
    payload: RoutineUpdate,
    user: WriteUser,
    db: DbSession,
) -> RoutineOut:
    routine = _get_owned_or_404(db, user, routine_id)
    try:
        updated = routine_service.update_routine(db, routine, payload)
    except routine_service.InvalidRoutineError as exc:
        raise AppError(422, "validation_error", str(exc)) from exc
    return routine_service.serialize_routine(updated)


@router.patch("/{routine_id}", response_model=RoutineOut)
def patch_routine_endpoint(
    routine_id: int,
    payload: RoutineUpdate,
    user: WriteUser,
    db: DbSession,
) -> RoutineOut:
    routine = _get_owned_or_404(db, user, routine_id)
    try:
        updated = routine_service.update_routine(db, routine, payload)
    except routine_service.InvalidRoutineError as exc:
        raise AppError(422, "validation_error", str(exc)) from exc
    return routine_service.serialize_routine(updated)


@router.delete("/{routine_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_routine_endpoint(
    routine_id: int,
    user: WriteUser,
    db: DbSession,
) -> Response:
    routine = _get_owned_or_404(db, user, routine_id)
    routine_service.delete_routine(db, routine)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
