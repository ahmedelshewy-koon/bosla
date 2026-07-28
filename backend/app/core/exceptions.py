"""Application exceptions producing the consistent error envelope (section 38)."""

from __future__ import annotations

from typing import Any

from fastapi import Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Base application error rendered as the standard bilingual envelope."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "APP_ERROR"

    def __init__(
        self,
        message_ar: str,
        message_en: str = "",
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.message_ar = message_ar
        self.message_en = message_en or message_ar
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details or {}
        self.headers = headers or {}
        super().__init__(self.message_en)

    def to_response(self) -> JSONResponse:
        return JSONResponse(
            status_code=self.status_code,
            headers=self.headers or None,
            content={
                "success": False,
                "error": {
                    "code": self.code,
                    "message_ar": self.message_ar,
                    "message_en": self.message_en,
                    "details": self.details,
                },
            },
        )


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"


class AuthError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "UNAUTHORIZED"


class ForbiddenError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "FORBIDDEN"


class ValidationAppError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "VALIDATION_ERROR"


class ImportError_(AppError):
    code = "IMPORT_ERROR"


class DuplicateImportError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "DUPLICATE_IMPORT"


class RateLimitError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "RATE_LIMITED"

    def __init__(self, retry_after: int) -> None:
        super().__init__(
            "عدد المحاولات كبير. حاول مجددًا بعد قليل.",
            "Too many requests. Try again shortly.",
            details={"retry_after_seconds": retry_after},
            headers={"Retry-After": str(max(retry_after, 1))},
        )


class ServiceUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "SERVICE_UNAVAILABLE"


# --------------------------------------------------------------------------- #
# Exception handlers (registered in main.py)
# --------------------------------------------------------------------------- #
async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return exc.to_response()


async def validation_error_handler(
    _: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message_ar": "بيانات الطلب غير صحيحة.",
                "message_en": "Request validation failed.",
                # Pydantic v2 puts the raw exception under errors()[i]["ctx"]["error"]
                # for value_error types (e.g. a bare `raise ValueError(...)` inside a
                # validator) — jsonable_encoder stringifies it so this always serializes.
                "details": {"errors": jsonable_encoder(exc.errors())},
            },
        },
    )


async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    # Never expose stack traces to end users (section 38).
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": {
                "code": "INTERNAL_ERROR",
                "message_ar": "حدث خطأ غير متوقع. يرجى المحاولة لاحقًا.",
                "message_en": "An unexpected error occurred.",
                "details": {},
            },
        },
    )
