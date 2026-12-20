"""FastAPI application factory and middleware."""

from __future__ import annotations

import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.core.config import Settings
from backend.app.core.database import (
    create_engine_from_settings,
    create_session_factory,
)
from backend.app.core.errors import error_body, register_exception_handlers
from backend.app.core.security import (
    CSRF_COOKIE,
    CSRF_HEADER,
    generate_csrf_token,
    set_csrf_cookie,
)
from backend.app.routers import (
    analysis,
    auth,
    products,
    profiles,
    recommendations,
    routines,
    users,
)
from backend.app.services.inference_service import create_classifier, create_detector
from backend.app.services.rate_limit import InMemoryRateLimiter

logger = logging.getLogger("skinwise")

# Make application/ML INFO logs visible under uvicorn (which configures its own
# loggers but leaves the root logger without a handler).
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}
CSRF_PROTECTED_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
API_PREFIX = "/api/"


def _response_sets_csrf_cookie(response) -> bool:
    for value in response.headers.getlist("set-cookie"):
        if value.startswith(f"{CSRF_COOKIE}="):
            return True
    return False


def _add_security_headers(response) -> None:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers.setdefault("Cache-Control", "no-store")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    # Load any ML checkpoint(s) once at application creation / startup.
    classifier = create_classifier(Path(settings.ml_artifacts_dir))
    detector = create_detector(
        Path(settings.ml_artifacts_dir),
        conf_threshold=settings.detector_conf_threshold,
        iou_threshold=settings.detector_iou_threshold,
        max_boxes=settings.detector_max_boxes,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="SkinWise API",
        version="0.2.0",
        description=(
            "SkinWise backend: authentication, skin profiles, image analysis, "
            "product catalog, recommendations, and routines."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.classifier = classifier
    app.state.detector = detector
    app.state.rate_limiter = InMemoryRateLimiter(max_requests=10, window_seconds=60.0)
    app.state.upload_rate_limiter = InMemoryRateLimiter(
        max_requests=settings.upload_rate_limit_per_minute, window_seconds=60.0
    )

    if settings.app_env == "production" and not settings.cookie_secure:
        logger.warning("COOKIE_SECURE is false in production; set it to true behind HTTPS")

    register_exception_handlers(app)

    @app.middleware("http")
    async def csrf_and_security_middleware(request: Request, call_next):
        try:
            # Double-submit CSRF check for every state-changing API route.
            if (
                request.method in CSRF_PROTECTED_METHODS
                and request.url.path.startswith(API_PREFIX)
            ):
                cookie_token = request.cookies.get(CSRF_COOKIE)
                header_token = request.headers.get(CSRF_HEADER)
                if (
                    not cookie_token
                    or not header_token
                    or not secrets.compare_digest(cookie_token, header_token)
                ):
                    response = JSONResponse(
                        status_code=403,
                        content=error_body("CSRF validation failed", "csrf_failed"),
                    )
                    if not cookie_token:
                        set_csrf_cookie(response, generate_csrf_token(), settings)
                    _add_security_headers(response)
                    return response

            response = await call_next(request)
        except Exception as exc:  # must return a CORS-visible 500
            # Starlette's ServerErrorMiddleware sits outside user middleware, so
            # an unhandled exception there would lose CORS headers and look like
            # a network failure in the browser. Catch it inside CORSMiddleware.
            logger.exception("Unhandled server error: %s", type(exc).__name__)
            response = JSONResponse(
                status_code=500,
                content=error_body("Internal server error", "internal_error"),
            )
            _add_security_headers(response)
            return response

        # Issue a CSRF cookie on safe responses (e.g. first page load) when absent.
        if CSRF_COOKIE not in request.cookies and not _response_sets_csrf_cookie(response):
            set_csrf_cookie(response, generate_csrf_token(), settings)

        _add_security_headers(response)
        return response

    # Added after the custom middleware so CORS is the outermost layer and even
    # CSRF and 500 error responses receive CORS headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", CSRF_HEADER],
    )

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(users.router, prefix="/api/v1")
    app.include_router(profiles.router, prefix="/api/v1")
    app.include_router(analysis.router, prefix="/api/v1")
    app.include_router(products.router, prefix="/api/v1")
    app.include_router(recommendations.router, prefix="/api/v1")
    app.include_router(routines.router, prefix="/api/v1")

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
