"""Analysis upload, listing, retrieval, image streaming, and deletion."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..core.config import Settings
from ..core.database import get_db
from ..core.deps import (
    get_app_settings,
    get_current_user,
    get_detector,
    require_csrf,
    upload_rate_limit,
)
from ..core.errors import AppError
from ..models import User
from ..schemas.analysis import AnalysisResponse
from ..services import analysis_service

router = APIRouter(prefix="/analysis", tags=["analysis"])

ReadUser = Annotated[User, Depends(get_current_user)]
WriteUser = Annotated[User, Depends(require_csrf)]
DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
UploadLimit = Annotated[None, Depends(upload_rate_limit)]
DetectorDep = Annotated[Any, Depends(get_detector)]


@router.post("", response_model=AnalysisResponse, status_code=status.HTTP_201_CREATED)
async def create_analysis_endpoint(
    request: Request,
    user: WriteUser,
    _upload_limit: UploadLimit,
    db: DbSession,
    settings: AppSettings,
    detector: DetectorDep,
    file: Annotated[UploadFile | None, File()] = None,
    image: Annotated[UploadFile | None, File()] = None,
) -> AnalysisResponse:
    upload = file or image
    if upload is None:
        raise AppError(422, "validation_error", "An image file is required.")
    return await analysis_service.create_analysis(
        db, user, upload, settings, request.app.state.classifier, detector
    )


@router.get("", response_model=list[AnalysisResponse])
def list_analyses_endpoint(
    user: ReadUser,
    db: DbSession,
) -> list[AnalysisResponse]:
    return analysis_service.list_analyses(db, user.id)


@router.get("/{analysis_id}", response_model=AnalysisResponse)
def get_analysis_endpoint(
    analysis_id: int,
    user: ReadUser,
    db: DbSession,
) -> AnalysisResponse:
    analysis = analysis_service.get_analysis(db, user.id, analysis_id)
    if analysis is None:
        raise AppError(404, "analysis_not_found", "Analysis not found.")
    return analysis_service.serialize(analysis)


@router.get("/{analysis_id}/image")
def get_analysis_image_endpoint(
    analysis_id: int,
    user: ReadUser,
    db: DbSession,
    settings: AppSettings,
) -> FileResponse:
    path = analysis_service.get_image_path(db, user.id, analysis_id, settings)
    return FileResponse(
        path,
        media_type="image/jpeg",
        filename=f"analysis-{analysis_id}.jpg",
        content_disposition_type="inline",
        headers={"Cache-Control": "no-store"},
    )


@router.delete("/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_analysis_endpoint(
    analysis_id: int,
    user: WriteUser,
    db: DbSession,
    settings: AppSettings,
) -> Response:
    deleted = analysis_service.delete_analysis(db, user.id, analysis_id, settings)
    if not deleted:
        raise AppError(404, "analysis_not_found", "Analysis not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
