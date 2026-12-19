"""FastAPI application factory. The only public boundary of the platform (ADR-0004)."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from mediaforge import __version__
from mediaforge.api import schemas as S
from mediaforge.api.routers import catalog, finance, jobs, topics
from mediaforge.jobs.context import Services
from mediaforge.models import open_database
from mediaforge.platform.config import Settings, get_settings
from mediaforge.platform.db import Database
from mediaforge.platform.errors import DomainError
from mediaforge.platform.ids import new_id

log = logging.getLogger("mediaforge.api")
PROBLEM_BASE = "https://mediaforge.local/problems/"


def _problem(
    status: int, code: str, title: str, detail: str | None, request: Request, retryable: bool = False, **extra: Any
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": PROBLEM_BASE + code.lower().replace("_", "-"),
        "title": title,
        "status": status,
        "detail": detail,
        "code": code,
        "retryable": retryable,
        "instance": request.url.path,
    }
    body.update({k: v for k, v in extra.items() if v is not None})
    return JSONResponse(status_code=status, content=body, media_type="application/problem+json")


def create_app(
    settings: Settings | None = None, db: Database | None = None, services: Services | None = None
) -> FastAPI:
    settings = settings or get_settings()
    db = db or open_database(settings.resolved_database_url)
    if services is None:
        from mediaforge.jobs.services import build_services

        services = build_services(settings)

    app = FastAPI(
        title="MediaForge AI API",
        version=__version__,
        summary="Headless media production engine (Increment 1: brands, backlog, jobs, budget).",
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.db = db
    app.state.services = services

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
        expose_headers=["Location", "Idempotent-Replayed", "X-Request-ID"],
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next: Any) -> Any:
        rid = request.headers.get("X-Request-ID") or new_id()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid[:64]
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError) -> JSONResponse:
        return _problem(exc.status, exc.code, exc.title, exc.detail, request, exc.retryable, extra=exc.extra or None)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"pointer": "/" + "/".join(str(x) for x in e.get("loc", [])), "message": e.get("msg", "")}
            for e in exc.errors()
        ]
        return _problem(
            422, "VALIDATION_FAILED", "Validation failed", "Request did not match the schema", request, errors=errors
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {400: "MALFORMED_REQUEST", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 401: "UNAUTHORIZED"}.get(
            exc.status_code, "HTTP_ERROR"
        )
        resp = _problem(exc.status_code, code, str(exc.detail), None, request)
        for k, v in (exc.headers or {}).items():  # keep e.g. Allow on 405 (RFC 9110)
            resp.headers[k] = v
        return resp

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return _problem(500, "INTERNAL_ERROR", "Internal error", "An unexpected error occurred", request)

    @app.get("/api/v1/health", response_model=S.Health, tags=["System"], operation_id="health")
    def health() -> dict[str, str]:
        return {"status": "ok", "mode": settings.mode, "version": __version__}

    for r in (catalog.router, topics.router, jobs.router, finance.router):
        app.include_router(r, prefix="/api/v1")
    return app
