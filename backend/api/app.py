from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.config import ApiSettings, SettingsError
from backend.database import create_cims_engine, create_session_factory

from .logging import configure_structured_logging, install_request_logging
from .router import router


def create_app(
    *,
    settings: ApiSettings | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    application_settings = settings or ApiSettings.from_environment()
    configure_structured_logging(application_settings.log_level)
    owned_engine = engine is None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = application_settings
        if engine is None:
            try:
                app.state.engine = create_cims_engine()
            except (SettingsError, SQLAlchemyError, RuntimeError) as exc:
                raise RuntimeError(
                    "CIMS database configuration is invalid."
                ) from exc
        else:
            app.state.engine = engine
        app.state.session_factory = create_session_factory(app.state.engine)
        try:
            yield
        finally:
            if owned_engine:
                app.state.engine.dispose()

    app = FastAPI(
        title="CIMS API",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    install_request_logging(app)
    app.state.exception_logger = logging.getLogger("cims.exceptions")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(application_settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.include_router(router)

    @app.get("/health", tags=["health"])
    def live_health() -> dict[str, str]:
        return {"status": "ok"}

    @app.exception_handler(SQLAlchemyError)
    async def database_error_handler(
        request: Request,
        exc: SQLAlchemyError,
    ) -> JSONResponse:
        app.state.exception_logger.exception(
            "Database request failed.",
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "A database error occurred.",
                "request_id": getattr(
                    request.state, "request_id", None
                ),
            },
        )

    return app


app = create_app()
