"""LIVE tests terhadap API asli (`pytest -m live`). Dijalankan di CI (.github/workflows/live-providers.yml).

Kredensial dibaca dari environment (GitHub Secrets) dan tidak pernah dicetak:
  CITENALAR_CONTACT_EMAIL, OPENALEX_API_KEY, NCBI_API_KEY, S2_API_KEY, ELSEVIER_API_KEY, ELSEVIER_INSTTOKEN,
  SERPAPI_API_KEY (opsional; uji Google Scholar via SerpApi memakai 1 pencarian kuota per run)
Provider yang butuh key di-SKIP (bukan lulus) bila key tidak tersedia.
Referensi uji: Deep learning (LeCun, Bengio, Hinton), Nature 2015, DOI 10.1038/nature14539, PMID 26017442.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest

from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import SearchQuery
from app.academic_retrieval.providers._http_base import HttpProvider
from app.academic_retrieval.providers.base_provider import ProviderCredentials, ProviderStatus
from app.academic_retrieval.providers.crossref_provider import CrossrefProvider
from app.academic_retrieval.providers.openalex_provider import OpenAlexProvider
from app.academic_retrieval.providers.pubmed_provider import PubMedProvider
from app.academic_retrieval.providers.scopus_provider import ScopusProvider
from app.academic_retrieval.providers.semantic_scholar_provider import SemanticScholarProvider
from app.academic_retrieval.providers.serpapi_scholar_provider import SerpApiScholarProvider

pytestmark = pytest.mark.live

DOI = "10.1038/nature14539"
MISSING_DOI = "10.1234/citenalar-live-test-does-not-exist-0001"
EMAIL = os.environ.get("CITENALAR_CONTACT_EMAIL") or None


def env(name: str) -> str | None:
    v = os.environ.get(name, "").strip()
    return v or None


async def _make(
    cls: type[HttpProvider], key_env: str | None = None, required: bool = False, inst_env: str | None = None
) -> HttpProvider:
    key = env(key_env) if key_env else None
    if required and not key:
        pytest.skip(f"{key_env} tidak tersedia — {cls.__name__} tidak diuji (BUKAN lulus)")
    p = cls()
    p.set_credentials(
        ProviderCredentials(api_key=key, insttoken=env(inst_env) if inst_env else None, contact_email=EMAIL)
    )
    return p


@pytest.fixture
async def crossref() -> AsyncIterator[HttpProvider]:
    p = await _make(CrossrefProvider)
    yield p
    await p.aclose()


async def test_crossref_live(crossref: HttpProvider) -> None:
    conn = await crossref.test_connection()
    assert conn.status is ProviderStatus.CONNECTED
    found = await crossref.get_by_doi([DOI, MISSING_DOI])
    pub = found[DOI]
    assert pub is not None and pub.title == "Deep learning" and pub.year == 2015 and pub.venue == "Nature"
    assert found[MISSING_DOI] is None
    res = await crossref.search(
        SearchQuery(title="Deep learning", author="LeCun", year_from=2015, year_to=2015, max_results=5)
    )
    assert any(p.identifiers.doi == DOI for p in res.items)


async def test_crossref_retraction_notices_live(crossref: HttpProvider) -> None:
    # 10.1021/am300292v ditarik (Retraction Watch, 2019); 10.1038/nature14539 tanpa pemberitahuan.
    retracted = "10.1021/am300292v"
    assert isinstance(crossref, CrossrefProvider)
    out = await crossref.get_notices([retracted, DOI])
    assert any(n.type == "retraction" for n in out[retracted])
    assert out[DOI] == []
    pub = (await crossref.get_by_doi([retracted]))[retracted]
    assert pub is not None and any(n.type == "retraction" for n in pub.notices)


async def test_openalex_live() -> None:
    p = await _make(OpenAlexProvider, "OPENALEX_API_KEY", required=True)
    try:
        conn = await p.test_connection()
        assert conn.status is ProviderStatus.CONNECTED
        found = await p.get_by_doi([DOI, MISSING_DOI])
        pub = found[DOI]
        assert pub is not None and pub.year == 2015 and pub.citation_count is not None
        assert found[MISSING_DOI] is None
        res = await p.search(
            SearchQuery(keywords="deep learning", year_from=2015, year_to=2015, max_results=5)
        )
        assert res.items and res.total
    finally:
        await p.aclose()


async def test_pubmed_live() -> None:
    p = await _make(PubMedProvider, "NCBI_API_KEY")
    try:
        conn = await p.test_connection()
        assert conn.status is ProviderStatus.CONNECTED
        found = await p.get_by_doi([DOI])
        pub = found[DOI]
        assert pub is not None and pub.identifiers.pmid == "26017442" and pub.abstract
        res = await p.search(
            SearchQuery(keywords="citation errors", year_from=2020, year_to=2024, max_results=5)
        )
        assert len(res.items) == 5 and res.total and res.total > 5
    finally:
        await p.aclose()


async def test_semantic_scholar_live() -> None:
    p = await _make(SemanticScholarProvider, "S2_API_KEY")
    try:
        await _s2_checks(p)
    except ProviderError as err:
        # Tanpa key, S2 memakai pool anonim bersama yang bisa 429 di panggilan mana pun.
        # Itu bukan kegagalan CiteNalar, tapi juga bukan bukti lulus. Dengan key, 429 = gagal.
        if err.status is ProviderStatus.RATE_LIMITED and not env("S2_API_KEY"):
            pytest.skip("Pool anonim Semantic Scholar sedang di-throttle (429) — tidak diuji (BUKAN lulus)")
        await _s2_diagnostics(p)
        raise
    finally:
        await p.aclose()


async def _s2_diagnostics(p: HttpProvider) -> None:
    """Cetak jejak request (URL tanpa secret) + header balasan S2 untuk mendiagnosis 429. Key tidak dicetak."""
    import asyncio

    import httpx

    print("--- S2 request log (waktu UTC, status, percobaan, latensi) ---")
    for r in p.http._log.recent(50):
        print(f"{r.at}  {r.status}  attempt={r.attempt}  {r.latency_ms}ms  {r.method} {r.url}")
    key = env("S2_API_KEY")
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    async with httpx.AsyncClient(timeout=20) as c:
        for label, headers in (("dengan key", {"x-api-key": key or ""}), ("tanpa key", {})):
            await asyncio.sleep(3)
            r = await c.get(url, params={"query": "citation", "limit": 1, "fields": "title"}, headers=headers)
            shown = {
                k: v for k, v in r.headers.items() if k.lower().startswith(("x-", "retry", "via", "date"))
            }
            print(f"--- probe {label}: HTTP {r.status_code} {r.text[:160]!r} headers={shown}")
    raw = os.environ.get("S2_API_KEY", "")
    print(f"--- panjang key: {len(raw.strip())} karakter; spasi/baris baru di tepi: {raw != raw.strip()}")


async def _s2_checks(p: HttpProvider) -> None:
    conn = await p.test_connection()
    assert conn.status is ProviderStatus.CONNECTED
    # DOI diambil dari hasil pencarian S2 sendiri: cakupan lookup DOI S2 tidak sama dengan
    # Crossref (10.1038/nature14539 → 404 di S2). 404 berarti "tidak ditemukan di S2", bukan palsu.
    res = await p.search(SearchQuery(keywords="citation hallucination large language models", max_results=20))
    assert res.items
    sample = next((x for x in res.items if x.identifiers.doi), None)
    assert sample is not None, "tidak ada hasil S2 ber-DOI pada 20 teratas"
    doi = sample.identifiers.doi
    assert doi is not None
    found = await p.get_by_doi([doi, MISSING_DOI])
    hit = found[doi]
    assert hit is not None and hit.title == sample.title
    assert found[MISSING_DOI] is None


async def test_scopus_live() -> None:
    p = await _make(ScopusProvider, "ELSEVIER_API_KEY", required=True, inst_env="ELSEVIER_INSTTOKEN")
    try:
        try:
            conn = await p.test_connection()
        except ProviderError as err:
            # Hasil yang sah & informatif dari runner CI (di luar jaringan kampus): catat dan laporkan.
            assert err.status in {
                ProviderStatus.SUBSCRIPTION_REQUIRED,
                ProviderStatus.AUTHENTICATION_REQUIRED,
            }
            pytest.skip(f"Scopus: {err.status.value} dari runner CI — {err.message[:120]}")
        assert conn.status is ProviderStatus.CONNECTED
        found = await p.get_by_doi([DOI])
        assert found[DOI] is not None
    finally:
        await p.aclose()


async def test_unified_search_live_merges_crossref_and_pubmed(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Resolusi identitas lintas sumber dengan data asli: DOI yang sama → satu klaster ber-PMID."""
    from app.academic_retrieval.cache import SearchCache
    from app.academic_retrieval.orchestrator import JobState, RunState, SearchOptions, SearchOrchestrator
    from app.academic_retrieval.registry import ProviderRegistry

    reg = ProviderRegistry()
    reg.set_contact_email(EMAIL)
    if env("NCBI_API_KEY"):
        reg.set_credentials("pubmed", env("NCBI_API_KEY"), None)
    orch = SearchOrchestrator(reg, SearchCache(tmp_path / "engine.db"))
    try:
        job = orch.start(SearchQuery(doi=DOI), SearchOptions(providers=["crossref", "pubmed"]))
        assert job.task is not None
        await job.task
        assert job.state is JobState.COMPLETED
        assert {r.provider: r.state for r in job.runs.values()} == {
            "crossref": RunState.COMPLETED,
            "pubmed": RunState.COMPLETED,
        }
        assert len(job.records) == 1
        rec = job.records[0]
        assert rec.sources == ["crossref", "pubmed"]
        assert rec.identifiers.pmid == "26017442" and rec.identifiers.doi == DOI
        assert {c.provider for c in rec.citation_counts} == {"crossref"}  # PubMed tidak memberi jumlah sitasi
    finally:
        await orch.aclose()
        await reg.aclose()


async def test_openalex_phase3_translation_live() -> None:
    """Asumsi Phase 3 yang hanya bisa dibuktikan dengan API asli: boolean di `search`,
    filter `pmid:`, `title.search`, dan `primary_location.source.issn`."""
    p = await _make(OpenAlexProvider, "OPENALEX_API_KEY", required=True)
    try:
        res = await p.search(
            SearchQuery(keywords='"deep learning" NOT survey', year_from=2015, year_to=2015, max_results=5)
        )
        assert res.translated_query["search"] == '"deep learning" NOT survey'
        assert res.items and res.total
        assert all(p.year == 2015 for p in res.items)

        by_pmid = await p.search(SearchQuery(pmid="26017442"))
        assert [x.identifiers.doi for x in by_pmid.items] == [DOI]

        by_title_issn = await p.search(
            SearchQuery(title="Deep learning", issn="0028-0836", year_from=2015, year_to=2015, max_results=25)
        )
        assert any(x.identifiers.doi == DOI for x in by_title_issn.items)
        assert all("0028-0836" in x.issn for x in by_title_issn.items if x.issn)
    finally:
        await p.aclose()


async def test_scopus_phase3_translation_live() -> None:
    p = await _make(ScopusProvider, "ELSEVIER_API_KEY", required=True, inst_env="ELSEVIER_INSTTOKEN")
    try:
        try:
            res = await p.search(
                SearchQuery(
                    keywords='"deep learning" AND nature NOT survey',
                    year_from=2015,
                    year_to=2015,
                    max_results=5,
                )
            )
        except ProviderError as err:
            assert err.status in {
                ProviderStatus.SUBSCRIPTION_REQUIRED,
                ProviderStatus.AUTHENTICATION_REQUIRED,
            }
            pytest.skip(f"Scopus: {err.status.value} dari runner CI — {err.message[:120]}")
        assert res.translated_query["query"].endswith("AND NOT TITLE-ABS-KEY(survey)")
        assert res.items
        by_pmid = await p.search(SearchQuery(pmid="26017442"))
        assert any(x.identifiers.doi == DOI for x in by_pmid.items)
    finally:
        await p.aclose()


async def test_reference_verification_live() -> None:
    """Vertical slice M-A dengan API asli: paper nyata ditemukan; referensi rekaan → ≥2 indikator."""
    from app.academic_retrieval.registry import ProviderRegistry
    from app.decision_engine import decide
    from app.metadata_verification import MetadataVerifier, ReferenceInput

    reg = ProviderRegistry()
    reg.set_contact_email(EMAIL)
    for pid, key in (("openalex", "OPENALEX_API_KEY"), ("s2", "S2_API_KEY"), ("pubmed", "NCBI_API_KEY")):
        if env(key):
            reg.set_credentials(pid, env(key), None)
    providers = ["crossref", "pubmed"] + [
        p for p, k in (("openalex", "OPENALEX_API_KEY"), ("s2", "S2_API_KEY")) if env(k)
    ]
    v = MetadataVerifier(reg)
    try:
        real = await v.verify(
            ReferenceInput(
                doi=DOI,
                title="Deep learning",
                authors=["LeCun", "Bengio", "Hinton"],
                year=2015,
                venue="Nature",
            ),
            providers,
        )
        assert real.existence == "found" and real.severity == "none" and not real.indicators
        assert decide(real).final_status == "insufficient_evidence"

        fake = await v.verify(
            ReferenceInput(
                doi="10.9999/citenalar.fabricated.2031",
                title="Quantum citation entanglement in medieval spreadsheet ecosystems",
                authors=["Fakeauthor"],
                year=2031,
            ),
            providers,
        )
        assert fake.existence == "not_found"
        assert {"I1", "I3"} <= {i.code for i in fake.indicators}
        assert decide(fake).final_status == "suspected_fabricated"
    finally:
        await reg.aclose()


async def test_serpapi_scholar_live() -> None:
    """Uji koneksi (Account API, gratis) + satu pencarian 10 hasil (1 kuota)."""
    p = await _make(SerpApiScholarProvider, "SERPAPI_API_KEY", required=True)
    try:
        conn = await p.test_connection()
        if conn.status is ProviderStatus.RATE_LIMITED:
            pytest.skip("SerpApi: kuota bulan ini habis — pencarian tidak diuji (BUKAN lulus)")
        assert conn.status is ProviderStatus.CONNECTED
        res = await p.search(SearchQuery(title="Deep learning", author="LeCun", max_results=10))
        assert res.items, "Google Scholar via SerpApi tidak mengembalikan hasil"
        top = res.items[0]
        assert top.title and "deep learning" in top.title.lower()
        assert top.abstract is None and top.citation_count is not None and top.citation_count.count > 10000
        assert any(i.year == 2015 for i in res.items[:3])
    finally:
        await p.aclose()
