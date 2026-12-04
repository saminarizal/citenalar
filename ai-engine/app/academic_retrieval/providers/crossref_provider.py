"""Crossref REST API (https://api.crossref.org).

Pool: polite bila contact email diisi (parameter `mailto`), selain itu public.
Batas resmi (per 2026-12): public DOI 5 rps/konk.1, list 1 rps/konk.1; polite DOI 10 rps/konk.3,
list 3 rps/konk.3. Kebijakan di bawah sedikit lebih rendah dari batas itu.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from app.academic_retrieval.metadata_normalizer import (
    Author,
    CitationCount,
    Identifiers,
    ProviderSearchResult,
    Publication,
    SearchQuery,
    normalize_doi,
    strip_markup,
    utcnow_iso,
    year_from_parts,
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

BASE = "https://api.crossref.org"
# Hanya field yang valid untuk `select` di route /works (diverifikasi live 2026-12-05;
# `language` TIDAK tersedia sebagai select).
SELECT = (
    "DOI,title,author,issued,container-title,publisher,type,is-referenced-by-count,ISSN,abstract,URL,license"
)
PAGE = 100

POLITE = {"default": RatePolicy(8, 2), "list": RatePolicy(2.5, 2)}
PUBLIC = {"default": RatePolicy(4, 1), "list": RatePolicy(0.9, 1)}


class CrossrefProvider(HttpProvider):
    info = ProviderInfo(
        id="crossref",
        display_name="Crossref",
        reference_category="A",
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
                C.ABSTRACT,
                C.CITATIONS,
                C.TEST_CONNECTION,
            }
        ),
        requires_api_key=False,
        homepage="https://www.crossref.org/documentation/retrieve-metadata/rest-api/",
        notes=["Isi email kontak agar memakai polite pool (batas lebih tinggi)."],
    )
    rate_policies = POLITE  # client dibuat sekali; pool ditentukan oleh ada/tidaknya mailto per request

    def _params(self, extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
        p: dict[str, Any] = dict(extra or {})
        if self.credentials.contact_email:
            p["mailto"] = self.credentials.contact_email
        return p

    def _endpoint(self, kind: str) -> str:
        # Tanpa mailto, pakai kelas endpoint "public" yang lebih ketat.
        if self.credentials.contact_email:
            return kind
        return f"public_{kind}"

    def policies(self) -> Mapping[str, RatePolicy]:
        return {**POLITE, "public_default": PUBLIC["default"], "public_list": PUBLIC["list"]}

    async def search(self, query: SearchQuery) -> ProviderSearchResult:
        params: dict[str, Any] = {"select": SELECT}
        warnings: list[str] = []
        if query.doi:
            found = await self.get_by_doi([query.doi])
            hits = [p for p in found.values() if p is not None]
            return ProviderSearchResult(
                provider=self.id,
                items=hits,
                total=len(hits),
                translated_query={"doi": normalize_doi(query.doi)},
            )
        bib = " ".join(x for x in [query.title, query.keywords] if x)
        if bib:
            params["query.bibliographic"] = bib
        if query.author:
            params["query.author"] = query.author
        if bib or query.author:
            # Dengan cursor paging, Crossref TIDAK mengurutkan berdasarkan relevansi kecuali
            # sort=score diminta eksplisit (diverifikasi live 2026-12-05).
            params["sort"] = "score"
            params["order"] = "desc"
        filters = []
        if query.year_from:
            filters.append(f"from-pub-date:{query.year_from}")
        if query.year_to:
            filters.append(f"until-pub-date:{query.year_to}")
        if filters:
            params["filter"] = ",".join(filters)
        if query.title and query.keywords:
            warnings.append(
                "Crossref tidak memisahkan judul dan kata kunci; keduanya digabung dalam query.bibliographic."
            )

        items: list[Publication] = []
        total: int | None = None
        cursor: str | None = "*"
        while len(items) < query.max_results:
            rows = min(PAGE, query.max_results - len(items))
            page_params = self._params({**params, "rows": rows, "cursor": cursor})

            async def call(pp: dict[str, Any] = page_params) -> Any:
                resp = await self.http.request(
                    "GET", f"{BASE}/works", params=pp, endpoint_class=self._endpoint("list")
                )
                assert resp is not None
                return resp.json()

            data = await self.guarded(call)
            msg = data.get("message", {})
            total = msg.get("total-results", total)
            batch = msg.get("items", [])
            items.extend(self.normalize(it) for it in batch)
            cursor = msg.get("next-cursor")
            if not batch or not cursor or len(batch) < rows:
                break
        return ProviderSearchResult(
            provider=self.id,
            items=items[: query.max_results],
            total=total,
            warnings=warnings,
            translated_query={k: v for k, v in params.items() if k != "select"},
        )

    async def get_by_doi(self, dois: list[str]) -> dict[str, Publication | None]:
        out: dict[str, Publication | None] = {}
        for raw in dois:
            doi = normalize_doi(raw)
            if doi is None:
                out[raw] = None
                continue

            async def call(d: str = doi) -> Any:
                resp = await self.http.request(
                    "GET",
                    f"{BASE}/works/{quote(d, safe='/')}",
                    params=self._params(),
                    endpoint_class=self._endpoint("default"),
                    allow_404=True,
                )
                return None if resp is None else resp.json()

            data = await self.guarded(call)
            out[doi] = None if data is None else self.normalize(data.get("message", {}))
        return out

    async def test_connection(self) -> ConnectionResult:
        t0 = time.perf_counter()

        async def call() -> Any:
            return await self.http.request(
                "GET",
                f"{BASE}/works",
                params=self._params({"rows": 0}),
                endpoint_class=self._endpoint("list"),
            )

        resp = await self.guarded(call)
        assert resp is not None
        pool = resp.headers.get("x-api-pool", "unknown")
        quota = {
            "pool": pool,
            "rate_limit": resp.headers.get("x-rate-limit-limit"),
            "rate_interval": resp.headers.get("x-rate-limit-interval"),
            "concurrency_limit": resp.headers.get("x-concurrency-limit"),
        }
        status = ProviderStatus.CONNECTED
        self.last_status = status
        detail = "Terhubung ke Crossref." + (
            "" if self.credentials.contact_email else " Tambahkan email kontak untuk polite pool."
        )
        return ConnectionResult(status, self.elapsed_ms(t0), detail, quota=quota, access_level=pool)

    @staticmethod
    def normalize(m: Mapping[str, Any]) -> Publication:
        doi = normalize_doi(m.get("DOI"))
        titles = m.get("title") or []
        venues = m.get("container-title") or []
        authors = []
        for a in m.get("author") or []:
            given, family = a.get("given"), a.get("family")
            name = " ".join(x for x in [given, family] if x) or a.get("name") or ""
            if name:
                authors.append(Author(name=name, given=given, family=family, orcid=a.get("ORCID")))
        count = m.get("is-referenced-by-count")
        now = utcnow_iso()
        return Publication(
            provider="crossref",
            provider_record_id=doi,
            title=strip_markup(titles[0]) if titles else None,
            authors=authors,
            year=year_from_parts((m.get("issued") or {}).get("date-parts")),
            venue=venues[0] if venues else None,
            publisher=m.get("publisher"),
            issn=list(m.get("ISSN") or []),
            document_type=m.get("type"),
            language=m.get("language"),
            abstract=strip_markup(m.get("abstract")),
            identifiers=Identifiers(doi=doi),
            citation_count=CitationCount(provider="crossref", count=int(count), retrieved_at=now)
            if isinstance(count, int)
            else None,
            source_url=m.get("URL") or (f"https://doi.org/{doi}" if doi else None),
            retrieved_at=now,
        )
