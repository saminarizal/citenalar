from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.academic_retrieval.registry import ProviderRegistry
from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token

from .providers.helpers import Recorder, json_response, load_fixture

HOST = "127.0.0.1:50003"
MD = (
    "# Intro\n\nDeep learning changed vision [1].\n\n# References\n\n"
    '[1] Y. LeCun, Y. Bengio, and G. Hinton, "Deep learning," Nature, vol. 521, 2015, doi: 10.1038/nature14539.\n'
)


@pytest.fixture
def client(tmp_path: Path) -> Any:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.crossref.org" and req.url.path.endswith("nature14539"):
            return json_response(load_fixture("crossref", "doi_nature14539.json"))
        if req.url.host == "api.crossref.org" and "/works/" in req.url.path:
            return httpx.Response(404, text="Resource not found.")
        if req.url.host == "api.crossref.org":
            return json_response({"status": "ok", "message": {"total-results": 0, "items": []}})
        return json_response({}, 500)

    token = new_session_token()
    app = create_app(
        EngineSettings(data_dir=tmp_path),
        token,
        [HOST],
        registry=ProviderRegistry(transport=Recorder(handler).transport),
    )
    with TestClient(app, base_url=f"http://{HOST}") as c:
        c.headers["Authorization"] = f"Bearer {token}"
        yield c, tmp_path


def test_parse_base64_and_path_inside_data_dir(client: Any) -> None:
    c, data_dir = client
    r = c.post(
        "/v1/documents/parse",
        json={"filename": "p.md", "content_base64": base64.b64encode(MD.encode()).decode()},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["document"]["format"] == "md" and body["document"]["sentences"] is None
    assert body["extraction"]["citations"][0]["reference_ids"] == ["r1"]
    assert body["extraction"]["references"][0]["doi"] == "10.1038/nature14539"

    (data_dir / "documents").mkdir()
    (data_dir / "documents" / "p.md").write_text(MD, encoding="utf-8")
    r2 = c.post("/v1/documents/parse", json={"path": "documents/p.md", "include_sentences": True})
    assert (
        r2.status_code == 200
        and r2.json()["document"]["sentences"][0]["text"] == "Deep learning changed vision [1]."
    )


def test_parse_rejects_paths_outside_data_dir_and_bad_input(
    client: Any, tmp_path_factory: pytest.TempPathFactory
) -> None:
    c, _ = client
    outside = tmp_path_factory.mktemp("outside") / "secret.md"
    outside.write_text("x", encoding="utf-8")
    for p in [str(outside), "../../etc/passwd"]:
        r = c.post("/v1/documents/parse", json={"path": p})
        assert r.status_code == 400 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert (
        c.post("/v1/documents/parse", json={"filename": "a.md", "content_base64": "!!!"}).status_code == 400
    )
    assert (
        c.post("/v1/documents/parse", json={"filename": "a.exe", "content_base64": "YQ=="}).status_code == 400
    )
    assert c.post("/v1/documents/parse", json={}).status_code == 422


def test_verify_reference_found_and_not_found(client: Any) -> None:
    c, _ = client
    ok = c.post(
        "/v1/verify/reference",
        json={
            "reference": {"doi": "10.1038/nature14539", "title": "Deep learning", "year": 2015},
            "providers": ["crossref"],
        },
    ).json()
    assert ok["metadata"]["existence"] == "found"
    assert ok["decision"]["final_status"] == "insufficient_evidence"
    assert ok["explanation"]["mode"] == "template" and "crossref" in ok["explanation"]["text"]

    missing = c.post(
        "/v1/verify/reference",
        json={"reference": {"doi": "10.9999/nope"}, "providers": ["crossref"], "lang": "en"},
    ).json()
    # satu sumber menjawab → bukan indikator; status tidak terverifikasi, bukan palsu
    assert missing["metadata"]["existence"] == "not_found" and missing["metadata"]["indicators"] == []
    assert missing["decision"]["final_status"] == "unverified"
    assert c.post("/v1/verify/reference", json={"reference": {}}).status_code == 400
