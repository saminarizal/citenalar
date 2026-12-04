"""Kesalahan provider yang terstandar (docs/05 §5, docs/08 §1)."""

from __future__ import annotations

from app.academic_retrieval.providers.base_provider import ProviderStatus
from app.core.errors import ErrorCode


class ProviderError(Exception):
    def __init__(
        self,
        provider_id: str,
        code: ErrorCode,
        status: ProviderStatus,
        message: str,
        http_status: int | None = None,
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(message)
        self.provider_id = provider_id
        self.code = code
        self.status = status
        self.message = message
        self.http_status = http_status
        self.retry_after_s = retry_after_s

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code.value,
            "provider": self.provider_id,
            "provider_status": self.status.value,
            "message": self.message,
            "http_status": self.http_status,
            "retry_after_s": self.retry_after_s,
        }


def not_configured(provider_id: str, what: str) -> ProviderError:
    return ProviderError(
        provider_id,
        ErrorCode.PROVIDER_AUTH_REQUIRED,
        ProviderStatus.NOT_CONFIGURED,
        f"{provider_id}: {what} belum diisi di Pengaturan > API Akademik.",
    )
