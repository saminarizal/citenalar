from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token

HOST = "127.0.0.1:50000"


@pytest.fixture
def client_and_token(tmp_path: Path) -> tuple[TestClient, str]:
    token = new_session_token()
    app = create_app(EngineSettings(data_dir=tmp_path), token, allowed_hosts=[HOST])
    return TestClient(app, base_url=f"http://{HOST}"), token


def test_token_is_long_and_unique() -> None:
    tokens = {new_session_token() for _ in range(100)}
    assert len(tokens) == 100
    assert all(len(t) >= 43 for t in tokens)  # 32 byte base64url


def test_missing_token_rejected(client_and_token: tuple[TestClient, str]) -> None:
    client, _ = client_and_token
    r = client.get("/v1/health")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_wrong_token_rejected(client_and_token: tuple[TestClient, str]) -> None:
    client, _ = client_and_token
    r = client.get("/v1/health", headers={"Authorization": "Bearer " + "x" * 43})
    assert r.status_code == 401


def test_non_bearer_scheme_rejected(client_and_token: tuple[TestClient, str]) -> None:
    client, token = client_and_token
    r = client.get("/v1/health", headers={"Authorization": f"Basic {token}"})
    assert r.status_code == 401


def test_foreign_host_rejected_even_with_token(client_and_token: tuple[TestClient, str]) -> None:
    client, token = client_and_token
    r = client.get("/v1/health", headers={"Authorization": f"Bearer {token}", "Host": "evil.example:50000"})
    assert r.status_code == 421
    assert r.json()["error"]["code"] == "FORBIDDEN_HOST"


def test_valid_token_ok(client_and_token: tuple[TestClient, str]) -> None:
    client, token = client_and_token
    r = client.get("/v1/health", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["api"] == "v1"


def test_openapi_docs_disabled(client_and_token: tuple[TestClient, str]) -> None:
    client, token = client_and_token
    for path in ("/docs", "/openapi.json", "/redoc"):
        assert client.get(path, headers={"Authorization": f"Bearer {token}"}).status_code == 404


def test_hardware_endpoint(client_and_token: tuple[TestClient, str]) -> None:
    client, token = client_and_token
    r = client.get("/v1/system/hardware", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["ram_total_mb"] > 0


def test_short_token_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        TestClient(create_app(EngineSettings(data_dir=tmp_path), "short", allowed_hosts=[HOST])).get("/")


def test_process_stats_reports_this_process(client_and_token: tuple[TestClient, str]) -> None:
    import os

    client, token = client_and_token
    h = {"Authorization": f"Bearer {token}"}
    assert client.get("/v1/system/process").status_code == 401
    first = client.get("/v1/system/process", headers=h).json()
    second = client.get("/v1/system/process", headers=h).json()
    assert first["pid"] == os.getpid()
    assert first["rss_mb"] > 0 and first["threads"] >= 1
    assert second["cpu_percent"] is not None and second["cpu_percent"] >= 0
