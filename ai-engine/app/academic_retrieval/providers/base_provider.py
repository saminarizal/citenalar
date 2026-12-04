"""Kontrak provider akademik (docs/13 §2).

Phase 1: hanya interface. Implementasi provider nyata (Crossref, OpenAlex,
PubMed, Semantic Scholar, Scopus) dibuat di Phase 2 dan diverifikasi dengan
live test — tidak ada respons tiruan di jalur produksi.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal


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


class CapabilityNotSupportedError(Exception):
    """Dilempar bila operasi tidak ada di capability provider (→ QUERY_UNSUPPORTED)."""


@dataclass(frozen=True, slots=True)
class RequestContext:
    request_id: str
    credentials: Mapping[str, str] = field(default_factory=dict)  # di memori saja
    contact_email: str | None = None


@dataclass(frozen=True, slots=True)
class RawRecord:
    provider_id: str
    payload: Mapping[str, Any]
    retrieved_at: str  # ISO-8601 UTC


@dataclass(frozen=True, slots=True)
class ConnectionResult:
    status: ProviderStatus
    latency_ms: int | None
    detail: str
    quota: Mapping[str, Any] | None = None


class BaseAcademicProvider(ABC):
    id: str
    display_name: str
    reference_category: Literal["A", "B", "C", "D"]  # kategori ala Publish or Perish
    access_mode: AccessMode
    capabilities: frozenset[ProviderCapability]

    def require(self, capability: ProviderCapability) -> None:
        if capability not in self.capabilities:
            raise CapabilityNotSupportedError(f"{self.id} does not support {capability.value}")

    @abstractmethod
    def search(self, query: Mapping[str, Any], limit: int, ctx: RequestContext) -> AsyncIterator[RawRecord]:
        """Kueri yang sudah diterjemahkan untuk provider ini."""

    async def get_by_doi(self, dois: list[str], ctx: RequestContext) -> list[RawRecord]:
        self.require(ProviderCapability.BY_DOI)
        raise NotImplementedError

    @abstractmethod
    async def test_connection(self, ctx: RequestContext) -> ConnectionResult: ...
