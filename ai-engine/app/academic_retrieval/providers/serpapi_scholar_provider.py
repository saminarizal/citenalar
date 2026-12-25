"""Google Scholar lewat SerpApi (https://serpapi.com/google-scholar-api) — OPSIONAL, kunci milik pengguna.

Google tidak menyediakan API resmi untuk Scholar, dan CiteNalar sendiri tidak pernah mengakses Scholar
secara otomatis (ADR-0006, lihat google_scholar_provider). Provider ini memakai layanan pihak ketiga
SerpApi dengan akun dan kunci pengguna sendiri: SerpApi yang mengambil halaman hasil Google Scholar,
CiteNalar hanya menerima JSON-nya. Pengguna memilihnya secara sadar (catatan di halaman API akademik).

Batasan data yang dijaga:
- `snippet` Google adalah potongan teks, BUKAN abstrak: tidak disimpan sebagai `abstract`, sehingga
  tidak pernah dipakai sebagai bukti verifikasi.
- `publication_info.summary` sering terpotong ("…"); nama venue/penulis yang terpotong ditandai.
- DOI tidak disediakan; hanya diambil bila tampak di URL hasil.
- Setiap halaman (maks. 20 hasil) memakai 1 pencarian dari kuota SerpApi pengguna.
"""

from __future__ import annotations

import re
import time
from collections.abc import Mapping
from typing import Any, ClassVar

import httpx

from app.academic_retrieval.errors import ProviderError, not_configured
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

SEARCH = "https://serpapi.com/search.json"
ACCOUNT = "https://serpapi.com/account.json"
PAGE = 20  # batas `num` SerpApi untuk Google Scholar
MAX_RESULTS = 100  # 5 halaman = 5 pencarian kuota per kueri
NO_RESULTS = "hasn't returned any results"
ID = "gscholar_serpapi"

_YEAR = re.compile(r"\b(1[5-9]\d{2}|20\d{2}|2100)\b")
_DOI_IN_URL = re.compile(r"(10\.\d{4,9}/[^\s?#&]+)", re.IGNORECASE)
_ELLIPSIS = ("…", "...")


def _clean(s: str | None) -> str | None:
    if s is None:
        return None
    s = " ".join(s.replace("\xa0", " ").split()).strip(" ,-")
    return s or None


def _truncated(s: str | None) -> bool:
    return bool(s) and any(e in s for e in _ELLIPSIS)  # type: ignore[operator]


def parse_summary(summary: str | None) -> dict[str, Any]:
    """'A Vaswani, N Shazeer… - Advances in neural …, 2017 - proceedings.neurips.cc'
    → penulis, venue, tahun, host. Bagian yang terpotong diberi tanda."""
    out: dict[str, Any] = {"authors": [], "authors_truncated": False, "venue": None, "venue_truncated": False}
    out |= {"year": None, "host": None}
    if not summary:
        return out
    parts = [p.strip() for p in summary.replace("\xa0", " ").split(" - ")]
    if parts:
        names = parts[0]
        out["authors_truncated"] = _truncated(names)
        for e in _ELLIPSIS:
            names = names.replace(e, "")
        out["authors"] = [n for n in (_clean(x) for x in names.split(",")) if n]
    if len(parts) >= 3:
        out["host"] = _clean(parts[-1])
    middle = parts[1] if len(parts) >= 2 else ""
    years = _YEAR.findall(middle)
    if years:
        out["year"] = int(years[-1])
        middle = middle[: middle.rfind(years[-1])]
    venue = _clean(middle)
    if venue and venue.lower() not in {out["host"] or ""}:
        out["venue_truncated"] = _truncated(venue)
        for e in _ELLIPSIS:
            venue = venue.replace(e, "").strip()
        out["venue"] = _clean(venue)
    return out


# Akhiran halaman penerbit yang menempel di URL setelah DOI (mis. medRxiv "…26350091.abstract",
# "…/full.pdf"), bukan bagian DOI.
_URL_SUFFIX = re.compile(
    r"(?:[./](?:abstract|full|pdf|html|epdf|full-text|fulltext|supplemental))+$", re.IGNORECASE
)


def doi_from_url(url: str | None) -> str | None:
    if not url:
        return None
    m = _DOI_IN_URL.search(url)
    if not m:
        return None
    doi = m.group(1).rstrip(".")
    doi = _URL_SUFFIX.sub("", doi).rstrip("./")
    return normalize_doi(doi)


class SerpApiScholarProvider(HttpProvider):
    info = ProviderInfo(
        id=ID,
        display_name="Google Scholar (via SerpApi)",
        reference_category="A",
        access_mode="api",
        capabilities=frozenset(
            {
                C.SEARCH,
                C.KEYWORDS,
                C.BY_TITLE,
                C.BY_AUTHOR,
                C.YEAR_FILTER,
                C.METADATA,
                C.CITATIONS,
                C.TEST_CONNECTION,
            }
        ),
        requires_api_key=True,
        homepage="https://serpapi.com/google-scholar-api",
        key_signup_url="https://serpapi.com/users/sign_up",
        notes=[
            "Opsional. Hasil Google Scholar diambil oleh layanan pihak ketiga SerpApi dengan akun dan "
            "kunci API Anda sendiri; kata kunci pencarian Anda dikirim ke SerpApi.",
            "Google tidak menyediakan API resmi untuk Scholar. Pemakaian tunduk pada ketentuan akun "
            "SerpApi Anda (paket gratis: 250 pencarian/bulan).",
            "Setiap 20 hasil memakai 1 pencarian dari kuota; satu kueri dibatasi 100 hasil.",
            "Cuplikan Google bukan abstrak dan tidak dipakai sebagai bukti verifikasi. DOI hanya "
            "tersedia bila tampak di tautan hasil.",
        ],
    )
    rate_policies: ClassVar[Mapping[str, RatePolicy]] = {"default": RatePolicy(1.0, 1)}

    def status_mapper(self) -> StatusMapper | None:
        def mapper(status: int, resp: httpx.Response) -> ProviderError | None:
            msg = _error_message(resp)
            if status == 401:
                return ProviderError(
                    self.id,
                    ErrorCode.PROVIDER_AUTH_REQUIRED,
                    ProviderStatus.AUTHENTICATION_REQUIRED,
                    "Kunci API SerpApi tidak valid atau sudah dicabut." + (f" ({msg})" if msg else ""),
                    401,
                )
            if status == 429:
                low = (msg or "").lower()
                if "run out" in low or "searches left" in low or "plan" in low:
                    # Kuota bulanan habis: jangan diulang (http 402 tidak termasuk status yang di-retry).
                    return ProviderError(
                        self.id,
                        ErrorCode.PROVIDER_RATE_LIMITED,
                        ProviderStatus.RATE_LIMITED,
                        "Kuota pencarian SerpApi bulan ini sudah habis." + (f" ({msg})" if msg else ""),
                        402,
                    )
                return ProviderError(
                    self.id,
                    ErrorCode.PROVIDER_RATE_LIMITED,
                    ProviderStatus.RATE_LIMITED,
                    "Batas laju per jam SerpApi tercapai; coba lagi nanti." + (f" ({msg})" if msg else ""),
                    429,
                    parse_retry_after(resp.headers.get("Retry-After")),
                )
            return None

        return mapper

    def _params(self, extra: Mapping[str, Any]) -> dict[str, Any]:
        return {**extra, "api_key": self.credentials.api_key or ""}

    def _require_key(self) -> None:
        if not self.credentials.api_key:
            raise not_configured(self.id, "API key SerpApi")

    async def _get(self, url: str, params: Mapping[str, Any]) -> Any:
        self._require_key()

        async def call() -> Any:
            resp = await self.http.request("GET", url, params=self._params(params))
            assert resp is not None
            return resp.json()

        return await self.guarded(call)

    async def search(self, query: SearchQuery) -> ProviderSearchResult:
        t = self.translation(query)
        warnings: list[str] = []
        want = query.max_results
        if want > MAX_RESULTS:
            want = MAX_RESULTS
            warnings.append(
                f"Google Scholar (via SerpApi) dibatasi {MAX_RESULTS} hasil per kueri untuk menghemat kuota."
            )
        pages = (want + PAGE - 1) // PAGE
        warnings.append(f"Kueri ini memakai hingga {pages} pencarian dari kuota SerpApi Anda.")
        items: list[Publication] = []
        total: int | None = None
        start = 0
        while len(items) < want:
            num = min(PAGE, want - len(items))
            data = await self._get(
                SEARCH, {**t.params, "engine": "google_scholar", "num": num, "start": start}
            )
            err = data.get("error") if isinstance(data, dict) else None
            if err and NO_RESULTS in str(err):
                break
            if err:
                raise ProviderError(
                    self.id,
                    ErrorCode.PROVIDER_UNAVAILABLE,
                    ProviderStatus.UNAVAILABLE,
                    f"SerpApi: {err}",
                    502,
                )
            info = data.get("search_information") or {}
            if isinstance(info.get("total_results"), int):
                total = info["total_results"]
            batch = data.get("organic_results") or []
            items.extend(self.normalize(r) for r in batch)
            if len(batch) < num:
                break
            start += len(batch)
        return self.result(t, items[:want], total, warnings)

    async def get_by_doi(self, dois: list[str]) -> dict[str, Publication | None]:
        raise ProviderError(
            self.id,
            ErrorCode.QUERY_UNSUPPORTED,
            self.last_status,
            "Google Scholar (via SerpApi) tidak mendukung lookup DOI; DOI dicari sebagai kata kunci.",
            400,
        )

    async def test_connection(self) -> ConnectionResult:
        """Account API SerpApi: gratis, tidak memakai kuota pencarian."""
        t0 = time.perf_counter()
        data = await self._get(ACCOUNT, {})
        left = data.get("total_searches_left", data.get("plan_searches_left"))
        quota = {
            k: data.get(k)
            for k in (
                "plan_name",
                "searches_per_month",
                "this_month_usage",
                "plan_searches_left",
                "total_searches_left",
            )
            if data.get(k) is not None
        }
        self.last_status = ProviderStatus.CONNECTED
        if isinstance(left, int) and left <= 0:
            self.last_status = ProviderStatus.RATE_LIMITED
            return ConnectionResult(
                ProviderStatus.RATE_LIMITED,
                self.elapsed_ms(t0),
                "Kunci SerpApi valid, tetapi kuota pencarian bulan ini sudah habis.",
                quota=quota,
                access_level=data.get("plan_name"),
            )
        detail = "Terhubung ke SerpApi"
        if isinstance(left, int):
            detail += f": sisa {left} pencarian"
            if isinstance(data.get("searches_per_month"), int):
                detail += f" dari {data['searches_per_month']} per bulan"
        return ConnectionResult(
            ProviderStatus.CONNECTED,
            self.elapsed_ms(t0),
            detail + ".",
            quota=quota,
            access_level=data.get("plan_name"),
        )

    @staticmethod
    def normalize(r: Mapping[str, Any]) -> Publication:
        now = utcnow_iso()
        pinfo = r.get("publication_info") or {}
        parsed = parse_summary(pinfo.get("summary"))
        linked = [a.get("name") for a in (pinfo.get("authors") or []) if a.get("name")]
        names = parsed["authors"] or linked
        cited = ((r.get("inline_links") or {}).get("cited_by") or {}).get("total")
        resources = r.get("resources") or []
        pdf = next((x.get("link") for x in resources if str(x.get("file_format", "")).upper() == "PDF"), None)
        notes: list[str] = []
        if parsed["authors_truncated"]:
            notes.append("daftar penulis terpotong di Google Scholar")
        if parsed["venue_truncated"]:
            notes.append("nama venue terpotong di Google Scholar")
        doc_type = str(r.get("type") or "").lower() or None
        return Publication(
            provider=ID,
            provider_record_id=r.get("result_id"),
            title=_clean(r.get("title")),
            authors=[Author(name=n) for n in names],
            year=parsed["year"],
            venue=parsed["venue"],
            document_type="book" if doc_type == "book" else None,
            identifiers=Identifiers(doi=doi_from_url(r.get("link"))),
            oa_url=pdf,
            citation_count=CitationCount(provider=ID, count=int(cited), retrieved_at=now)
            if isinstance(cited, int)
            else None,
            source_url=r.get("link"),
            retrieved_at=now,
            access_note="; ".join(notes) or None,
        )


def _error_message(resp: httpx.Response) -> str | None:
    try:
        data = resp.json()
    except ValueError:
        return None
    err = data.get("error") if isinstance(data, dict) else None
    return str(err)[:200] if err else None
