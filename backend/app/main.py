"""Namaa API application entrypoint."""

from __future__ import annotations

import time
from collections import defaultdict

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import api_router
from app.core.config import settings
from app.core.exceptions import (
    AppError,
    app_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)

app = FastAPI(
    title="Bawsala | بوصلة API",
    description="منصة ذكية لتحليل المبيعات والعملاء",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Exception handlers (consistent bilingual envelope) ---
app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(Exception, unhandled_error_handler)


# --- Simple in-memory rate limiter for upload endpoints (section 36) ---
_upload_hits: dict[str, list[float]] = defaultdict(list)


@app.middleware("http")
async def rate_limit_uploads(request: Request, call_next):
    if request.url.path.endswith("/imports/upload") and request.method == "POST":
        client = request.client.host if request.client else "unknown"
        now = time.time()
        window = [t for t in _upload_hits[client] if now - t < 60]
        if len(window) >= settings.UPLOAD_RATE_LIMIT_PER_MINUTE:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "success": False,
                    "error": {
                        "code": "RATE_LIMITED",
                        "message_ar": "عدد محاولات الرفع كبير. حاول بعد قليل.",
                        "message_en": "Too many upload attempts. Try again shortly.",
                        "details": {},
                    },
                },
            )
        window.append(now)
        _upload_hits[client] = window
    return await call_next(request)


@app.get("/api/health", tags=["health"])
def health():
    return {"success": True, "data": {"status": "ok", "service": "namaa"}}


app.include_router(api_router, prefix=settings.API_V1_PREFIX)
