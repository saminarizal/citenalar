"""Kode error terstandar dan envelope (docs/08 §1)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from fastapi.responses import JSONResponse


class ErrorCode(StrEnum):
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN_HOST = "FORBIDDEN_HOST"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    PROVIDER_AUTH_REQUIRED = "PROVIDER_AUTH_REQUIRED"
    PROVIDER_SUBSCRIPTION_REQUIRED = "PROVIDER_SUBSCRIPTION_REQUIRED"
    PROVIDER_RATE_LIMITED = "PROVIDER_RATE_LIMITED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    QUERY_UNSUPPORTED = "QUERY_UNSUPPORTED"
    MODEL_NOT_INSTALLED = "MODEL_NOT_INSTALLED"
    JOB_CANCELLED = "JOB_CANCELLED"
    INTERNAL = "INTERNAL"


def error_response(
    status_code: int,
    code: ErrorCode,
    message: str,
    request_id: str | None = None,
    **extra: Any,
) -> JSONResponse:
    body: dict[str, Any] = {"code": code.value, "message": message, "request_id": request_id}
    body.update(extra)
    return JSONResponse(status_code=status_code, content={"error": body})
