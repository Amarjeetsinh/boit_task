"""FastAPI entrypoint for the Conversational Analyst application."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.routes import router as analytics_router
from app.config import get_settings
from app.db.seed_runner import ensure_database_seeded


class _TextPlainJsonMiddleware:
    """Normalize text/plain POST requests on /api/* to application/json for resilient clients."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope.get("method") == "POST" and scope.get("path", "").startswith("/api/"):
            headers = list(scope.get("headers", []))
            updated: list[tuple[bytes, bytes]] = []
            has_ct = False
            for k, v in headers:
                if k.lower() == b"content-type":
                    has_ct = True
                    if v.lower().startswith(b"text/plain"):
                        updated.append((k, b"application/json"))
                    else:
                        updated.append((k, v))
                else:
                    updated.append((k, v))
            if not has_ct:
                updated.append((b"content-type", b"application/json"))
            scope["headers"] = updated
        await self.app(scope, receive, send)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.app_env == "development":
        ensure_database_seeded(settings=settings, force=False)
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=_lifespan,
        description=(
            "Full-stack Conversational Business Analyst backed by MySQL with "
            "multi-layered NL and SQL database guardrails."
        ),
    )

    app.add_middleware(_TextPlainJsonMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = jsonable_encoder(exc.errors())
        if errors:
            first_err = errors[0]
            loc = " -> ".join(str(part) for part in first_err.get("loc", []))
            first_msg = first_err.get("msg", "Invalid request payload.")
            summary = f"Validation error at {loc}: {first_msg}" if loc else first_msg
        else:
            summary = "Invalid request payload."
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": "ValidationError",
                "message": summary,
                "detail": errors,
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "InternalServerError",
                "message": "An unexpected technical error occurred while processing your request. Please retry.",
            },
        )

    app.include_router(analytics_router)
    return app


app = create_app()
