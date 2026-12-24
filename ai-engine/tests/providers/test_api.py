from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.academic_retrieval.registry import ProviderRegistry
from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token

from .helpers import Recorder, json_response, load_fixture

HOST = "127.0.0.1:50001"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.crossref.org":
            return json_response(load_fixture("crossref", "query_bibliographic.json"))
        return json_response({}, 500)

    token = new_session_token()
    reg = ProviderRegistry(transport=Recorder(handler).transport)
    app = create_app(EngineSettings(data_dir=tmp_path), token, [HOST], registry=reg)
    c = TestClient(app, base_url=f"http://{HOST}")
    c.headers["Authorization"] = f"Bearer {token}"
    return c


def test_list_providers_shows_category_and_status(client: TestClient) -> None:
    data = {p["id"]: p for p in client.get("/v1/providers").json()}
    assert set(data) == {
        "crossref",
        "openalex",
        "pubmed",
        "s2",
        "scopus",
        "gscholar_serpapi",
        "gscholar",
        "gscholar_profile",
    }
    assert data["gscholar_serpapi"]["status"] == "not_configured"
    assert data["openalex"]["status"] == "not_configured" and data["openalex"]["reference_category"] == "A"
    assert data["gscholar"]["status"] == "manual_import_only"
    assert data["scopus"]["reference_category"] == "B"


def test_credentials_are_never_echoed(client: TestClient) -> None:
    r = client.put("/v1/providers/openalex/credentials", json={"api_key": "SECRET-KEY-123"})
    assert r.status_code == 204
    listing = client.get("/v1/providers").text
    assert "SECRET-KEY-123" not in listing
    oa = next(p for p in client.get("/v1/providers").json() if p["id"] == "openalex")
    assert oa["has_api_key"] is True and oa["status"] == "available"


def test_search_crossref_and_transparency_log(client: TestClient) -> None:
    client.put("/v1/providers/contact", json={"contact_email": "dev@example.org"})
    r = client.post("/v1/providers/crossref/search", json={"keywords": "deep learning", "max_results": 3})
    assert r.status_code == 200
    assert r.json()["items"][0]["identifiers"]["doi"] == "10.1038/nature14539"
    log = client.get("/v1/providers/requests").json()
    assert log and log[-1]["provider"] == "crossref" and "api.crossref.org" in log[-1]["url"]


def test_empty_query_rejected(client: TestClient) -> None:
    r = client.post("/v1/providers/crossref/search", json={"max_results": 3})
    assert r.status_code == 400 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_gscholar_search_is_unsupported_but_browser_link_works(client: TestClient) -> None:
    r = client.post("/v1/providers/gscholar/search", json={"keywords": "x"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "QUERY_UNSUPPORTED"
    link = client.post("/v1/providers/gscholar/browser-link", json={"keywords": "x"}).json()
    assert link["url"].startswith("https://scholar.google.com/")


def test_openalex_without_key_returns_auth_error(client: TestClient) -> None:
    r = client.post("/v1/providers/openalex/search", json={"keywords": "x"})
    assert r.status_code == 401
    assert r.json()["error"]["provider_status"] == "not_configured"


def test_unknown_provider_404(client: TestClient) -> None:
    assert client.post("/v1/providers/nope/test").status_code == 404


def test_import_endpoint(client: TestClient) -> None:
    r = client.post(
        "/v1/import/bibliographic",
        json={"format": "ris", "origin": "gscholar", "content": "TY  - JOUR\nTI  - T\nPY  - 2020\nER  -\n"},
    )
    assert r.status_code == 200 and r.json()["records"][0]["title"] == "T"
