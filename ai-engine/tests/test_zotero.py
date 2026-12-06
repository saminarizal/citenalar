"""Zotero Web API v3 dengan server tiruan. Bentuk respons mengikuti dokumentasi v3 (basics, write requests);
data pustaka SINTETIS. Integrasi dengan key asli diuji manual oleh pengguna."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token
from app.integrations.zotero import (
    ExportItem,
    ZoteroClient,
    ZoteroError,
    creator,
    from_zotero,
    to_zotero,
    zotero_type,
)

KEY = "abcDEF1234567890abcdEFGH"
UID = 475425


def item(key: str, **data: object) -> dict[str, object]:
    return {"key": key, "version": 3, "data": {"key": key, **data}}


LIBRARY = [
    item(
        "AAAA1111",
        itemType="journalArticle",
        title="Surrogate models for coastal morphodynamics",
        creators=[
            {"creatorType": "author", "firstName": "Jane", "lastName": "Santos"},
            {"creatorType": "author", "name": "Coastal Lab"},
        ],
        date="2019-05-02",
        publicationTitle="Coastal Engineering",
        DOI="10.5555/SURR.2019",
        abstractNote="Synthetic abstract.",
        ISSN="0378-3839",
    ),
    item(
        "BBBB2222",
        itemType="bookSection",
        title="Active learning",
        bookTitle="Handbook",
        date="2020",
        extra="DOI: 10.5555/al",
    ),
    item("CCCC3333", itemType="note", note="<p>catatan</p>"),
]


class Fake:
    def __init__(self, write: bool = True, status: dict[str, int] | None = None) -> None:
        self.write = write
        self.status = status or {}
        self.requests: list[httpx.Request] = []
        self.created: list[dict[str, object]] = []
        self.backoff_once = True

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        assert req.headers["Zotero-API-Key"] == KEY and req.headers["Zotero-API-Version"] == "3"
        path = req.url.path
        q = parse_qs(urlparse(str(req.url)).query)
        if path in self.status:
            return httpx.Response(self.status[path], headers={"Retry-After": "0"})
        if path == f"/keys/{KEY}":
            return httpx.Response(
                200,
                json={
                    "key": KEY,
                    "userID": UID,
                    "username": "penulis",
                    "access": {"user": {"library": True, "write": self.write}},
                },
            )
        if path == f"/users/{UID}/collections":
            body = [
                {
                    "key": "COLL0001",
                    "data": {"name": "Tesis Bab 2", "parentCollection": False},
                    "meta": {"numItems": 2},
                }
            ]
            return httpx.Response(
                200, json=body, headers={"Total-Results": "1", "Last-Modified-Version": "9"}
            )
        if path.endswith("/items/top"):
            start, limit = int(q["start"][0]), int(q["limit"][0])
            assert q["itemType"] == ["-attachment"]
            page = LIBRARY[start : start + 2]  # halaman kecil agar paginasi teruji
            hdr = {"Total-Results": str(len(LIBRARY)), "Last-Modified-Version": "42"}
            if self.backoff_once:
                hdr["Backoff"] = "1"
                self.backoff_once = False
            assert limit == 100
            return httpx.Response(200, json=page, headers=hdr)
        if path == f"/users/{UID}/items" and req.method == "GET":
            term = q["q"][0].lower()
            hits = [i for i in LIBRARY if term in json.dumps(i).lower()]
            return httpx.Response(200, json=hits)
        if path == f"/users/{UID}/items" and req.method == "POST":
            assert len(req.headers["Zotero-Write-Token"]) == 32
            body = json.loads(req.content)
            ok, failed = {}, {}
            for n, d in enumerate(body):
                if d["title"] == "Ditolak":
                    failed[str(n)] = {"key": "", "code": 400, "message": "Invalid field"}
                else:
                    ok[str(n)] = {"key": f"NEW{len(self.created):05d}", "version": 50, "data": d}
                    self.created.append(d)
            return httpx.Response(
                200,
                json={
                    "successful": ok,
                    "success": {k: v["key"] for k, v in ok.items()},
                    "unchanged": {},
                    "failed": failed,
                },
            )
        return httpx.Response(404)


async def _sleepless(_: float) -> None:
    return None


def test_type_and_creator_mapping() -> None:
    assert zotero_type("journal-article") == "journalArticle"
    assert zotero_type("proceedings-article") == "conferencePaper"
    assert zotero_type("posted-content") == "preprint"
    assert zotero_type("book-chapter") == "bookSection"
    assert zotero_type(None) == "journalArticle"
    assert creator("Santos, J.") == {"creatorType": "author", "lastName": "Santos", "firstName": "J."}
    assert creator("Jane  van Santos") == {
        "creatorType": "author",
        "firstName": "Jane van",
        "lastName": "Santos",
    }
    assert creator("UNESCO") == {"creatorType": "author", "name": "UNESCO"}
    d = to_zotero(
        ExportItem(title="B", doi="10.5555/X", document_type="book-chapter", venue="Handbook"), "COLL0001"
    )
    assert d["itemType"] == "bookSection" and d["bookTitle"] == "Handbook"
    assert "DOI" not in d and d["extra"] == "DOI: 10.5555/x" and d["collections"] == ["COLL0001"]
    assert d["url"] == "https://doi.org/10.5555/x" and d["tags"] == [{"tag": "CiteNalar"}]


def test_from_zotero_reads_doi_from_field_or_extra_and_skips_notes() -> None:
    a = from_zotero(LIBRARY[0])
    assert a is not None and a.identifiers.doi == "10.5555/surr.2019" and a.year == 2019
    assert [x.name for x in a.authors] == ["Jane Santos", "Coastal Lab"] and a.venue == "Coastal Engineering"
    assert a.provider == "zotero" and a.provider_record_id == "AAAA1111" and a.issn == ["0378-3839"]
    b = from_zotero(LIBRARY[1])
    assert b is not None and b.identifiers.doi == "10.5555/al" and b.venue == "Handbook"
    assert from_zotero(LIBRARY[2]) is None


async def test_import_paginates_honours_backoff_and_reports_skipped() -> None:
    fake = Fake()
    slept: list[float] = []

    async def sleep(s: float) -> None:
        slept.append(s)

    async with ZoteroClient(KEY, transport=httpx.MockTransport(fake), sleep=sleep) as c:
        info = await c.key_info()
        assert (info.user_id, info.can_read, info.can_write) == (UID, True, True)
        res = await c.import_items(UID)
        cols = await c.collections(UID)
    assert [p.title for p in res.items] == ["Surrogate models for coastal morphodynamics", "Active learning"]
    assert res.skipped == 1 and res.library_version == 42
    assert slept == [1.0]
    assert cols[0].name == "Tesis Bab 2" and cols[0].num_items == 2 and cols[0].parent is None


async def test_export_skips_existing_by_doi_and_reports_failures() -> None:
    fake = Fake()
    items = [
        ExportItem(
            title="Surrogate models for coastal morphodynamics", doi="https://doi.org/10.5555/surr.2019"
        ),
        ExportItem(title="New paper", authors=["Ana Putri"], year=2024, doi="10.5555/new", venue="J. Test"),
        ExportItem(title="Ditolak"),
    ]
    async with ZoteroClient(KEY, transport=httpx.MockTransport(fake), sleep=_sleepless) as c:
        out = await c.export_items(UID, items, "COLL0001")
    assert [(o.index, o.outcome) for o in out] == [(0, "exists"), (1, "created"), (2, "failed")]
    assert out[0].key == "AAAA1111" and out[2].message == "Invalid field"
    assert fake.created[0]["DOI"] == "10.5555/new" and fake.created[0]["publicationTitle"] == "J. Test"


async def test_rate_limit_retries_then_errors_carry_plain_messages() -> None:
    fake = Fake(status={f"/keys/{KEY}": 403})
    async with ZoteroClient(KEY, transport=httpx.MockTransport(fake), sleep=_sleepless) as c:
        with pytest.raises(ZoteroError) as e:
            await c.key_info()
    assert e.value.status == 403 and "zotero.org/settings/keys" in e.value.message
    fake = Fake(status={f"/users/{UID}/collections": 429})
    async with ZoteroClient(KEY, transport=httpx.MockTransport(fake), sleep=_sleepless) as c:
        with pytest.raises(ZoteroError) as e:
            await c.collections(UID)
    assert e.value.status == 429
    assert sum(r.url.path.endswith("/collections") for r in fake.requests) == 3  # 2 kali coba ulang


def _app(tmp_path: Path, fake: Fake) -> tuple[TestClient, dict[str, str]]:
    token = new_session_token()
    app = create_app(EngineSettings(data_dir=tmp_path), token, ["127.0.0.1"])
    app.state.zotero_transport = httpx.MockTransport(fake)
    return TestClient(app, base_url="http://127.0.0.1"), {"Authorization": f"Bearer {token}"}


def test_api_endpoints(tmp_path: Path) -> None:
    client, h = _app(tmp_path, Fake(write=False))
    with client as c:
        assert c.post("/v1/zotero/key", json={"api_key": KEY}, headers=h).json()["can_write"] is False
        cols = c.post("/v1/zotero/collections", json={"api_key": KEY}, headers=h).json()
        assert cols["user_id"] == UID and cols["collections"][0]["key"] == "COLL0001"
        imp = c.post(
            "/v1/zotero/import", json={"api_key": KEY, "collection_key": "COLL0001"}, headers=h
        ).json()
        assert len(imp["items"]) == 2 and imp["items"][0]["provider"] == "zotero"
        r = c.post("/v1/zotero/export", json={"api_key": KEY, "items": [{"title": "X"}]}, headers=h)
        assert r.status_code == 403 and "Allow write access" in r.json()["error"]["message"]
        assert c.post("/v1/zotero/key", json={"api_key": "bad key!"}, headers=h).status_code == 422
        assert c.post("/v1/zotero/key", json={"api_key": KEY}).status_code == 401


def test_api_export_counts(tmp_path: Path) -> None:
    client, h = _app(tmp_path, Fake())
    body = {
        "api_key": KEY,
        "items": [
            {"title": "New paper", "doi": "10.5555/new"},
            {"title": "Surrogate models for coastal morphodynamics", "doi": "10.5555/surr.2019"},
        ],
    }
    with client as c:
        j = c.post("/v1/zotero/export", json=body, headers=h).json()
    assert (j["created"], j["existing"], j["failed"]) == (1, 1, 0)
