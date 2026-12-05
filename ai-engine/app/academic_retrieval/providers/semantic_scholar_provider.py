"""Semantic Scholar Academic Graph API (https://api.semanticscholar.org/graph/v1).

Tanpa key: pool bersama seluruh pengguna anonim (dapat di-throttle). Dengan key: laju awal
1 request/detik di semua endpoint. Lisensi API melarang mengakali rate limit dan meminta
atribusi saat menampilkan data.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any, ClassVar

import httpx

from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.http_client import StatusMapper, parse_retry_after
from app.academic_retrieval.metadata_normalizer import (
    Author,
    CitationCount,
    Identifiers,
    ProviderSearchResult,
    Publication,
    SearchQuery,
    normalize_doi,
    utcnow_iso,
)
from app.academic_retrieval.providers._http_base import HttpProvider
from app.academic_retrieval.providers.base_provider import (
    ConnectionResult,
    ProviderInfo,
    ProviderStatus,
)
from app.academic_retrieval.providers.base_provider import (
    ProviderCapability as C,
)
from app.academic_retrieval.rate_limiter import RatePolicy
from app.core.errors import ErrorCode

BASE = "https://api.semanticscholar.org/graph/v1"
FIELDS = (
    "title,authors,year,venue,externalIds,abstract,citationCount,isOpenAccess,openAccessPdf,"
    "publicationTypes,url,journal"
)
PAGE = 100
BATCH = 500
MAX_OFFSET_WINDOW = 1000  # /paper/search: offset + limit < 1000


class SemanticScholarProvider(HttpProvider):
    info = ProviderInfo(
        id="s2",
        display_name="Semantic Scholar",
        reference_category="B",
        access_mode="api",
        capabilities=frozenset(
            {
                C.SEARCH,
                C.BY_DOI,
                C.KEYWORDS,
                C.YEAR_FILTER,
                C.METADATA,
                C.ABSTRACT,
                C.AUTHOR_INFO,
                C.CITATIONS,
                C.REFERENCES,
                C.RELATED,
                C.FULLTEXT_AVAILABILITY,
                C.OA_STATUS,
                C.TEST_CONNECTION,
            }
        ),
        requires_api_key=False,
        homepage="https://www.semanticscholar.org/product/api",
        key_signup_url="https://www.semanticscholar.org/product/api#api-key-form",
        notes=[
            "Tanpa key: pool bersama (bisa throttled). Dengan key: 1 request/detik.",
            "Wajib atribusi Semantic Scholar saat menampilkan data.",
        ],
    )
    rate_policies: ClassVar[Mapping[str, RatePolicy]] = {"default": RatePolicy(0.5, 1)}

    def policies(self) -> Mapping[str, RatePolicy]:
        return {"default": RatePolicy(0.5, 1), "keyed": RatePolicy(0.9, 1)}

    def status_mapper(self) -> StatusMapper | None:
        def mapper(status: int, resp: httpx.Response) -> ProviderError | None:
            # S2 memakai pesan "apply for a key" yang sama untuk pool anonim. Bila key SUDAH
            # dikirim dan jawaban tetap begitu (padahal klien dibatasi 0,9 req/s), key kemungkinan
            # belum aktif atau salah — beri tahu pengguna, jangan hanya "rate limited".
            if status == 429 and self.credentials.api_key and "apply for a key" in resp.text.lower():
                return ProviderError(
                    self.id,
                    ErrorCode.PROVIDER_RATE_LIMITED,
                    ProviderStatus.RATE_LIMITED,
                    "Semantic Scholar menolak permintaan (429) walaupun API key dikirim dan laju "
                    "≤ 1 req/s. Periksa apakah key sudah aktif dan disalin dengan benar.",
                    429,
                    parse_retry_after(resp.headers.get("Retry-After")),
                )
            return None

        return mapper

    @property
    def _endpoint(self) -> str:
        return "keyed" if self.credentials.api_key else "default"

    def _headers(self) -> dict[str, str]:
        return {"x-api-key": self.credentials.api_key} if self.credentials.api_key else {}

    async def _req(
        self,
        method: str,
        path: str,
        params: Mapping[str, Any] | None = None,
        body: Any = None,
        allow_404: bool = False,
    ) -> Any:
        async def call() -> Any:
            resp = await self.http.request(
                method,
                f"{BASE}{path}",
                params=params,
                headers=self._headers(),
                json_body=body,
                endpoint_class=self._endpoint,
                allow_404=allow_404,
            )
            return None if resp is None else resp.json()

        return await self.guarded(call)

    async def search(self, query: SearchQuery) -> ProviderSearchResult:
        t = self.translation(query)
        if t.mode != "search":
            return await self.identifier_lookup(t)
        warnings: list[str] = []
        params: dict[str, Any] = {**t.params, "fields": FIELDS}
        limit_total = min(query.max_results, MAX_OFFSET_WINDOW - 1)
        if query.max_results > limit_total:
            warnings.append(
                f"Semantic Scholar membatasi jendela hasil pencarian relevansi < {MAX_OFFSET_WINDOW}."
            )
        items: list[Publication] = []
        total: int | None = None
        offset = 0
        while len(items) < limit_total:
            lim = min(PAGE, limit_total - len(items), MAX_OFFSET_WINDOW - 1 - offset)
            if lim <= 0:
                break
            data = await self._req("GET", "/paper/search", {**params, "offset": offset, "limit": lim})
            total = data.get("total", total)
            batch = data.get("data") or []
            items.extend(self.normalize(p) for p in batch)
            nxt = data.get("next")
            if not batch or nxt is None:
                break
            offset = int(nxt)
        return self.result(t, items, total, warnings)

    async def get_by_pmid(self, pmids: list[str]) -> dict[str, Publication | None]:
        out: dict[str, Publication | None] = {}
        for pmid in pmids:
            data = await self._req("GET", f"/paper/PMID:{pmid}", {"fields": FIELDS}, allow_404=True)
            out[pmid] = self.normalize(data) if data else None
        return out

    async def get_by_doi(self, dois: list[str]) -> dict[str, Publication | None]:
        out: dict[str, Publication | None] = {}
        valid: list[str] = []
        for raw in dois:
            d = normalize_doi(raw)
            if d is None:
                out[raw] = None
            else:
                valid.append(d)
                out[d] = None
        for i in range(0, len(valid), BATCH):
            chunk = valid[i : i + BATCH]
            data = await self._req(
                "POST", "/paper/batch", {"fields": FIELDS}, body={"ids": [f"DOI:{d}" for d in chunk]}
            )
            for d, paper in zip(chunk, data or [], strict=False):
                out[d] = self.normalize(paper) if paper else None
        return out

    async def test_connection(self) -> ConnectionResult:
        t0 = time.perf_counter()
        # Probe generik: tidak bergantung pada satu record tertentu (DOI 10.1038/nature14539
        # terbukti tidak dapat di-lookup di S2 — 404 — walau paper itu ada; lihat phase2-report).
        await self._req("GET", "/paper/search", {"query": "citation", "limit": 1, "fields": "title"})
        self.last_status = ProviderStatus.CONNECTED
        level = "api_key (1 rps)" if self.credentials.api_key else "anonim (pool bersama)"
        return ConnectionResult(
            ProviderStatus.CONNECTED,
            self.elapsed_ms(t0),
            f"Terhubung ke Semantic Scholar ({level}).",
            access_level=level,
        )

    @staticmethod
    def normalize(p: Mapping[str, Any]) -> Publication:
        ext = p.get("externalIds") or {}
        pdf = p.get("openAccessPdf") or {}
        journal = p.get("journal") or {}
        count = p.get("citationCount")
        now = utcnow_iso()
        types = p.get("publicationTypes") or []
        pmid = ext.get("PubMed")
        pmcid = ext.get("PubMedCentral")
        return Publication(
            provider="s2",
            provider_record_id=p.get("paperId"),
            title=p.get("title"),
            authors=[Author(name=a["name"]) for a in (p.get("authors") or []) if a.get("name")],
            year=p.get("year"),
            venue=p.get("venue") or journal.get("name"),
            document_type=types[0] if types else None,
            abstract=p.get("abstract"),
            identifiers=Identifiers(
                doi=normalize_doi(ext.get("DOI")),
                s2=p.get("paperId"),
                pmid=str(pmid) if pmid else None,
                pmcid=f"PMC{pmcid}" if pmcid and not str(pmcid).startswith("PMC") else pmcid,
                arxiv=ext.get("ArXiv"),
            ),
            is_open_access=p.get("isOpenAccess"),
            oa_url=pdf.get("url") or None,
            citation_count=CitationCount(provider="s2", count=int(count), retrieved_at=now)
            if isinstance(count, int)
            else None,
            source_url=p.get("url"),
            retrieved_at=now,
        )
