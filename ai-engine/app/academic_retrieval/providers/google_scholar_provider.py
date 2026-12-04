"""Google Scholar & Google Scholar Profile — MANUAL IMPORT ONLY (ADR-0006).

Google tidak menyediakan API publik resmi untuk Scholar dan meminta perangkat otomatis menghormati
robots.txt. CiteNalar TIDAK mengakses Scholar secara otomatis: hanya membangun URL yang dibuka
pengguna di browsernya sendiri, lalu pengguna mengimpor hasil ekspor (BibTeX/EndNote/RIS/PoP).
"""

from __future__ import annotations

from urllib.parse import urlencode

from app.academic_retrieval.metadata_normalizer import ProviderSearchResult, Publication, SearchQuery
from app.academic_retrieval.providers.base_provider import (
    BaseAcademicProvider,
    CapabilityNotSupportedError,
    ConnectionResult,
    ProviderInfo,
    ProviderStatus,
)

SCHOLAR = "https://scholar.google.com/scholar"
SCHOLAR_AUTHORS = "https://scholar.google.com/citations"


def browser_search_url(q: SearchQuery) -> str:
    """URL pencarian untuk dibuka di browser pengguna (bukan diambil oleh CiteNalar)."""
    terms: list[str] = []
    if q.keywords:
        terms.append(q.keywords)
    if q.title:
        terms.append(f'allintitle: "{q.title}"' if not q.keywords else f'"{q.title}"')
    if q.author:
        terms.append(f'author:"{q.author}"')
    if q.doi:
        terms.append(q.doi)
    params: dict[str, str | int] = {"q": " ".join(terms)}
    if q.year_from:
        params["as_ylo"] = q.year_from
    if q.year_to:
        params["as_yhi"] = q.year_to
    return f"{SCHOLAR}?{urlencode(params)}"


def browser_author_profile_url(name: str) -> str:
    return f"{SCHOLAR_AUTHORS}?{urlencode({'view_op': 'search_authors', 'mauthors': name})}"


class _ManualOnly(BaseAcademicProvider):
    def __init__(self) -> None:
        super().__init__()
        self.last_status = ProviderStatus.MANUAL_IMPORT_ONLY

    async def search(self, query: SearchQuery) -> ProviderSearchResult:
        raise CapabilityNotSupportedError(
            f"{self.id}: pencarian otomatis tidak tersedia. Buka di browser lalu impor hasil ekspor."
        )

    async def get_by_doi(self, dois: list[str]) -> dict[str, Publication | None]:
        raise CapabilityNotSupportedError(f"{self.id}: lookup otomatis tidak tersedia.")

    async def test_connection(self) -> ConnectionResult:
        return ConnectionResult(
            ProviderStatus.MANUAL_IMPORT_ONLY,
            None,
            "Tidak ada API resmi; gunakan pencarian di browser + impor file.",
        )


class GoogleScholarProvider(_ManualOnly):
    info = ProviderInfo(
        id="gscholar",
        display_name="Google Scholar",
        reference_category="A",
        access_mode="manual_import",
        capabilities=frozenset(),
        requires_api_key=False,
        homepage="https://scholar.google.com/intl/en/scholar/help.html",
        notes=[
            "Buka pencarian di browser Anda, ekspor (BibTeX/EndNote/RefMan) atau gunakan file "
            "Publish or Perish, lalu impor ke CiteNalar."
        ],
    )


class GoogleScholarProfileProvider(_ManualOnly):
    info = ProviderInfo(
        id="gscholar_profile",
        display_name="Google Scholar Profile",
        reference_category="A",
        access_mode="manual_import",
        capabilities=frozenset(),
        requires_api_key=False,
        homepage="https://scholar.google.com/intl/en/scholar/citations.html",
        notes=["Ekspor daftar publikasi dari profil (pilih semua → Export) lalu impor ke CiteNalar."],
    )
