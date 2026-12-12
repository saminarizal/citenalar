"""Peringkat jurnal: impor CSV SCImago, pencarian ISSN, parser halaman SINTA (tanpa jaringan)."""

from __future__ import annotations

import base64
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token
from app.journal_rank import (
    JournalQuery,
    SintaClient,
    SjrImportError,
    SjrIndex,
    normalize_issn,
    parse_sinta_search,
    parse_sjr_csv,
    rank_journals,
)

# Bentuk ekspor SCImago (pemisah ;, desimal koma, ISSN tanpa tanda hubung, kategori dengan kuartil).
SJR_CSV = (
    "﻿Rank;Sourceid;Title;Type;Issn;Publisher;Open Access;SJR;SJR Best Quartile;H index;"
    "Total Docs. (2024);Total Docs. (3years);Country;Region;Coverage;Categories;Areas\n"
    '1;28773;"Ca-A Cancer Journal for Clinicians";journal;"15424863, 00079235";"Wiley";No;"145,004";Q1;223;'
    '43;122;United States;Northern America;"1950-2025";"Hematology (Q1); Oncology (Q1)";"Medicine"\n'
    '9001;21100829147;"Jurnal Teknik Informatika Contoh";journal;"25483382";"Univ Contoh";Yes;"0,210";Q3;8;'
    '60;180;Indonesia;Asiatic Region;"2019-2025";"Computer Science (miscellaneous) (Q3); Software (Q4)";'
    '"Computer Science"\n'
    '9002;123;"Unranked Proceedings";conference and proceedings;"-";"X";No;"";-;1;'
    '10;20;Germany;Western Europe;"2020";"Engineering (miscellaneous)";"Engineering"\n'
)

SINTA_PAGE = """
<div class="list-item row mt-3">
  <div class="col-lg"><div class="affil-name mb-3">
    <a href="https://sinta.kemdiktisaintek.go.id/journals/profile/5123">Jurnal Teknik Informatika Contoh</a></div>
    <div class="affil-abbrev"><a href="#">Universitas Contoh</a></div>
    <div class="profile-id mt-3"><i></i> P-ISSN : 25483374 | E-ISSN : 25483382 | Subject Area : Science</div>
    <div class="stat-prev mt-2"><span class="num-stat accredited"><img src="x.png"> S2 Accredited</span>
    <span class="num-stat scopus-indexed">Scopus Indexed</span></div>
  </div>
</div>
<div class="list-item row mt-3">
  <div class="col-lg"><div class="affil-name mb-3"><a href="/journals/profile/77">Jurnal Lain</a></div>
    <div class="profile-id mt-3">P-ISSN : 11112222 | E-ISSN : 33334444</div>
    <span class="num-stat accredited">S4 Accredited</span></div>
</div>
"""


def test_normalize_issn() -> None:
    assert normalize_issn("2548-3382") == "25483382"
    assert normalize_issn("1234-567x") == "1234567X"
    assert normalize_issn("12-34") is None


def test_parse_sjr_csv() -> None:
    entries, year = parse_sjr_csv(SJR_CSV.encode())
    assert year == 2024
    ca = entries[0]
    assert ca.issn == ["15424863", "00079235"] and ca.quartile == "Q1" and ca.sjr == pytest.approx(145.004)
    assert [(c.name, c.quartile) for c in ca.categories] == [("Hematology", "Q1"), ("Oncology", "Q1")]
    assert entries[1].country == "Indonesia" and entries[1].quartile == "Q3"
    assert entries[2].quartile is None and entries[2].issn == []
    with pytest.raises(SjrImportError):
        parse_sjr_csv(b"a;b;c\n1;2;3\n")


def test_sjr_index_roundtrip(tmp_path: Path) -> None:
    idx = SjrIndex(tmp_path)
    assert not idx.info().loaded
    info = idx.import_csv(SJR_CSV.encode(), "scimagojr 2024.csv")
    assert info.loaded and info.count == 3 and info.year == 2024
    again = SjrIndex(tmp_path)  # dibaca ulang dari disk
    hit = again.lookup(["0007-9235"])
    assert hit is not None and hit.quartile == "Q1"
    assert again.lookup([], "Ca A Cancer Journal for Clinicians") is not None
    assert again.lookup(["9999-9999"]) is None


def test_parse_sinta_search_matches_issn_only() -> None:
    status, data = parse_sinta_search(SINTA_PAGE, "2548-3382")
    assert status == "found"
    assert data["grade"] == 2 and data["name"] == "Jurnal Teknik Informatika Contoh"
    assert data["profile_url"].endswith("/journals/profile/5123") and data["scopus_indexed"] is True
    status, data = parse_sinta_search(SINTA_PAGE, "3333-4444")
    assert status == "found" and data["grade"] == 4 and data["profile_url"].startswith("https://sinta.")
    assert parse_sinta_search(SINTA_PAGE, "9999-9999")[0] == "not_found"
    assert parse_sinta_search("<html>Total Journals 0</html>", "2548-3382")[0] == "not_found"
    assert parse_sinta_search("<html>halaman lain</html>", "2548-3382")[0] == "unavailable"


async def test_rank_journals_uses_sjr_country_and_caches_sinta(tmp_path: Path) -> None:
    sjr = SjrIndex(tmp_path)
    sjr.import_csv(SJR_CSV.encode())
    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(str(req.url))
        return httpx.Response(200, text=SINTA_PAGE)

    sinta = SintaClient(tmp_path, "test")
    transport = httpx.MockTransport(handler)
    orig = httpx.AsyncClient

    class _Client(orig):  # type: ignore[misc, valid-type]
        def __init__(self, *a: object, **k: object) -> None:
            super().__init__(*a, transport=transport, **k)  # type: ignore[arg-type]

    httpx.AsyncClient = _Client  # type: ignore[misc]
    try:
        qs = [
            JournalQuery(key="ca", issn=["1542-4863"]),
            JournalQuery(key="id", issn=["2548-3382"]),
            JournalQuery(key="none", venue="Tidak Ada ISSN"),
        ]
        out = {r.key: r for r in await rank_journals(qs, sjr, sinta)}
        assert out["ca"].sjr is not None and out["ca"].sjr.quartile == "Q1"
        assert out["ca"].sinta is None and "United States" in (out["ca"].sinta_skipped or "")
        assert out["id"].sjr is not None and out["id"].sjr.quartile == "Q3"
        assert out["id"].sinta is not None and out["id"].sinta.grade == 2
        assert out["none"].sinta_skipped
        assert len(calls) == 1 and "2548-3382" in calls[0]
        await rank_journals(qs, sjr, sinta)  # dari cache
        assert len(calls) == 1
    finally:
        httpx.AsyncClient = orig  # type: ignore[misc]


async def test_sinta_403_is_unavailable_not_unaccredited(tmp_path: Path) -> None:
    sinta = SintaClient(tmp_path, "test")
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(403, text="Forbidden")))
    r = await sinta.lookup("2548-3382", client)
    await client.aclose()
    assert r.status == "unavailable" and r.grade is None and "403" in (r.message or "")


HOST = "127.0.0.1:50005"


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Any]:
    token = new_session_token()
    app = create_app(EngineSettings(data_dir=tmp_path), token, [HOST])
    with TestClient(app, base_url=f"http://{HOST}") as c:
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


def test_api_status_import_lookup(api: Any) -> None:
    c = api
    st = c.get("/v1/journal-rank/status").json()
    assert st["sjr"]["loaded"] is False
    bad = c.post(
        "/v1/journal-rank/sjr",
        json={"filename": "x.csv", "content_base64": base64.b64encode(b"a;b\n").decode()},
    )
    assert bad.status_code == 400
    ok = c.post(
        "/v1/journal-rank/sjr",
        json={"filename": "scimagojr.csv", "content_base64": base64.b64encode(SJR_CSV.encode()).decode()},
    )
    assert ok.status_code == 200 and ok.json()["count"] == 3
    r = c.post(
        "/v1/journal-rank/lookup", json={"journals": [{"key": "a", "issn": ["0007-9235"]}], "sinta": False}
    ).json()
    assert r["results"][0]["sjr"]["quartile"] == "Q1" and r["sjr"]["year"] == 2024
