"""Bosla API application entrypoint."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import api_router
from app.core import metrics
from app.core.config import settings
from app.core.exceptions import (
    AppError,
    app_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.core.logging_config import configure_logging, request_id_var
from app.cli import bootstrap_tenant as _bootstrap_tenant, seed as _seed

# Production must never run with the single-process fallback limiter: it is
# ineffective behind multiple workers/instances (Track B requirement).
if settings.is_production and settings.RATE_LIMIT_ENABLED and not settings.REDIS_URL:
    raise RuntimeError(
        "REDIS_URL is required in production while rate limiting is enabled. "
        "Set REDIS_URL, or explicitly set RATE_LIMIT_ENABLED=false (not recommended)."
    )

configure_logging("INFO")
_access_log = logging.getLogger("bosla.access")


def _route_template(request: Request) -> str:
    """Bounded, identifier-free route label for metrics.

    Nested routers only expose the leaf path_format ("/{public_id}"), so rebuild
    the full template from the concrete path by replacing whole segments that
    equal a path-parameter value with "{name}". Unmatched paths (404s) collapse
    to a single "unmatched" series so a scanner cannot explode the label set.
    """
    if request.scope.get("route") is None:
        return "unmatched"
    params = request.scope.get("path_params") or {}
    if not params:
        return request.url.path
    value_to_name = {str(v): k for k, v in params.items()}
    return "/".join(
        "{" + value_to_name[seg] + "}" if seg in value_to_name else seg
        for seg in request.url.path.split("/")
    )

app = FastAPI(
    title="Bosla | بوصلة API",
    description="منصة ذكية لتحليل المبيعات والعملاء",
    version="1.0.0",
    # Interactive docs are a development tool only — never exposed in production.
    docs_url=None if settings.is_production else "/api/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Correlation id + structured access log + latency metric (Track I).
# Trusts an inbound X-Request-ID only from a configured proxy; otherwise mints
# a fresh id. Never logs headers, cookies, or bodies.
@app.middleware("http")
async def request_context(request: Request, call_next):
    from app.core.request_security import is_safe_request_id

    inbound = request.headers.get("x-request-id") if settings.TRUSTED_PROXY_COUNT > 0 else None
    # A malformed or oversized client id is silently replaced, never trusted
    # as-is — it is a correlation convenience, never an authorization token.
    rid = inbound if is_safe_request_id(inbound) else uuid.uuid4().hex
    token = request_id_var.set(rid)
    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        duration = time.perf_counter() - start
        # Templated route ("/api/jobs/{public_id}"), never the concrete URL.
        metrics.record_request(request.method, _route_template(request), status_code, duration)
        _access_log.info(
            "request",
            extra={"extra_fields": {
                "method": request.method,
                "path": request.url.path,
                "status": status_code,
                "duration_ms": round(duration * 1000, 2),
            }},
        )
        request_id_var.reset(token)


# --- Security headers (Track A3). CSP is strict because the API serves JSON
# only; the SPA is served by nginx/Vite with its own policy. Swagger docs are
# exempted in non-production (they need inline scripts to render).
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    is_docs = request.url.path.startswith(("/api/docs", "/api/openapi"))
    if not is_docs:
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'"
        )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if settings.is_production:
        # Meaningful only over HTTPS; production terminates TLS at the proxy.
        response.headers["Strict-Transport-Security"] = (
            "max-age=63072000; includeSubDomains"
        )
    return response

# --- Exception handlers (consistent bilingual envelope) ---
app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(Exception, unhandled_error_handler)


# Rate limiting is applied per-endpoint via dependencies in app.core.rate_limit
# (Redis-backed, shared across workers) — the old in-memory upload middleware
# is gone.


@app.get("/api/health", tags=["health"])
@app.get("/api/health/live", tags=["health"])
def health():
    """Liveness: process is up. No dependency checks."""
    return {"success": True, "data": {"status": "ok", "service": "bosla"}}


@app.get("/api/health/ready", tags=["health"])
def readiness():
    """Readiness: dependencies reachable. Returns 503 if DB or Redis is down."""
    from fastapi.responses import JSONResponse
    from sqlalchemy import text

    from app.database.session import SessionLocal

    checks: dict[str, str] = {}
    ok = True

    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"
        ok = False

    if settings.REDIS_URL:
        try:
            from app.core.queue import _redis_connection

            _redis_connection().ping()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "unavailable"
            ok = False
    else:
        checks["redis"] = "not_configured"

    metrics.set_ready(ok)
    payload = {"success": ok, "data": {"status": "ready" if ok else "degraded", "checks": checks}}
    return JSONResponse(status_code=200 if ok else 503, content=payload)


@app.get("/api/health/metrics", tags=["health"])
def metrics_endpoint():
    """Prometheus exposition. Aggregated across workers when
    PROMETHEUS_MULTIPROC_DIR is configured; otherwise this process only."""
    from fastapi.responses import Response

    body, content_type = metrics.render_latest()
    return Response(content=body, media_type=content_type)


@app.on_event("startup")
def startup_seed_admin() -> None:
    if not settings.is_production:
        try:
            _seed()
            _bootstrap_tenant()
        except Exception:
            # If seeding fails, let the application continue to start so the
            # developer can inspect the root cause rather than blocking startup.
            logging.getLogger("bosla.startup").exception(
                "failed to seed default admin"
            )

app.include_router(api_router, prefix=settings.API_V1_PREFIX)
