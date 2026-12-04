"""Kontrak provider akademik (docs/13 §2).

Setiap provider mendeklarasikan capability; memanggil operasi yang tidak didukung
menghasilkan CapabilityNotSupportedError (→ QUERY_UNSUPPORTED), bukan hasil kosong diam-diam.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from app.academic_retrieval.metadata_normalizer import ProviderSearchResult, Publication, SearchQuery


class ProviderCapability(StrEnum):
    SEARCH = "search"
    BY_DOI = "by_doi"
    BY_TITLE = "by_title"
    BY_AUTHOR = "by_author"
    KEYWORDS = "keywords"
    YEAR_FILTER = "year_filter"
    METADATA = "metadata"
    ABSTRACT = "abstract"
    AUTHOR_INFO = "author_info"
    CITATIONS = "citations"
    REFERENCES = "references"
    RELATED = "related"
    FULLTEXT_AVAILABILITY = "fulltext_availability"
    OA_STATUS = "oa_status"
    TEST_CONNECTION = "test_connection"


class ProviderStatus(StrEnum):
    AVAILABLE = "available"
    CONNECTED = "connected"
    NOT_CONFIGURED = "not_configured"
    AUTHENTICATION_REQUIRED = "authentication_required"
    RATE_LIMITED = "rate_limited"
    SUBSCRIPTION_REQUIRED = "subscription_required"
    UNAVAILABLE = "unavailable"
    MANUAL_IMPORT_ONLY = "manual_import_only"


AccessMode = Literal["api", "manual_import", "extension"]
ReferenceCategory = Literal["A", "B", "C", "D"]


class CapabilityNotSupportedError(Exception):
    """Operasi tidak ada di capability provider (→ QUERY_UNSUPPORTED)."""


@dataclass(slots=True)
class ProviderCredentials:
    """Disimpan di memori engine saja; diisi Desktop dari OS secure storage."""

    api_key: str | None = None
    insttoken: str | None = None
    contact_email: str | None = None

    def __repr__(self) -> str:  # jangan pernah bocorkan secret ke log
        return (
            f"ProviderCredentials(api_key={'***' if self.api_key else None}, "
            f"insttoken={'***' if self.insttoken else None}, contact_email={self.contact_email!r})"
        )


@dataclass(frozen=True, slots=True)
class ConnectionResult:
    status: ProviderStatus
    latency_ms: int | None
    detail: str
    quota: Mapping[str, Any] | None = None
    access_level: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "latency_ms": self.latency_ms,
            "detail": self.detail,
            "quota": dict(self.quota) if self.quota else None,
            "access_level": self.access_level,
        }


@dataclass
class ProviderInfo:
    id: str
    display_name: str
    reference_category: ReferenceCategory
    access_mode: AccessMode
    capabilities: frozenset[ProviderCapability]
    requires_api_key: bool
    homepage: str
    key_signup_url: str | None = None
    notes: list[str] = field(default_factory=list)


class BaseAcademicProvider(ABC):
    info: ProviderInfo

    def __init__(self) -> None:
        self.credentials = ProviderCredentials()
        self.last_status: ProviderStatus = (
            ProviderStatus.NOT_CONFIGURED if self.info.requires_api_key else ProviderStatus.AVAILABLE
        )
        self.last_error: str | None = None

    @property
    def id(self) -> str:
        return self.info.id

    def require(self, capability: ProviderCapability) -> None:
        if capability not in self.info.capabilities:
            raise CapabilityNotSupportedError(f"{self.id} does not support {capability.value}")

    def set_credentials(self, creds: ProviderCredentials) -> None:
        self.credentials = creds
        if self.info.requires_api_key:
            self.last_status = ProviderStatus.AVAILABLE if creds.api_key else ProviderStatus.NOT_CONFIGURED

    @abstractmethod
    async def search(self, query: SearchQuery) -> ProviderSearchResult: ...

    @abstractmethod
    async def get_by_doi(self, dois: list[str]) -> dict[str, Publication | None]: ...

    @abstractmethod
    async def test_connection(self) -> ConnectionResult: ...

    async def aclose(self) -> None:  # noqa: B027 — opsional untuk subclass
        """Tutup resource jaringan."""
