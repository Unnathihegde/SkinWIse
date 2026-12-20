"""Authentication routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse

from backend.app.core.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    auth_rate_limit,
)
from backend.app.core.errors import AppError, error_body
from backend.app.core.security import (
    CSRF_COOKIE,
    REFRESH_COOKIE,
    clear_session_cookies,
    generate_csrf_token,
    set_auth_cookies,
    set_csrf_cookie,
)
from backend.app.models.user import User
from backend.app.schemas.auth import (
    CsrfTokenOut,
    LoginRequest,
    RegisterRequest,
    UserOut,
)
from backend.app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/csrf", response_model=CsrfTokenOut)
def get_csrf_token(
    request: Request, response: Response, settings: AppSettings
) -> CsrfTokenOut:
    """Return the double-submit CSRF token and make sure its cookie is set."""
    token = request.cookies.get(CSRF_COOKIE) or generate_csrf_token()
    set_csrf_cookie(response, token, settings)
    return CsrfTokenOut(csrf_token=token)


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(auth_rate_limit)],
)
def register(
    payload: RegisterRequest, response: Response, db: DbSession, settings: AppSettings
) -> User:
    user = auth_service.register_user(db, payload.email, payload.password)
    access_token, refresh_token = auth_service.start_session(db, user, settings)
    set_auth_cookies(response, settings, access_token, refresh_token)
    return user


@router.post(
    "/login",
    response_model=UserOut,
    dependencies=[Depends(auth_rate_limit)],
)
def login(
    payload: LoginRequest, response: Response, db: DbSession, settings: AppSettings
) -> User:
    user = auth_service.authenticate_user(db, payload.email, payload.password)
    access_token, refresh_token = auth_service.start_session(db, user, settings)
    set_auth_cookies(response, settings, access_token, refresh_token)
    return user


@router.post("/refresh", response_model=UserOut)
def refresh(
    request: Request, response: Response, db: DbSession, settings: AppSettings
) -> User | Response:
    raw_refresh = request.cookies.get(REFRESH_COOKIE)
    if not raw_refresh:
        failure = JSONResponse(
            status_code=401,
            content=error_body(auth_service.INVALID_REFRESH_DETAIL, "invalid_refresh_token"),
        )
        clear_session_cookies(failure, settings, include_csrf=False)
        return failure

    try:
        user, access_token, new_refresh = auth_service.rotate_refresh_token(
            db, raw_refresh, settings
        )
    except AppError as exc:
        failure = JSONResponse(
            status_code=exc.status_code,
            content=error_body(exc.detail, exc.code),
            headers=exc.headers,
        )
        clear_session_cookies(failure, settings, include_csrf=False)
        return failure

    set_auth_cookies(response, settings, access_token, new_refresh)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: DbSession, settings: AppSettings) -> Response:
    auth_service.revoke_refresh_token(db, request.cookies.get(REFRESH_COOKIE))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookies(response, settings, include_csrf=True)
    return response


@router.get("/me", response_model=UserOut)
def read_me(current_user: CurrentUser) -> User:
    return current_user
