"""Cek retraksi dan pemberitahuan editorial (Crossref `updated-by`)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import httpx

from app.academic_retrieval.deduplication import deduplicate
from app.academic_retrieval.metadata_normalizer import (
    EditorialNotice,
    Identifiers,
    ProviderSearchResult,
    Publication,
    notices_from_crossref,
)
from app.academic_retrieval.notices import attach_notices
from app.academic_retrieval.providers.base_provider import ProviderCredentials
from app.academic_retrieval.providers.crossref_provider import CrossrefProvider
from app.decision_engine import decide
from app.explainability import explain
from app.metadata_verification import MetadataVerification
from app.recommendation import RecommendRequest, recommend

from .providers.helpers import Recorder, json_response, no_sleep
from .test_pipeline import FakeModels
from .test_recommendation import CLAIM, SUPPORT, ClosableReg
from .test_verification import Fake

# Bentuk `updated-by` mengikuti respons Crossref untuk 10.1021/am300292v (diperiksa 2026-12-06).
RETRACTED = [
    {
        "DOI": "10.1021/acsami.9b11759",
        "type": "retraction",
        "label": "Retraction",
        "source": "retraction-watch",
        "updated": {"date-parts": [[2019, 7, 26]]},
        "record-id": "20946",
    }
]


def test_parse_updated_by_types_dates_and_duplicates() -> None:
    ns = notices_from_crossref(
        [
            *RETRACTED,
            {**RETRACTED[0], "source": "publisher"},  # retraksi yang sama dari penerbit → satu saja
            {"DOI": "10.5555/eoc", "type": "expression_of_concern", "updated": {"date-parts": [[2021, 3]]}},
            {"DOI": "10.5555/err", "type": "erratum", "label": "Erratum"},
            {"DOI": "10.5555/x", "type": "new_edition"},
            "bukan objek",
        ]
    )
    assert [(n.type, n.notice_doi, n.date) for n in ns] == [
        ("retraction", "10.1021/acsami.9b11759", "2019-07-26"),
        ("expression_of_concern", "10.5555/eoc", "2021-03"),
        ("correction", "10.5555/err", None),
        ("other", "10.5555/x", None),
    ]
    assert ns[0].source == "retraction-watch" and ns[0].label == "Retraction"
    assert notices_from_crossref(None) == []


def test_crossref_normalize_reads_updated_by() -> None:
    pub = CrossrefProvider.normalize({"DOI": "10.1021/AM300292V", "title": ["X"], "updated-by": RETRACTED})
    assert pub.notices and pub.notices[0].type == "retraction"


async def test_get_notices_batches_dois_in_one_filter_request() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        q = parse_qs(urlparse(str(req.url)).query)
        assert q["select"] == ["DOI,updated-by"]
        dois = [f.removeprefix("doi:") for f in q["filter"][0].split(",")]
        items = [{"DOI": d, **({"updated-by": RETRACTED} if d == "10.1021/am300292v" else {})} for d in dois]
        items = [i for i in items if i["DOI"] != "10.5555/missing"]  # DOI tak terdaftar tidak muncul
        return json_response({"message": {"items": items}})

    rec = Recorder(handler)
    p = CrossrefProvider(transport=rec.transport, sleep=no_sleep)
    p.set_credentials(ProviderCredentials(contact_email="dev@example.org"))
    out = await p.get_notices(
        ["10.1021/AM300292V", "https://doi.org/10.5555/ok", "10.5555/missing", "bukan doi"]
    )
    await p.aclose()
    assert len(rec.requests) == 1
    assert out["10.1021/am300292v"][0].type == "retraction"
    assert out["10.5555/ok"] == []
    assert "10.5555/missing" not in out


def _pub(provider: str, doi: str, notices: list[EditorialNotice] | None = None) -> Publication:
    return Publication(
        provider=provider, title="Sama", year=2020, identifiers=Identifiers(doi=doi), notices=notices or []
    )


def test_dedup_merges_notices_from_members() -> None:
    n = notices_from_crossref(RETRACTED)
    recs, _ = deduplicate(
        [
            ProviderSearchResult(provider="openalex", items=[_pub("openalex", "10.1021/am300292v")]),
            ProviderSearchResult(provider="crossref", items=[_pub("crossref", "10.1021/am300292v", n)]),
        ]
    )
    assert len(recs) == 1 and recs[0].retracted and len(recs[0].notices) == 1


class NoticeCrossref(Fake):
    def __init__(self, notices: dict[str, list[EditorialNotice]], fail: bool = False) -> None:
        super().__init__("crossref", fail=fail)
        self.notices = notices
        self.asked: list[list[str]] = []

    async def get_notices(self, dois: list[str]) -> dict[str, list[EditorialNotice]]:
        self._maybe_fail()
        self.asked.append(dois)
        return {d: self.notices.get(d, []) for d in dois if d != "10.5555/unknown"}


async def test_attach_checks_only_records_without_crossref() -> None:
    recs, _ = deduplicate(
        [
            ProviderSearchResult(
                provider="openalex",
                items=[_pub("openalex", "10.1021/am300292v"), _pub("openalex", "10.5555/unknown")],
            ),
            ProviderSearchResult(provider="crossref", items=[_pub("crossref", "10.5555/ok")]),
        ]
    )
    assert len(recs) == 3  # DOI berbeda tidak pernah digabung, meski judulnya sama
    cr = NoticeCrossref({"10.1021/am300292v": notices_from_crossref(RETRACTED)})
    await attach_notices(recs, ClosableReg(cr))  # type: ignore[arg-type]
    by = {r.identifiers.doi: r for r in recs}
    assert by["10.1021/am300292v"].retracted and by["10.1021/am300292v"].notices_checked
    assert by["10.5555/ok"].notices_checked and not by["10.5555/ok"].retracted
    assert not by["10.5555/unknown"].notices_checked  # tidak ada di Crossref: status tidak diketahui
    assert sorted(cr.asked[0]) == ["10.1021/am300292v", "10.5555/unknown"]


async def test_attach_failure_leaves_records_unchecked() -> None:
    recs, _ = deduplicate([ProviderSearchResult(provider="s2", items=[_pub("s2", "10.1021/am300292v")])])
    cr = NoticeCrossref({}, fail=True)
    await attach_notices(recs, ClosableReg(cr))  # type: ignore[arg-type]
    assert not recs[0].notices_checked and recs[0].notices == []


def test_retraction_is_an_error_finding_and_explained_without_changing_status() -> None:
    recs, _ = deduplicate(
        [
            ProviderSearchResult(
                provider="crossref",
                items=[_pub("crossref", "10.1021/am300292v", notices_from_crossref(RETRACTED))],
            )
        ]
    )
    meta = MetadataVerification(existence="found", coverage="full", match_method="doi", matched=recs[0])
    d = decide(meta, None)
    f = [x for x in d.findings if x.type == "notice_retraction"]
    assert f and f[0].severity == "error"
    assert "DITARIK" in f[0].detail and "Retraction Watch" in f[0].detail and "2019-07-26" in f[0].detail
    assert "https://doi.org/10.1021/acsami.9b11759" in f[0].detail
    assert (
        d.final_status
        == decide(
            meta.model_copy(update={"matched": recs[0].model_copy(update={"notices": []})}), None
        ).final_status
    )
    assert any("DITARIK" in p for p in explain(d, meta, None, "id").points)


async def test_recommendation_puts_retracted_candidates_last() -> None:
    other = SUPPORT.model_copy(
        update={"identifiers": Identifiers(doi="10.5555/support2"), "title": "Other surrogate"}
    )
    cr = NoticeCrossref({"10.5555/support": notices_from_crossref(RETRACTED)})
    reg = ClosableReg(Fake("openalex", search_items=[SUPPORT, other]), cr)
    res = await recommend(RecommendRequest(claim=CLAIM, providers=["openalex"]), reg, FakeModels())
    dois = [c.record.identifiers.doi for c in res.candidates]
    assert dois[-1] == "10.5555/support"
    assert res.candidates[-1].record.retracted and res.candidates[-1].record.notices_checked
