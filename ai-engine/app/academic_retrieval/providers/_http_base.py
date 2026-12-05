"""Basis provider berbasis HTTP: membuat client, mencatat status/err, dan membungkus panggilan."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Mapping
from typing import ClassVar, TypeVar

import httpx

from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.http_client import ProviderHttpClient, RequestLog, RetryPolicy, StatusMapper
from app.academic_retrieval.metadata_normalizer import ProviderSearchResult, Publication, SearchQuery
from app.academic_retrieval.providers.base_provider import BaseAcademicProvider, ProviderStatus
from app.academic_retrieval.query_translator import Translation, apply_post_filters, translate
from app.academic_retrieval.rate_limiter import RatePolicy
from app.core.errors import ErrorCode

T = TypeVar("T")


class HttpProvider(BaseAcademicProvider):
    rate_policies: ClassVar[Mapping[str, RatePolicy]]

    def __init__(
        self,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        log: RequestLog | None = None,
        retry: RetryPolicy | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        super().__init__()
        kwargs = {}
        if sleep is not None:
            kwargs["sleep"] = sleep
        self.http = ProviderHttpClient(
            self.info.id,
            self.policies(),
            transport=transport,
            log=log,
            retry=retry,
            status_mapper=self.status_mapper(),
            **kwargs,  # type: ignore[arg-type]
        )

    def policies(self) -> Mapping[str, RatePolicy]:
        return self.rate_policies

    def status_mapper(self) -> StatusMapper | None:
        return None

    async def guarded(self, fn: Callable[[], Awaitable[T]]) -> T:
        """Jalankan panggilan provider dan perbarui last_status/last_error."""
        try:
            result = await fn()
        except ProviderError as err:
            self.last_status = err.status
            self.last_error = err.message
            raise
        if self.last_status in {
            ProviderStatus.RATE_LIMITED,
            ProviderStatus.UNAVAILABLE,
            ProviderStatus.AVAILABLE,
            ProviderStatus.AUTHENTICATION_REQUIRED,
        }:
            self.last_status = ProviderStatus.CONNECTED
        self.last_error = None
        return result

    def translation(self, query: SearchQuery) -> Translation:
        """Terjemahkan query; QuerySyntaxError untuk input tidak valid, ProviderError bila tidak didukung."""
        t = translate(self.id, query)
        if not t.supported:
            raise ProviderError(
                self.id,
                ErrorCode.QUERY_UNSUPPORTED,
                self.last_status,
                f"{self.info.display_name}: {t.reason}",
                400,
            )
        return t

    def result(
        self,
        t: Translation,
        items: list[Publication],
        total: int | None,
        extra_warnings: list[str] | None = None,
    ) -> ProviderSearchResult:
        kept, notes = apply_post_filters(items, t.post_filters)
        tq = dict(t.params)
        if t.post_filters.active():
            tq["post_filters"] = t.post_filters.to_dict()
        return ProviderSearchResult(
            provider=self.id,
            items=kept,
            total=total,
            warnings=[*t.warnings, *(extra_warnings or []), *notes],
            translated_query=tq,
        )

    async def identifier_lookup(self, t: Translation) -> ProviderSearchResult:
        """Mode doi/pmid: lookup langsung, tanpa pencarian relevansi."""
        if t.mode == "doi":
            found = await self.get_by_doi([t.params["doi"]])
        else:
            found = await self.get_by_pmid([t.params["pmid"]])
        hits = [p for p in found.values() if p is not None]
        return self.result(t, hits, len(hits))

    async def get_by_pmid(self, pmids: list[str]) -> dict[str, Publication | None]:
        raise ProviderError(
            self.id,
            ErrorCode.QUERY_UNSUPPORTED,
            self.last_status,
            f"{self.info.display_name}: lookup PMID tidak didukung.",
            400,
        )

    @staticmethod
    def elapsed_ms(t0: float) -> int:
        return int((time.perf_counter() - t0) * 1000)

    async def aclose(self) -> None:
        await self.http.aclose()
