"""LOCAL FALCON V3 — FastAPI application entrypoint."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, request_id_var
from app.db.session import dispose_engine
from app.services.admin_bootstrap_service import bootstrap_admin_on_startup

logger = logging.getLogger(__name__)


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = settings_override or get_settings()
    configure_logging(level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Starting %s v%s (env=%s, api_prefix=%s)",
            settings.APP_NAME,
            settings.APP_VERSION,
            settings.APP_ENV,
            settings.API_V1_PREFIX,
        )
        logger.info("Database target: %s", settings.safe_database_target())
        if settings.BOOTSTRAP_ADMIN_EMAIL:
            bootstrap_admin_on_startup(settings)
        yield
        dispose_engine()
        logger.info("Shutdown complete for %s", settings.APP_NAME)

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        docs_url=f"{settings.API_V1_PREFIX}/docs",
        redoc_url=f"{settings.API_V1_PREFIX}/redoc",
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        lifespan=lifespan,
    )

    # Allow tests or callers to supply validated settings cleanly
    if settings_override is not None:
        app.dependency_overrides[get_settings] = lambda: settings_override

    # CORS configured explicitly for the Next.js frontend
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        correlation_id = incoming_id or str(uuid4())
        token = request_id_var.set(correlation_id)
        started_at = time.perf_counter()
        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
            response.headers["X-Request-ID"] = correlation_id
            logger.info(
                "%s %s -> %s (%.2f ms)",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
            )
            return response
        finally:
            request_id_var.reset(token)

    register_exception_handlers(app)
    app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)

    return app


app = create_app()
