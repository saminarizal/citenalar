"""Google Scholar via SerpApi — fixture SINTETIS mengikuti skema dokumentasi SerpApi (serpapi.com/google-scholar-api).
Kebenaran terhadap layanan asli dibuktikan tests/live bila SERPAPI_API_KEY tersedia."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import SearchQuery
from app.academic_retrieval.providers.base_provider import ProviderCredentials, ProviderStatus
from app.academic_retrieval.providers.serpapi_scholar_provider import (
    SerpApiScholarProvider,
    doi_from_url,
    parse_summary,
)
from app.academic_retrieval.query_translator import translate
from app.core.errors import ErrorCode

from .helpers import Recorder, json_response, no_sleep

KEY = "kunci-rahasia-uji"


def _hit(i: int, **over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "position": i,
        "title": f"Judul sintetis {i}",
        "result_id": f"R{i}",
        "link": f"https://contoh.org/artikel/{i}",
        "snippet": "Cuplikan Google yang BUKAN abstrak …",
        "publication_info": {
            "summary": "A Penulis, B Kedua, C Ketiga… - Jurnal Contoh Informatika, 2021 - contoh.org",
            "authors": [{"name": "A Penulis", "author_id": "x1"}],
        },
        "resources": [{"title": "contoh.org", "file_format": "PDF", "link": f"https://contoh.org/{i}.pdf"}],
        "inline_links": {"cited_by": {"total": 40 + i, "cites_id": "c"}, "versions": {"total": 3}},
    }
    return base | over


def _provider(handler: Any) -> tuple[SerpApiScholarProvider, Recorder]:
    rec = Recorder(handler)
    p = SerpApiScholarProvider(transport=rec.transport, sleep=no_sleep)
    p.set_credentials(ProviderCredentials(api_key=KEY))
    return p, rec


def test_parse_summary_variants() -> None:
    s = parse_summary("A Vaswani, N Shazeer, N Parmar… - Advances in neural …, 2017 - proceedings.neurips.cc")
    assert s["authors"] == ["A Vaswani", "N Shazeer", "N Parmar"] and s["authors_truncated"]
    assert s["venue"] == "Advances in neural" and s["venue_truncated"] and s["year"] == 2017
    assert s["host"] == "proceedings.neurips.cc"
    s = parse_summary("JL Harper - Population biology of plants., 1977 - cabdirect.org")
    assert (
        s["authors"] == ["JL Harper"] and s["year"] == 1977 and s["venue"] == "Population biology of plants."
    )
    s = parse_summary("S Arizal - 2024 - repository.contoh.ac.id")
    assert s["year"] == 2024 and s["venue"] is None
    assert parse_summary(None)["authors"] == []


def test_doi_from_url() -> None:
    assert doi_from_url("https://doi.org/10.1038/nature14539") == "10.1038/nature14539"
    assert doi_from_url("https://ieeexplore.ieee.org/abstract/document/123") is None
    assert doi_from_url("https://link.springer.com/article/10.1007/s11042-020-1.") == "10.1007/s11042-020-1"
    # Ditemukan di hasil asli (medRxiv): akhiran halaman bukan bagian DOI.
    url = "https://www.medrxiv.org/content/10.64898/2026.04.02.26350091.abstract"
    assert doi_from_url(url) == "10.64898/2026.04.02.26350091"
    assert doi_from_url("https://www.biorxiv.org/content/10.1101/2020.01.01.123456v2.full.pdf") == (
        "10.1101/2020.01.01.123456v2"
    )
    assert (
        doi_from_url("https://pubs.acs.org/doi/full/10.1021/acs.jcim.3c00001") == "10.1021/acs.jcim.3c00001"
    )


def test_translate_google_scholar_syntax() -> None:
    q = SearchQuery(
        keywords='("citation hallucination" OR fabricated) -survey', author="Rina Contoh", year_from=2020
    )
    t = translate("gscholar_serpapi", q)
    assert t.supported and t.params["as_ylo"] == 2020
    assert t.params["q"] == '"citation hallucination" OR fabricated author:"Rina Contoh" -survey'
    t = translate("gscholar_serpapi", SearchQuery(title="deep learning", journal="Nature"))
    assert t.params["q"] == 'intitle:"deep learning" source:"Nature"'
    # AND lebih kuat daripada OR: "a OR b -c" = a OR (b AND NOT c), tidak bisa ditulis di Scholar.
    assert not translate("gscholar_serpapi", SearchQuery(keywords="a OR b -c")).supported
    t = translate("gscholar_serpapi", SearchQuery(doi="https://doi.org/10.1038/NATURE14539"))
    assert t.mode == "search" and t.params["q"] == '"10.1038/nature14539"' and t.warnings


async def test_requires_key() -> None:
    p = SerpApiScholarProvider(sleep=no_sleep)
    assert p.last_status is ProviderStatus.NOT_CONFIGURED
    with pytest.raises(ProviderError) as ei:
        await p.search(SearchQuery(keywords="x"))
    assert ei.value.status is ProviderStatus.NOT_CONFIGURED


async def test_search_paginates_normalizes_and_never_uses_snippet_as_abstract() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        start = int(req.url.params["start"])
        num = int(req.url.params["num"])
        assert req.url.params["engine"] == "google_scholar" and req.url.params["api_key"] == KEY
        hits = [_hit(start + i) for i in range(num if start == 0 else 5)]  # halaman 2 pendek → berhenti
        return json_response({"search_information": {"total_results": 25}, "organic_results": hits})

    p, rec = _provider(handler)
    res = await p.search(SearchQuery(keywords="sitasi", max_results=40))
    assert len(rec.requests) == 2 and [r.url.params["start"] for r in rec.requests] == ["0", "20"]
    assert len(res.items) == 25 and res.total == 25
    assert any("2 pencarian" in w for w in res.warnings)
    a = res.items[0]
    assert a.provider == "gscholar_serpapi" and a.provider_record_id == "R0" and a.year == 2021
    assert a.venue == "Jurnal Contoh Informatika" and [x.name for x in a.authors] == [
        "A Penulis",
        "B Kedua",
        "C Ketiga",
    ]
    assert a.abstract is None  # cuplikan Google tidak dijadikan abstrak
    assert (
        a.citation_count and a.citation_count.count == 40 and a.citation_count.provider == "gscholar_serpapi"
    )
    assert (
        a.oa_url == "https://contoh.org/0.pdf"
        and a.access_note == "daftar penulis terpotong di Google Scholar"
    )
    # Kunci tidak boleh muncul di log permintaan engine.
    assert all(KEY not in r.url for r in p.http._log.recent())


async def test_caps_results_to_save_quota() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        start, num = int(req.url.params["start"]), int(req.url.params["num"])
        return json_response({"organic_results": [_hit(start + i) for i in range(num)]})

    p, rec = _provider(handler)
    res = await p.search(SearchQuery(keywords="x", max_results=500))
    assert len(res.items) == 100 and len(rec.requests) == 5
    assert any("dibatasi 100" in w for w in res.warnings)


async def test_no_results_is_empty_not_error() -> None:
    p, _ = _provider(lambda r: json_response({"error": "Google hasn't returned any results for this query."}))
    res = await p.search(SearchQuery(keywords="zzqqxx"))
    assert res.items == []


async def test_invalid_key_and_quota_errors_are_clear_and_not_retried() -> None:
    p, rec = _provider(lambda r: json_response({"error": "Invalid API key."}, 401))
    with pytest.raises(ProviderError) as ei:
        await p.search(SearchQuery(keywords="x"))
    assert ei.value.status is ProviderStatus.AUTHENTICATION_REQUIRED and "tidak valid" in ei.value.message
    p, rec = _provider(lambda r: json_response({"error": "Your account has run out of searches."}, 429))
    with pytest.raises(ProviderError) as ei:
        await p.search(SearchQuery(keywords="x"))
    assert ei.value.code is ErrorCode.PROVIDER_RATE_LIMITED and "habis" in ei.value.message
    assert len(rec.requests) == 1  # kuota habis: tidak diulang


async def test_connection_uses_free_account_api() -> None:
    account = {
        "plan_name": "Free Plan",
        "searches_per_month": 250,
        "this_month_usage": 12,
        "plan_searches_left": 238,
        "total_searches_left": 238,
        "api_key": KEY,
        "account_email": "x@y.z",
    }
    p, rec = _provider(lambda r: json_response(account))
    res = await p.test_connection()
    assert rec.requests[0].url.path == "/account.json"
    assert res.status is ProviderStatus.CONNECTED and "sisa 238 pencarian dari 250" in res.detail
    assert res.quota and "api_key" not in res.quota and "account_email" not in res.quota
    p, _ = _provider(lambda r: json_response(account | {"total_searches_left": 0, "plan_searches_left": 0}))
    assert (await p.test_connection()).status is ProviderStatus.RATE_LIMITED
