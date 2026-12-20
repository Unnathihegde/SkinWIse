"""Account routes."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from backend.app.core.deps import AppSettings, CurrentUser, DbSession
from backend.app.core.security import clear_session_cookies
from backend.app.services import account as account_service

router = APIRouter(prefix="/users", tags=["users"])


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(
    current_user: CurrentUser, db: DbSession, settings: AppSettings
) -> Response:
    account_service.delete_account(db, current_user, settings.upload_dir)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookies(response, settings, include_csrf=True)
    return response
