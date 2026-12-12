"""OpenAlex API (https://api.openalex.org).

Sejak 13 Feb 2026 API key wajib untuk penggunaan produksi; key gratis memberi kredit harian
(usage-based pricing). Rate dengan key: 30 rps umum, 2 rps untuk heavy search.
Kebijakan konservatif di bawah ini; sisa budget ditampilkan lewat /rate-limit.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any, ClassVar

from app.academic_retrieval.errors import not_configured
from app.academic_retrieval.metadata_normalizer import (
    Author,
    CitationCount,
    Identifiers,
    ProviderSearchResult,
    Publication,
    SearchQuery,
    normalize_doi,
    reconstruct_inverted_abstract,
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

BASE = "https://api.openalex.org"
PAGE = 100
DOI_BATCH = 50  # filter doi:a|b|c — dibatasi agar URL tidak terlalu panjang
SELECT = (
    "id,doi,display_name,publication_year,authorships,primary_location,type,language,"
    "open_access,cited_by_count,abstract_inverted_index,ids,biblio"
)


class OpenAlexProvider(HttpProvider):
    info = ProviderInfo(
        id="openalex",
        display_name="OpenAlex",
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
                C.AUTHOR_INFO,
                C.CITATIONS,
                C.REFERENCES,
                C.RELATED,
                C.FULLTEXT_AVAILABILITY,
                C.OA_STATUS,
                C.TEST_CONNECTION,
            }
        ),
        requires_api_key=True,
        homepage="https://developers.openalex.org",
        key_signup_url="https://openalex.org/settings/api",
        notes=["API key wajib sejak 13 Feb 2026 (gratis, kredit harian).", "Data CC0."],
    )
    rate_policies: ClassVar[Mapping[str, RatePolicy]] = {
        "default": RatePolicy(8, 4),
        "search": RatePolicy(1.5, 1),
    }

    def _params(self, extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
        if not self.credentials.api_key:
            raise not_configured(self.id, "API key OpenAlex")
        p: dict[str, Any] = {"api_key": self.credentials.api_key}
        if self.credentials.contact_email:
            p["mailto"] = self.credentials.contact_email
        p.update(extra or {})
        return p

    async def _get(self, path: str, params: Mapping[str, Any], endpoint: str = "default") -> Any:
        async def call() -> Any:
            resp = await self.http.request("GET", f"{BASE}{path}", params=params, endpoint_class=endpoint)
            assert resp is not None
            return resp.json()

        return await self.guarded(call)

    async def source_by_issn(self, issn: str) -> Any | None:
        """Profil sumber (jurnal) OpenAlex berdasarkan ISSN: negara, nama, DOAJ. None = tidak dikenal."""
        resp = await self.http.request(
            "GET",
            f"{BASE}/sources/issn:{issn}",
            params=self._params(
                {"select": "id,display_name,country_code,issn_l,issn,host_organization_name,is_in_doaj"}
            ),
            allow_404=True,
        )
        return resp.json() if resp is not None else None

    async def _resolve_author(self, name: str) -> tuple[str | None, str | None]:
        data = await self._get(
            "/authors", self._params({"search": name, "per_page": 1, "select": "id,display_name"}), "search"
        )
        results = data.get("results") or []
        if not results:
            return None, None
        return results[0]["id"].rsplit("/", 1)[-1], results[0].get("display_name")

    async def search(self, query: SearchQuery) -> ProviderSearchResult:
        t = self.translation(query)
        if t.mode != "search":
            return await self.identifier_lookup(t)
        warnings: list[str] = []
        params: dict[str, Any] = dict(t.params)
        filters = [f for f in str(params.pop("filter", "")).split(",") if f]
        for name in t.author_lookup:
            author_id, author_name = await self._resolve_author(name)
            if author_id is None:
                warnings.append(f"Penulis '{name}' tidak ditemukan di OpenAlex; filter penulis diabaikan.")
            else:
                filters.append(f"authorships.author.id:{author_id}")
                warnings.append(
                    f"Penulis dicocokkan ke profil OpenAlex teratas: {author_name} ({author_id}). "
                    "Periksa bila nama penulis ambigu."
                )
        if filters:
            params["filter"] = ",".join(filters)

        endpoint = "search" if "search" in params or "title.search" in params.get("filter", "") else "default"
        items: list[Publication] = []
        total: int | None = None
        cursor: str | None = "*"
        while len(items) < query.max_results:
            per_page = min(PAGE, query.max_results - len(items))
            data = await self._get(
                "/works",
                self._params({**params, "per_page": per_page, "cursor": cursor, "select": SELECT}),
                endpoint,
            )
            meta = data.get("meta") or {}
            total = meta.get("count", total)
            batch = data.get("results") or []
            items.extend(self.normalize(w) for w in batch)
            cursor = meta.get("next_cursor")
            if not batch or not cursor or len(batch) < per_page:
                break
        t.params = params  # parameter final (termasuk ID penulis) untuk reproducibility
        return self.result(t, items[: query.max_results], total, warnings)

    async def get_by_pmid(self, pmids: list[str]) -> dict[str, Publication | None]:
        out: dict[str, Publication | None] = dict.fromkeys(pmids)
        for i in range(0, len(pmids), DOI_BATCH):
            chunk = pmids[i : i + DOI_BATCH]
            data = await self._get(
                "/works",
                self._params({"filter": f"pmid:{'|'.join(chunk)}", "per_page": len(chunk), "select": SELECT}),
            )
            for w in data.get("results") or []:
                pub = self.normalize(w)
                if pub.identifiers.pmid in out:
                    out[pub.identifiers.pmid] = pub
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
        for i in range(0, len(valid), DOI_BATCH):
            chunk = valid[i : i + DOI_BATCH]
            data = await self._get(
                "/works",
                self._params({"filter": "doi:" + "|".join(chunk), "per_page": len(chunk), "select": SELECT}),
            )
            for w in data.get("results") or []:
                pub = self.normalize(w)
                if pub.identifiers.doi in out:
                    out[pub.identifiers.doi] = pub
        return out

    async def test_connection(self) -> ConnectionResult:
        t0 = time.perf_counter()
        data = await self._get("/rate-limit", self._params())
        rl = data.get("rate_limit") or {}
        self.last_status = ProviderStatus.CONNECTED
        quota = {
            k: rl.get(k)
            for k in ("daily_budget_usd", "daily_used_usd", "daily_remaining_usd", "prepaid_balance_usd")
            if k in rl
        }
        detail = "Terhubung ke OpenAlex."
        if "daily_remaining_usd" in rl:
            detail += f" Sisa kredit hari ini: {rl['daily_remaining_usd']} USD."
        return ConnectionResult(
            ProviderStatus.CONNECTED, self.elapsed_ms(t0), detail, quota=quota or None, access_level="api_key"
        )

    @staticmethod
    def normalize(w: Mapping[str, Any]) -> Publication:
        ids = w.get("ids") or {}
        doi = normalize_doi(w.get("doi") or ids.get("doi"))
        pmid = ids.get("pmid")
        pmcid = ids.get("pmcid")
        loc = w.get("primary_location") or {}
        source = loc.get("source") or {}
        oa = w.get("open_access") or {}
        authors = []
        for a in w.get("authorships") or []:
            au = a.get("author") or {}
            name = au.get("display_name") or a.get("raw_author_name")
            if name:
                authors.append(Author(name=name, orcid=au.get("orcid")))
        count = w.get("cited_by_count")
        now = utcnow_iso()
        work_id = (w.get("id") or "").rsplit("/", 1)[-1] or None
        return Publication(
            provider="openalex",
            provider_record_id=work_id,
            title=w.get("display_name") or w.get("title"),
            authors=authors,
            year=w.get("publication_year"),
            venue=source.get("display_name"),
            publisher=source.get("host_organization_name"),
            issn=list(source.get("issn") or []),
            document_type=w.get("type"),
            language=w.get("language"),
            abstract=reconstruct_inverted_abstract(w.get("abstract_inverted_index")),
            identifiers=Identifiers(
                doi=doi,
                openalex=work_id,
                pmid=pmid.rsplit("/", 1)[-1] if isinstance(pmid, str) else None,
                pmcid=pmcid.rsplit("/", 1)[-1] if isinstance(pmcid, str) else None,
            ),
            is_open_access=oa.get("is_oa"),
            oa_url=oa.get("oa_url"),
            citation_count=CitationCount(provider="openalex", count=int(count), retrieved_at=now)
            if isinstance(count, int)
            else None,
            source_url=w.get("id"),
            retrieved_at=now,
        )
