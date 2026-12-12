"""Scopus Search API (Elsevier, https://dev.elsevier.com).

- API key gratis untuk penggunaan non-komersial; akses data penuh membutuhkan entitlement
  (langganan institusi + panggilan dari jaringan kampus, atau Institutional Token).
- Kuota per key per minggu (mis. Scopus Search 20.000/minggu, 9 rps) — dibaca dari header
  X-RateLimit-* dan ditampilkan; kebijakan laju di sini jauh di bawah batas.
- 401/403 dipetakan ke Authentication Required / Subscription Required dengan pesan yang jelas.
"""

from __future__ import annotations

import re
import time
from collections.abc import Mapping
from typing import Any, ClassVar

import httpx

from app.academic_retrieval.errors import ProviderError, not_configured
from app.academic_retrieval.http_client import StatusMapper
from app.academic_retrieval.metadata_normalizer import (
    Author,
    CitationCount,
    Identifiers,
    ProviderSearchResult,
    Publication,
    SearchQuery,
    normalize_doi,
    utcnow_iso,
    year_from_text,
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
from app.academic_retrieval.query_translator import translate
from app.academic_retrieval.rate_limiter import RatePolicy
from app.core.errors import ErrorCode

BASE = "https://api.elsevier.com/content/search/scopus"
SERIAL_TITLE = "https://api.elsevier.com/content/serial/title/issn/"
PAGE = 25
MAX_START = 5000  # tanpa cursor, Scopus Search membatasi 5.000 item

_UNSAFE = re.compile(r'[(){}"\\]')


def _clean(term: str) -> str:
    return _UNSAFE.sub(" ", term).strip()


def build_query(query: SearchQuery) -> str:
    """Sintaks asli scopus untuk query pencarian (via query_translator)."""
    return str(translate("scopus", query).params["query"])


def _scopus_status_mapper(provider_id: str) -> StatusMapper:
    def mapper(status: int, resp: httpx.Response) -> ProviderError | None:
        text = resp.text[:500]
        if status == 401:
            return ProviderError(
                provider_id,
                ErrorCode.PROVIDER_AUTH_REQUIRED,
                ProviderStatus.AUTHENTICATION_REQUIRED,
                "API key Scopus tidak valid atau belum disetujui. Periksa di dev.elsevier.com.",
                401,
            )
        if status == 403:
            return ProviderError(
                provider_id,
                ErrorCode.PROVIDER_SUBSCRIPTION_REQUIRED,
                ProviderStatus.SUBSCRIPTION_REQUIRED,
                "Akses Scopus ditolak (entitlement). Akses penuh memerlukan langganan institusi: "
                "coba dari jaringan kampus atau tambahkan Institutional Token. "
                f"Detail: {text[:160]}",
                403,
            )
        return None

    return mapper


class ScopusProvider(HttpProvider):
    info = ProviderInfo(
        id="scopus",
        display_name="Scopus",
        reference_category="B",
        access_mode="api",
        capabilities=frozenset(
            {
                C.SEARCH,
                C.BY_DOI,
                C.BY_TITLE,
                C.BY_AUTHOR,
                C.KEYWORDS,
                C.YEAR_FILTER,
                C.METADATA,
                C.CITATIONS,
                C.OA_STATUS,
                C.TEST_CONNECTION,
            }
        ),
        requires_api_key=True,
        homepage="https://dev.elsevier.com/sc_apis.html",
        key_signup_url="https://dev.elsevier.com/apikey/manage",
        notes=[
            "Non-komersial saja; data mentah tidak boleh diredistribusi.",
            "Akses penuh butuh langganan institusi (jaringan kampus / Institutional Token).",
        ],
    )
    rate_policies: ClassVar[Mapping[str, RatePolicy]] = {"default": RatePolicy(3, 1)}

    def status_mapper(self) -> StatusMapper | None:
        return _scopus_status_mapper(self.info.id)

    async def serial_title(self, issn: str, view: str = "CITESCORE") -> Any | None:
        """Serial Title API (metrik jurnal: CiteScore, persentil per subjek, SJR, SNIP).

        None = tidak ada di Scopus."""
        resp = await self.http.request(
            "GET", SERIAL_TITLE + issn, params={"view": view}, headers=self._headers(), allow_404=True
        )
        return resp.json() if resp is not None else None

    def _headers(self) -> dict[str, str]:
        if not self.credentials.api_key:
            raise not_configured(self.id, "API key Elsevier")
        h = {"X-ELS-APIKey": self.credentials.api_key, "Accept": "application/json"}
        if self.credentials.insttoken:
            h["X-ELS-Insttoken"] = self.credentials.insttoken
        return h

    async def _search(self, query: str, start: int, count: int) -> tuple[Any, httpx.Response]:
        async def call() -> tuple[Any, httpx.Response]:
            resp = await self.http.request(
                "GET",
                BASE,
                params={"query": query, "start": start, "count": count, "view": "STANDARD"},
                headers=self._headers(),
            )
            assert resp is not None
            return resp.json(), resp

        return await self.guarded(call)

    async def search(self, query: SearchQuery) -> ProviderSearchResult:
        t = self.translation(query)
        if t.mode == "doi":
            t.params = {"query": f"DOI({t.params['doi']})", "view": "STANDARD"}
        elif t.mode == "pmid":
            t.params = {"query": f"PMID({t.params['pmid']})", "view": "STANDARD"}
        q = str(t.params["query"])
        warnings: list[str] = []
        items: list[Publication] = []
        total: int | None = None
        start = 0
        limit = min(query.max_results, MAX_START)
        if query.max_results > MAX_START:
            warnings.append(f"Scopus Search tanpa cursor dibatasi {MAX_START} hasil.")
        while len(items) < limit:
            count = min(PAGE, limit - len(items))
            data, _ = await self._search(q, start, count)
            sr = data.get("search-results") or {}
            total = int(sr.get("opensearch:totalResults") or 0)
            entries = [e for e in (sr.get("entry") or []) if "error" not in e]
            items.extend(self.normalize(e) for e in entries)
            start += len(entries)
            if not entries or start >= total:
                break
        return self.result(t, items, total, warnings)

    async def get_by_doi(self, dois: list[str]) -> dict[str, Publication | None]:
        out: dict[str, Publication | None] = {}
        for raw in dois:
            d = normalize_doi(raw)
            if d is None:
                out[raw] = None
                continue
            res = await self.search(SearchQuery(doi=d, max_results=1))
            out[d] = next((p for p in res.items if p.identifiers.doi == d), None)
        return out

    async def test_connection(self) -> ConnectionResult:
        t0 = time.perf_counter()
        data, resp = await self._search("DOI(10.1038/nature14539)", 0, 1)
        sr = data.get("search-results") or {}
        found = int(sr.get("opensearch:totalResults") or 0)
        quota = {
            "weekly_limit": resp.headers.get("X-RateLimit-Limit"),
            "remaining": resp.headers.get("X-RateLimit-Remaining"),
            "reset": resp.headers.get("X-RateLimit-Reset"),
        }
        self.last_status = ProviderStatus.CONNECTED
        level = "institutional_token" if self.credentials.insttoken else "api_key"
        detail = (
            f"Terhubung ke Scopus ({level}). Uji DOI ditemukan: {found}. "
            "Level entitlement final terlihat dari kelengkapan field hasil pencarian."
        )
        return ConnectionResult(
            ProviderStatus.CONNECTED, self.elapsed_ms(t0), detail, quota=quota, access_level=level
        )

    @staticmethod
    def normalize(e: Mapping[str, Any]) -> Publication:
        count = e.get("citedby-count")
        now = utcnow_iso()
        eid = e.get("eid")
        link = next((lk.get("@href") for lk in (e.get("link") or []) if lk.get("@ref") == "scopus"), None)
        creator = e.get("dc:creator")
        issn = [x for x in [e.get("prism:issn"), e.get("prism:eIssn")] if x]
        return Publication(
            provider="scopus",
            provider_record_id=eid,
            title=e.get("dc:title"),
            authors=[Author(name=creator)] if creator else [],  # STANDARD view: penulis pertama saja
            year=year_from_text(e.get("prism:coverDate")),
            venue=e.get("prism:publicationName"),
            issn=issn,
            document_type=e.get("subtypeDescription"),
            identifiers=Identifiers(
                doi=normalize_doi(e.get("prism:doi")), scopus_eid=eid, pmid=e.get("pubmed-id")
            ),
            is_open_access=(str(e.get("openaccessFlag")).lower() == "true")
            if "openaccessFlag" in e
            else None,
            citation_count=CitationCount(provider="scopus", count=int(count), retrieved_at=now)
            if count is not None and str(count).isdigit()
            else None,
            source_url=link,
            retrieved_at=now,
            access_note="Scopus STANDARD view: hanya penulis pertama; abstrak tidak disertakan.",
        )
