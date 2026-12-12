"""Peringkat jurnal: impor CSV SCImago, pencarian ISSN, parser halaman SINTA (tanpa jaringan)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.providers.base_provider import ProviderStatus
from app.application import create_app
from app.config.settings import EngineSettings
from app.core.errors import ErrorCode
from app.core.security import new_session_token
from app.journal_rank import (
    CountryClient,
    JournalQuery,
    ScopusRankClient,
    SintaClient,
    normalize_issn,
    parse_serial_title,
    parse_sinta_search,
    quartile_of,
    rank_journals,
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


async def test_sinta_403_is_unavailable_not_unaccredited(tmp_path: Path) -> None:
    sinta = SintaClient(tmp_path, "test")
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(403, text="Forbidden")))
    r = await sinta.lookup("2548-3382", client)
    await client.aclose()
    assert r.status == "unavailable" and r.grade is None and "403" in (r.message or "")


# Bentuk jawaban Serial Title API (view=CITESCORE), dipangkas.
SERIAL = {
    "serial-metadata-response": {
        "entry": [
            {
                "dc:title": "Jurnal Teknik Informatika Contoh",
                "dc:publisher": "Universitas Contoh",
                "source-id": "21100829147",
                "prism:issn": "25483374",
                "prism:eIssn": "25483382",
                "subject-area": [
                    {"@code": "1712", "@abbrev": "COMP", "$": "Software"},
                    {"@code": "1700", "@abbrev": "COMP", "$": "General Computer Science"},
                ],
                "SJRList": {"SJR": [{"@year": "2023", "$": "0.180"}, {"@year": "2024", "$": "0.210"}]},
                "citeScoreYearInfoList": {
                    "citeScoreCurrentMetric": "2.1",
                    "citeScoreCurrentMetricYear": "2024",
                    "citeScoreYearInfo": [
                        {"@year": "2025", "@status": "In-Progress", "citeScoreInformationList": []},
                        {
                            "@year": "2024",
                            "@status": "Complete",
                            "citeScoreInformationList": [
                                {
                                    "citeScoreInfo": [
                                        {
                                            "docType": "all",
                                            "citeScore": "2.1",
                                            "citeScoreSubjectRank": [
                                                {"subjectCode": "1712", "rank": "250", "percentile": "48"},
                                                {"subjectCode": "1700", "rank": "90", "percentile": "61"},
                                            ],
                                        }
                                    ]
                                }
                            ],
                        },
                    ],
                },
                "link": [{"@ref": "scopus-source", "@href": "https://www.scopus.com/sourceid/21100829147"}],
            }
        ]
    }
}


def test_quartile_from_percentile() -> None:
    assert [quartile_of(p) for p in (99, 75, 74, 50, 49, 25, 24, 0)] == [
        "Q1",
        "Q1",
        "Q2",
        "Q2",
        "Q3",
        "Q3",
        "Q4",
        "Q4",
    ]
    assert quartile_of(None) is None


def test_parse_serial_title_best_subject() -> None:
    r = parse_serial_title(SERIAL, "CITESCORE")
    assert r.status == "found" and r.quartile == "Q2" and r.percentile == 61
    assert r.best_subject == "General Computer Science"
    assert r.citescore == pytest.approx(2.1) and r.citescore_year == 2024
    assert r.sjr == pytest.approx(0.21) and r.sjr_year == 2024
    assert r.scopus_url == "https://www.scopus.com/sourceid/21100829147"
    # Pada Juli 2025 CiteScore 2024 adalah yang terbaru: aktif. Pada Desember 2026 (CiteScore 2025 sudah
    # terbit) jurnal yang berhenti di 2024 ditandai tidak aktif, tetapi metrik lamanya tetap terbaca.
    assert parse_serial_title(SERIAL, "CITESCORE", today=date(2025, 7, 1)).active is True
    old = parse_serial_title(SERIAL, "CITESCORE", today=date(2026, 12, 12))
    assert old.active is False and old.quartile == "Q2" and "dihentikan" in (old.message or "")
    assert parse_serial_title(SERIAL, "CITESCORE", today=date(2026, 6, 1)).active is True


def test_discontinued_uses_citescore_year_over_coverage() -> None:
    import copy

    entry = SERIAL["serial-metadata-response"]["entry"][0]  # type: ignore[index]
    # Cakupan tercatat 2005-2005 (data Scopus kadang begitu) tetapi CiteScore 2024 ada: tetap aktif.
    odd = copy.deepcopy(SERIAL)
    odd["serial-metadata-response"]["entry"][0] |= {"coverageStartYear": "2005", "coverageEndYear": "2005"}  # type: ignore[index]
    r = parse_serial_title(odd, "CITESCORE", today=date(2025, 8, 1))
    assert r.active is True and r.coverage_end == 2005
    # Tanpa CiteScore: pakai tahun akhir cakupan.
    bare = {
        "serial-metadata-response": {
            "entry": [{k: v for k, v in entry.items() if k != "citeScoreYearInfoList"}]
        }
    }
    bare["serial-metadata-response"]["entry"][0] |= {"coverageEndYear": "2022"}
    assert parse_serial_title(bare, "STANDARD", today=date(2026, 12, 12)).active is False
    # Tanpa CiteScore maupun cakupan (mis. jurnal baru): tidak diketahui, tidak ditandai.
    none = {"serial-metadata-response": {"entry": [{"dc:title": "Baru", "source-id": "1"}]}}
    assert parse_serial_title(none, "STANDARD").active is None
    assert (
        parse_serial_title(
            {"serial-metadata-response": {"entry": [{"error": "Result set was empty"}]}}, "X"
        ).status
        == "not_found"
    )


class _Creds:
    def __init__(self, key: str | None) -> None:
        self.api_key = key


class _FakeScopus:
    def __init__(self, key: str | None = "k", deny_citescore: bool = False) -> None:
        self.credentials = _Creds(key)
        self.calls: list[tuple[str, str]] = []
        self.deny = deny_citescore

    async def serial_title(self, issn: str, view: str = "CITESCORE") -> Any:
        self.calls.append((issn, view))
        if self.deny and view == "CITESCORE":
            raise ProviderError(
                "scopus", ErrorCode.PROVIDER_AUTH_REQUIRED, ProviderStatus.AUTHENTICATION_REQUIRED, "no", 401
            )
        if issn == "2548-3382" or issn == "1542-4863":
            return SERIAL
        return None


class _FakeOpenAlex:
    def __init__(self) -> None:
        self.credentials = _Creds("k")

    async def source_by_issn(self, issn: str) -> Any:
        return {"country_code": "US" if issn == "1542-4863" else "ID", "display_name": "x"}


async def test_rank_journals_scopus_country_sinta(tmp_path: Path) -> None:
    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(str(req.url))
        return httpx.Response(200, text=SINTA_PAGE)

    sinta = SintaClient(tmp_path, "test")
    orig = httpx.AsyncClient
    transport = httpx.MockTransport(handler)

    class _Client(orig):  # type: ignore[misc, valid-type]
        def __init__(self, *a: object, **k: object) -> None:
            super().__init__(*a, transport=transport, **k)  # type: ignore[arg-type]

    httpx.AsyncClient = _Client  # type: ignore[misc]
    try:
        fs = _FakeScopus()
        scopus = ScopusRankClient(tmp_path, fs)
        countries = CountryClient(tmp_path, _FakeOpenAlex())
        qs = [
            JournalQuery(key="us", issn=["1542-4863"]),
            JournalQuery(key="id", issn=["2548-3382"]),
            JournalQuery(key="none", venue="Tanpa ISSN"),
        ]
        out = {r.key: r for r in await rank_journals(qs, scopus, countries, sinta)}
        assert out["us"].scopus is not None and out["us"].scopus.quartile == "Q2"
        assert out["us"].sinta is None and "US" in (out["us"].sinta_skipped or "")
        assert out["id"].sinta is not None and out["id"].sinta.grade == 2 and out["id"].country == "ID"
        assert out["none"].scopus is None and out["none"].sinta_skipped
        assert len(calls) == 1 and len(fs.calls) == 2
        await rank_journals(qs, scopus, countries, sinta)  # semua dari cache
        assert len(calls) == 1 and len(fs.calls) == 2
    finally:
        httpx.AsyncClient = orig  # type: ignore[misc]


async def test_scopus_without_key_and_without_citescore_view(tmp_path: Path) -> None:
    r = await ScopusRankClient(tmp_path / "a", _FakeScopus(key=None)).lookup("25483382")
    assert r.status == "no_key" and r.quartile is None
    fs = _FakeScopus(deny_citescore=True)
    r = await ScopusRankClient(tmp_path / "b", fs).lookup("25483382")
    assert [v for _, v in fs.calls] == ["CITESCORE", "STANDARD"]
    assert r.status == "found" and r.view == "STANDARD" and "persentil" in (r.message or "")


HOST = "127.0.0.1:50005"


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Any]:
    token = new_session_token()
    app = create_app(EngineSettings(data_dir=tmp_path), token, [HOST])
    with TestClient(app, base_url=f"http://{HOST}") as c:
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


def test_api_status_and_lookup_without_keys(api: Any) -> None:
    st = api.get("/v1/journal-rank/status").json()
    assert st["scopus"]["configured"] is False
    r = api.post(
        "/v1/journal-rank/lookup", json={"journals": [{"key": "a", "issn": ["0007-9235"]}], "sinta": False}
    )
    body = r.json()
    assert r.status_code == 200 and body["scopus_configured"] is False
    assert body["results"][0]["scopus"]["status"] == "no_key"
    assert api.delete("/v1/journal-rank/cache").json() == {"cleared": True}
