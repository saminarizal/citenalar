"""Profil penulis: kandidat per sumber, ORCID, karya per penulis (fixture sintetis sesuai skema resmi)."""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.academic_retrieval import authors
from app.academic_retrieval.registry import ProviderRegistry
from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token

from .helpers import Recorder, json_response

HOST = "127.0.0.1:50001"

OA_AUTHOR = {
    "id": "https://openalex.org/A5000000001",
    "display_name": "Rina Contoh",
    "orcid": "https://orcid.org/0000-0002-1825-0097",
    "works_count": 42,
    "cited_by_count": 612,
    "summary_stats": {"h_index": 13, "i10_index": 17},
    "last_known_institutions": [{"display_name": "Universitas Contoh"}],
    "topics": [{"display_name": "Fact verification"}],
    "counts_by_year": [
        {"year": 2024, "works_count": 4, "cited_by_count": 120},
        {"year": 2023, "works_count": 5, "cited_by_count": 90},
    ],
}
OA_WORK = {
    "id": "https://openalex.org/W1",
    "doi": "https://doi.org/10.1234/contoh.1",
    "display_name": "Karya A",
    "publication_year": 2024,
    "cited_by_count": 31,
    "authorships": [],
    "ids": {},
}
S2_AUTHOR = {
    "authorId": "2100000001",
    "name": "Rina Contoh",
    "affiliations": ["Universitas Contoh"],
    "paperCount": 39,
    "citationCount": 548,
    "hIndex": 12,
    "externalIds": {"ORCID": "0000-0002-1825-0097"},
    "url": "https://www.semanticscholar.org/author/2100000001",
}
S2_PAPER = {
    "paperId": "p1",
    "title": "Karya A",
    "year": 2024,
    "citationCount": 28,
    "externalIds": {"DOI": "10.1234/contoh.1"},
    "authors": [],
}


def handler(req: httpx.Request) -> httpx.Response:
    host, path = req.url.host, req.url.path
    if host == "api.openalex.org" and path == "/authors":
        return json_response({"results": [OA_AUTHOR]})
    if host == "api.openalex.org" and path == "/works":
        return json_response({"meta": {"count": 1, "next_cursor": None}, "results": [OA_WORK]})
    if host == "api.semanticscholar.org" and path.endswith("/author/search"):
        return json_response({"total": 1, "data": [S2_AUTHOR]})
    if host == "api.semanticscholar.org" and "/papers" in path:
        return json_response({"offset": 0, "data": [S2_PAPER]})
    return json_response({}, 500)


def make_client(tmp_path: Path, rec: Recorder) -> TestClient:
    token = new_session_token()
    app = create_app(
        EngineSettings(data_dir=tmp_path), token, [HOST], registry=ProviderRegistry(transport=rec.transport)
    )
    c = TestClient(app, base_url=f"http://{HOST}")
    c.headers["Authorization"] = f"Bearer {token}"
    c.put("/v1/providers/openalex/credentials", json={"api_key": "k"})
    return c


def test_parse_orcid_accepts_url_and_checksum_x() -> None:
    assert authors.parse_orcid("https://orcid.org/0000-0002-1825-0097") == "0000-0002-1825-0097"
    assert authors.parse_orcid("0000-0001-5109-370x") == "0000-0001-5109-370X"
    assert authors.parse_orcid("Rina Contoh") is None


def test_search_returns_candidates_per_source_without_merging(tmp_path: Path) -> None:
    rec = Recorder(handler)
    c = make_client(tmp_path, rec)
    r = c.get("/v1/authors/search", params={"q": "Rina Contoh"})
    assert r.status_code == 200
    body = r.json()
    by = {x["provider"]: x for x in body["results"]}
    assert set(by) == {"openalex", "s2"}  # dua kandidat terpisah, tidak dijumlahkan
    assert by["openalex"]["h_index"] == 13 and by["openalex"]["works_count"] == 42
    assert by["openalex"]["orcid"] == by["s2"]["orcid"] == "0000-0002-1825-0097"
    assert by["openalex"]["counts_by_year"][0]["year"] == 2023  # diurutkan
    assert by["s2"]["cited_by_count"] == 548


def test_orcid_query_uses_filter_and_skips_s2(tmp_path: Path) -> None:
    rec = Recorder(handler)
    c = make_client(tmp_path, rec)
    body = c.get("/v1/authors/search", params={"q": "0000-0002-1825-0097"}).json()
    oa_req = next(r for r in rec.requests if r.url.path == "/authors")
    assert oa_req.url.params["filter"] == "orcid:https://orcid.org/0000-0002-1825-0097"
    assert all(r.url.host != "api.semanticscholar.org" for r in rec.requests)
    assert body["orcid"] == "0000-0002-1825-0097" and body["notes"]


def test_missing_openalex_key_is_reported_not_hidden(tmp_path: Path) -> None:
    token = new_session_token()
    app = create_app(
        EngineSettings(data_dir=tmp_path),
        token,
        [HOST],
        registry=ProviderRegistry(transport=Recorder(handler).transport),
    )
    c = TestClient(app, base_url=f"http://{HOST}")
    c.headers["Authorization"] = f"Bearer {token}"
    body = c.get("/v1/authors/search", params={"q": "Rina"}).json()
    assert [e["provider"] for e in body["errors"]] == ["openalex"]
    assert [x["provider"] for x in body["results"]] == ["s2"]


def test_author_works_from_both_sources(tmp_path: Path) -> None:
    rec = Recorder(handler)
    c = make_client(tmp_path, rec)
    oa = c.get("/v1/authors/openalex/A5000000001/works").json()
    assert oa["items"][0]["identifiers"]["doi"] == "10.1234/contoh.1" and oa["total"] == 1
    works_req = next(r for r in rec.requests if r.url.path == "/works")
    assert works_req.url.params["filter"] == "authorships.author.id:A5000000001"
    s2 = c.get("/v1/authors/s2/2100000001/works").json()
    assert s2["items"][0]["citation_count"]["count"] == 28
    assert c.get("/v1/authors/scopus/x/works").status_code == 404
