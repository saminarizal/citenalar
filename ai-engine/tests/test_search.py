"""Unified search: orkestrator, cache, API, bibliometrik. Tanpa jaringan (MockTransport)."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.academic_retrieval.cache import SearchCache
from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import (
    CitationCount,
    Identifiers,
    ProviderSearchResult,
    Publication,
    SearchQuery,
)
from app.academic_retrieval.orchestrator import JobState, RunState, SearchOptions, SearchOrchestrator
from app.academic_retrieval.providers.base_provider import ProviderCredentials, ProviderStatus
from app.academic_retrieval.registry import ProviderRegistry
from app.application import create_app
from app.bibliometrics import BiblioRecord, compute, g_index, h_index
from app.config.settings import EngineSettings
from app.core.errors import ErrorCode
from app.core.security import new_session_token

from .providers.helpers import Recorder, json_response, load_fixture

HOST = "127.0.0.1:50002"
T = "2026-12-05T00:00:00+00:00"


# ------------------------------------------------------------ bibliometrics
def test_h_g_i10() -> None:
    counts = [10, 8, 5, 4, 3]
    assert h_index(counts) == 4
    assert g_index(counts) == 5  # 10+8+5+4+3=30 ≥ 25
    assert g_index([]) == 0 and h_index([]) == 0
    assert h_index([0, 0]) == 0 and g_index([1]) == 1


def test_bibliometrics_never_mix_providers_and_report_coverage() -> None:
    recs = [
        BiblioRecord(title="a", year=2020, citations=12, sources=["openalex"]),
        BiblioRecord(title="b", year=2022, citations=3, sources=["openalex", "crossref"]),
        BiblioRecord(title="c", year=None, citations=None, sources=["crossref"]),
    ]
    m = compute(recs, "openalex", reference_year=2026)
    assert m.total_publications == 3 and m.publications_with_citation_data == 2
    assert m.total_citations == 15 and m.cites_per_paper == 7.5
    assert m.years_span == 7 and m.cites_per_year == round(15 / 7, 2)
    assert m.i10_index == 1 and m.h_index == 2
    assert m.unknown_year == 1
    assert "openalex saja" in m.scope_note and "1 publikasi tanpa data sitasi" in m.scope_note
    assert [c.model_dump() for c in m.source_distribution] == [
        {"key": "crossref", "count": 2},
        {"key": "openalex", "count": 2},
    ]


# ---------------------------------------------------------- orchestrator unit
class FakeProvider:
    def __init__(self, pid: str, behaviour: Any) -> None:
        self.id = pid
        self.credentials = ProviderCredentials()
        self.last_status = ProviderStatus.AVAILABLE
        self.behaviour = behaviour
        self.calls = 0

    async def search(self, query: SearchQuery) -> ProviderSearchResult:
        self.calls += 1
        out = self.behaviour(query)
        if asyncio.iscoroutine(out):
            out = await out
        assert isinstance(out, ProviderSearchResult)
        return out


class FakeRegistry:
    def __init__(self, *providers: FakeProvider) -> None:
        self.p = {p.id: p for p in providers}

    def get(self, pid: str) -> FakeProvider | None:
        return self.p.get(pid)


def _pub(provider: str, doi: str, cites: int) -> Publication:
    return Publication(
        provider=provider,
        title=f"A sufficiently long title for {doi}",
        year=2024,
        identifiers=Identifiers(doi=doi),
        citation_count=CitationCount(provider=provider, count=cites, retrieved_at=T),
        retrieved_at=T,
    )


def ok(provider: str, *dois: str) -> Any:
    return lambda q: ProviderSearchResult(
        provider=provider, items=[_pub(provider, d, 1) for d in dois], total=99
    )


async def _wait(orch: SearchOrchestrator, job_id: str) -> None:
    job = orch.get(job_id)
    assert job is not None and job.task is not None
    await asyncio.wait_for(asyncio.shield(job.task), 5)


async def test_failure_timeout_and_skip_are_isolated(tmp_path: Path) -> None:
    async def slow(_: SearchQuery) -> ProviderSearchResult:
        await asyncio.sleep(10)
        raise AssertionError("tidak boleh sampai sini")

    def boom(_: SearchQuery) -> ProviderSearchResult:
        raise ProviderError(
            "pubmed", ErrorCode.PROVIDER_RATE_LIMITED, ProviderStatus.RATE_LIMITED, "429", 429
        )

    reg = FakeRegistry(
        FakeProvider("crossref", ok("crossref", "10.1234/a", "10.1234/b")),
        FakeProvider("openalex", slow),
        FakeProvider("pubmed", boom),
        FakeProvider("s2", ok("s2", "10.1234/a")),
    )
    orch = SearchOrchestrator(reg, SearchCache(tmp_path / "engine.db"))  # type: ignore[arg-type]
    opts = SearchOptions.model_construct(
        providers=["crossref", "openalex", "pubmed", "s2", "crossref"],
        max_results_per_provider=10,
        use_cache=True,
        dedup=True,
        timeout_s=0.2,
    )
    job = orch.start(SearchQuery(keywords="x"), opts)
    await _wait(orch, job.id)
    st = job.status()
    runs = {r.provider: r for r in st.providers}
    assert list(runs) == ["crossref", "openalex", "pubmed", "s2"]  # duplikat provider dibuang
    assert runs["crossref"].state is RunState.COMPLETED and runs["crossref"].total == 99
    assert runs["openalex"].state is RunState.TIMED_OUT
    assert runs["pubmed"].state is RunState.FAILED and runs["pubmed"].error["code"] == "PROVIDER_RATE_LIMITED"  # type: ignore[index]
    assert st.state is JobState.COMPLETED and st.partial is True
    assert st.dedup is not None and st.dedup.clusters == 2 and st.dedup.merged_records == 1
    merged = next(r for r in job.records if r.cluster_id == "doi:10.1234/a")
    assert merged.sources == ["crossref", "s2"] and len(merged.citation_counts) == 2


async def test_unsupported_query_is_skipped_without_calling_provider(tmp_path: Path) -> None:
    s2 = FakeProvider("s2", ok("s2"))
    orch = SearchOrchestrator(FakeRegistry(s2, FakeProvider("crossref", ok("crossref", "10.1234/z"))), None)  # type: ignore[arg-type]
    job = orch.start(SearchQuery(issn="1234-5678"), SearchOptions(providers=["s2", "crossref"]))
    await _wait(orch, job.id)
    run = job.runs["s2"]
    assert run.state is RunState.SKIPPED and "kata kunci" in run.warnings[0]
    assert s2.calls == 0
    assert job.status().partial is False


async def test_cache_hit_skips_network_and_reports_age(tmp_path: Path) -> None:
    cr = FakeProvider("crossref", ok("crossref", "10.1234/a"))
    orch = SearchOrchestrator(FakeRegistry(cr), SearchCache(tmp_path / "engine.db"))  # type: ignore[arg-type]
    for _ in range(2):
        job = orch.start(SearchQuery(keywords="cache me"), SearchOptions(providers=["crossref"]))
        await _wait(orch, job.id)
    assert cr.calls == 1
    assert job.runs["crossref"].cached is True and job.runs["crossref"].cached_at
    job3 = orch.start(
        SearchQuery(keywords="cache me"), SearchOptions(providers=["crossref"], use_cache=False)
    )
    await _wait(orch, job3.id)
    assert cr.calls == 2


async def test_cancel_keeps_partial_results(tmp_path: Path) -> None:
    async def slow(_: SearchQuery) -> ProviderSearchResult:
        await asyncio.sleep(30)
        raise AssertionError

    orch = SearchOrchestrator(
        FakeRegistry(FakeProvider("crossref", ok("crossref", "10.1234/a")), FakeProvider("openalex", slow)),  # type: ignore[arg-type]
        None,
    )
    job = orch.start(SearchQuery(keywords="x"), SearchOptions(providers=["crossref", "openalex"]))
    for _ in range(50):
        if job.runs["crossref"].state is RunState.COMPLETED:
            break
        await asyncio.sleep(0.01)
    await orch.cancel(job.id)
    assert job.state is JobState.CANCELLED
    assert job.runs["openalex"].state is RunState.CANCELLED
    assert [r.cluster_id for r in job.records] == ["doi:10.1234/a"]


# ------------------------------------------------------------------ API (HTTP)
OA_WORK = {
    "id": "https://openalex.org/W1",
    "doi": "https://doi.org/10.1038/nature14539",
    "display_name": "Deep learning",
    "publication_year": 2015,
    "authorships": [{"author": {"display_name": "Yann LeCun"}}],
    "primary_location": {"source": {"display_name": "Nature", "issn": ["0028-0836"]}},
    "open_access": {"is_oa": False},
    "cited_by_count": 70000,
    "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/26017442"},
}


@pytest.fixture
def api(tmp_path: Path) -> Any:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.crossref.org":
            return json_response(load_fixture("crossref", "query_bibliographic.json"))
        if req.url.host == "api.openalex.org":
            return json_response({"meta": {"count": 1, "next_cursor": None}, "results": [OA_WORK]})
        if req.url.host == "api.semanticscholar.org":
            return json_response({"message": "Forbidden"}, 403)
        return json_response({}, 500)

    rec = Recorder(handler)
    token = new_session_token()
    reg = ProviderRegistry(transport=rec.transport)
    app = create_app(EngineSettings(data_dir=tmp_path), token, [HOST], registry=reg)
    with TestClient(app, base_url=f"http://{HOST}") as c:
        c.headers["Authorization"] = f"Bearer {token}"
        c.put("/v1/providers/openalex/credentials", json={"api_key": "K"})
        yield c, rec


def _poll(c: TestClient, job_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        st: dict[str, Any] = c.get(f"/v1/search/{job_id}").json()
        if st["state"] != "running":
            return st
        time.sleep(0.02)
    raise AssertionError("job tidak selesai")


def test_api_unified_search_flow(api: Any) -> None:
    c, rec = api
    body = {
        "query": {"keywords": "deep learning -survey"},
        "providers": ["crossref", "openalex", "s2", "gscholar"],
        "max_results_per_provider": 3,
    }
    r = c.post("/v1/search", json=body)
    assert r.status_code == 202
    st = _poll(c, r.json()["job_id"])
    runs = {p["provider"]: p for p in st["providers"]}
    assert runs["crossref"]["state"] == "completed"
    assert any("NOT" in w for w in runs["crossref"]["warnings"])
    assert runs["openalex"]["state"] == "completed"
    assert runs["openalex"]["translated_query"]["native"]["search"] == "deep AND learning NOT survey"
    assert (
        runs["s2"]["state"] == "failed"
        and runs["s2"]["error"]["provider_status"] == "authentication_required"
    )
    assert runs["gscholar"]["state"] == "skipped"
    assert st["partial"] is True and st["query_canonical"] == "deep AND learning AND NOT survey"

    page = c.get(f"/v1/search/{st['job_id']}/results", params={"limit": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    top = page["items"][0]
    assert top["cluster_id"] == "doi:10.1038/nature14539"
    assert top["sources"] == ["crossref", "openalex"]
    assert {x["provider"] for x in top["citation_counts"]} == {"crossref", "openalex"}
    assert top["identifiers"]["pmid"] == "26017442"

    by_cites = c.get(f"/v1/search/{st['job_id']}/results", params={"sort": "citations:openalex"}).json()
    assert by_cites["items"][0]["cluster_id"] == "doi:10.1038/nature14539"
    assert c.get(f"/v1/search/{st['job_id']}/results", params={"sort": "citations"}).status_code == 400

    bib = c.post(
        "/v1/bibliometrics", json={"job_id": st["job_id"], "citation_source_provider": "crossref"}
    ).json()
    assert bib["total_publications"] == 3 and bib["publications_with_citation_data"] == 3
    assert bib["h_index"] == 2

    # pencarian kedua dari cache: tidak ada request baru ke Crossref
    before = sum(1 for q in rec.requests if q.url.host == "api.crossref.org")
    st2 = _poll(c, c.post("/v1/search", json=body).json()["job_id"])
    assert {p["provider"]: p["cached"] for p in st2["providers"]}["crossref"] is True
    assert sum(1 for q in rec.requests if q.url.host == "api.crossref.org") == before
    stats = c.get("/v1/cache/stats").json()
    assert stats["enabled"] and {p["provider"] for p in stats["providers"]} >= {"crossref", "openalex"}
    assert c.delete("/v1/cache").status_code == 204
    assert c.get("/v1/cache/stats").json()["providers"] == []


def test_api_validation_and_translate_preview(api: Any) -> None:
    c, _ = api
    bad = c.post("/v1/search", json={"query": {"keywords": '"open'}, "providers": ["crossref"]})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "VALIDATION_ERROR"
    assert c.post("/v1/search", json={"query": {"keywords": "x"}, "providers": ["nope"]}).status_code == 400
    assert (
        c.post("/v1/search", json={"query": {"exclude": ["x"]}, "providers": ["crossref"]}).status_code == 400
    )
    assert c.get("/v1/search/doesnotexist").status_code == 404

    pv = c.post(
        "/v1/search/translate",
        json={
            "query": {"keywords": "(llm OR gpt) citation", "year_from": 2020},
            "providers": ["pubmed", "crossref"],
        },
    ).json()
    tr = {t["provider"]: t for t in pv["translations"]}
    assert tr["pubmed"]["native"]["term"] == "(llm OR gpt) AND citation AND 2020:3000[dp]"
    assert tr["crossref"]["warnings"] and tr["crossref"]["provider_status"] == "available"
    assert pv["query_canonical"] == "(llm OR gpt) AND citation"


def test_single_provider_endpoint_reports_syntax_errors(api: Any) -> None:
    c, _ = api
    r = c.post("/v1/providers/crossref/search", json={"keywords": "a OR"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "VALIDATION_ERROR"
