"""S2 metadata verification + decision engine + template explanation (tanpa jaringan)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import (
    Author,
    CitationCount,
    Identifiers,
    ProviderSearchResult,
    Publication,
    SearchQuery,
)
from app.academic_retrieval.providers.base_provider import ProviderStatus
from app.core.errors import ErrorCode
from app.decision_engine import DecisionThresholds, SupportSignals, decide
from app.explainability import explain
from app.metadata_verification import MetadataThresholds, MetadataVerifier, ReferenceInput, title_similarity

T = "2026-12-05T00:00:00+00:00"
DEEP = Publication(
    provider="x",
    title="Deep learning",
    year=2015,
    venue="Nature",
    authors=[Author(name="Yann LeCun"), Author(name="Yoshua Bengio"), Author(name="Geoffrey Hinton")],
    identifiers=Identifiers(doi="10.1038/nature14539"),
    citation_count=CitationCount(provider="x", count=1, retrieved_at=T),
    retrieved_at=T,
)
OTHER = DEEP.model_copy(
    update={
        "title": "A completely different paper about soil chemistry",
        "identifiers": Identifiers(doi="10.1234/other"),
    }
)


@dataclass
class Info:
    id: str
    display_name: str
    access_mode: str = "api"


class Fake:
    def __init__(
        self,
        pid: str,
        by_doi: dict[str, Publication] | None = None,
        search_items: list[Publication] | None = None,
        fail: bool = False,
    ) -> None:
        self.id = pid
        self.info = Info(pid, pid)
        self.last_status = ProviderStatus.AVAILABLE
        self.by_doi = {k: v.model_copy(update={"provider": pid}) for k, v in (by_doi or {}).items()}
        self.items = [p.model_copy(update={"provider": pid}) for p in (search_items or [])]
        self.fail = fail
        self.queries: list[SearchQuery] = []

    def _maybe_fail(self) -> None:
        if self.fail:
            raise ProviderError(
                self.id, ErrorCode.PROVIDER_UNAVAILABLE, ProviderStatus.UNAVAILABLE, "down", 503
            )

    async def get_by_doi(self, dois: list[str]) -> dict[str, Publication | None]:
        self._maybe_fail()
        return {d: self.by_doi.get(d) for d in dois}

    async def search(self, q: SearchQuery) -> ProviderSearchResult:
        self._maybe_fail()
        self.queries.append(q)
        return ProviderSearchResult(provider=self.id, items=self.items)


class Reg:
    def __init__(self, *ps: Fake) -> None:
        self.p = {x.id: x for x in ps}

    def get(self, pid: str) -> Any:
        return self.p.get(pid)


def verifier(*ps: Fake) -> MetadataVerifier:
    return MetadataVerifier(Reg(*ps), MetadataThresholds(timeout_s=5))  # type: ignore[arg-type]


IDS = ["crossref", "openalex", "s2"]


def test_title_similarity_is_length_sensitive() -> None:
    assert title_similarity("Deep learning", "Deep Learning.") == 1.0
    assert title_similarity("Deep learning", "Deep learning for medical image segmentation: a survey") < 0.5


async def test_doi_found_consistent() -> None:
    v = verifier(*(Fake(p, by_doi={"10.1038/nature14539": DEEP}) for p in IDS))
    m = await v.verify(
        ReferenceInput(
            doi="https://doi.org/10.1038/NATURE14539",
            title="Deep learning",
            authors=["LeCun", "Bengio", "Hinton"],
            year="2015",
            venue="Nature",
        ),
        IDS,
    )
    assert m.existence == "found" and m.match_method == "doi" and m.coverage == "full"
    assert m.severity == "none" and not m.indicators
    assert {f.field: f.status for f in m.fields} == {
        "doi": "match",
        "title": "match",
        "authors": "match",
        "year": "match",
        "venue": "match",
    }
    d = decide(m)
    assert (
        d.final_status == "insufficient_evidence"
        and d.support_assessed is False
        and "R4:no_evidence_text" in d.rules_fired
    )
    assert "belum dinilai" in explain(d, m).text


async def test_doi_of_another_work_is_I2_and_invalid_metadata() -> None:
    provs = [Fake(p, by_doi={"10.1234/other": OTHER}, search_items=[DEEP]) for p in IDS]
    m = await verifier(*provs).verify(
        ReferenceInput(doi="10.1234/other", title="Deep learning", authors=["LeCun"], year=2015), IDS
    )
    assert [i.code for i in m.indicators] == ["I2"]
    assert m.existence == "found" and m.match_method == "title" and m.doi_resolves_to is not None
    assert m.severity == "critical"
    d = decide(m)
    assert d.final_status == "invalid_metadata" and d.secondary_status == "insufficient_evidence"


async def test_absent_everywhere_with_two_indicators_is_suspected_fabricated() -> None:
    provs = [Fake(p) for p in IDS]
    m = await verifier(*provs).verify(
        ReferenceInput(doi="10.9999/fake.1", title="Quantum citation entanglement in medieval spreadsheets"),
        IDS,
    )
    assert m.existence == "not_found" and {i.code for i in m.indicators} == {"I1", "I3"}
    d = decide(m)
    assert d.final_status == "suspected_fabricated"


async def test_ac_cn045_single_indicator_is_unverified() -> None:
    """AC CN-045: tidak ditemukan di semua provider + hanya 1 indikator → UNVERIFIED + finding."""
    provs = [Fake(p) for p in IDS]
    m = await verifier(*provs).verify(ReferenceInput(doi="10.9999/fake.1"), IDS)
    assert m.existence == "not_found" and [i.code for i in m.indicators] == ["I1"]
    d = decide(m)
    assert d.final_status == "unverified"
    assert any(f.type == "not_found" for f in d.findings) and any(
        f.type == "indicator_I1" for f in d.findings
    )
    assert "tidak otomatis berarti palsu" in explain(d, m).text


async def test_weak_indicator_alone_never_fabricated() -> None:
    m = await verifier(Fake("crossref")).verify(
        ReferenceInput(title="Some unknown title of a paper", year=2090), ["crossref"]
    )
    # hanya 1 provider menjawab → I3 tidak dipicu; I6 (tahun mustahil) saja tidak cukup
    assert [i.code for i in m.indicators] == ["I6"]
    assert decide(m).final_status == "unverified"


async def test_all_providers_down_is_unknown_not_absent() -> None:
    m = await verifier(*(Fake(p, fail=True) for p in IDS)).verify(
        ReferenceInput(doi="10.1038/nature14539", title="Deep learning"), IDS
    )
    assert m.existence == "unknown" and m.coverage == "none" and not m.indicators
    assert decide(m).final_status == "unverified" and decide(m).rules_fired == ["R1:no_provider_coverage"]


async def test_partial_coverage_still_finds_and_reports() -> None:
    provs = [Fake("crossref", by_doi={"10.1038/nature14539": DEEP}), Fake("openalex", fail=True)]
    m = await verifier(*provs).verify(
        ReferenceInput(doi="10.1038/nature14539", title="Deep learning"), ["crossref", "openalex"]
    )
    assert m.existence == "found" and m.coverage == "partial"
    assert any(f.type == "partial_coverage" for f in decide(m).findings)


async def test_year_and_author_wrong_is_critical() -> None:
    provs = [Fake(p, by_doi={"10.1038/nature14539": DEEP}) for p in IDS]
    m = await verifier(*provs).verify(
        ReferenceInput(doi="10.1038/nature14539", title="Deep learning", authors=["Smith"], year=2009), IDS
    )
    st = {f.field: f.status for f in m.fields}
    assert st["year"] == "mismatch" and st["authors"] == "mismatch" and m.severity == "critical"
    assert decide(m).final_status == "invalid_metadata"


async def test_year_off_by_one_is_minor_finding_only() -> None:
    provs = [Fake(p, by_doi={"10.1038/nature14539": DEEP}) for p in IDS]
    m = await verifier(*provs).verify(
        ReferenceInput(doi="10.1038/nature14539", title="Deep learning", year=2016), IDS
    )
    assert m.severity == "minor"
    d = decide(m)
    assert d.final_status == "insufficient_evidence" and any(
        f.type == "metadata_year_minor" for f in d.findings
    )


async def test_title_search_rejects_generic_superstring() -> None:
    long_title = DEEP.model_copy(
        update={
            "title": "Deep learning for medical image segmentation: a survey",
            "identifiers": Identifiers(),
            "year": 2021,
        }
    )
    provs = [Fake(p, search_items=[long_title]) for p in IDS]
    m = await verifier(*provs).verify(ReferenceInput(title="Deep learning", year=2015), IDS)
    assert m.existence == "not_found" and m.candidates and m.candidates[0].title_sim < 0.5


async def test_not_configured_provider_is_skipped_not_counted() -> None:
    oa = Fake("openalex", by_doi={"10.1038/nature14539": DEEP})
    oa.last_status = ProviderStatus.NOT_CONFIGURED
    m = await verifier(oa, Fake("crossref")).verify(
        ReferenceInput(doi="10.1038/nature14539"), ["openalex", "crossref"]
    )
    assert [(a.provider, a.outcome) for a in m.attempts] == [
        ("openalex", "skipped"),
        ("crossref", "not_found"),
    ]
    assert not m.indicators  # hanya 1 sumber menjawab → bukan indikator


# ---------------------------------------------------------------- decision support rules
@pytest.fixture
async def found_meta() -> Any:
    return await verifier(*(Fake(p, by_doi={"10.1038/nature14539": DEEP}) for p in IDS)).verify(
        ReferenceInput(doi="10.1038/nature14539", title="Deep learning"), IDS
    )


@pytest.mark.parametrize(
    ("signals", "status", "rule"),
    [
        (
            dict(
                evidence_scope="abstract",
                evidence_count=3,
                relevance=0.7,
                entail=0.9,
                neutral=0.05,
                contradict=0.05,
            ),
            "supported",
            "R6b:entailment",
        ),
        (
            dict(
                evidence_scope="abstract",
                evidence_count=3,
                relevance=0.7,
                entail=0.1,
                neutral=0.2,
                contradict=0.7,
            ),
            "contradictory",
            "R6a:contradiction",
        ),
        (
            dict(
                evidence_scope="abstract",
                evidence_count=3,
                relevance=0.7,
                entail=0.2,
                neutral=0.7,
                contradict=0.1,
            ),
            "insufficient_evidence",
            "R6c:abstract_only_not_entailed",
        ),
        (
            dict(
                evidence_scope="fulltext",
                evidence_count=9,
                relevance=0.7,
                entail=0.2,
                neutral=0.7,
                contradict=0.1,
            ),
            "unsupported",
            "R6d:not_entailed_fulltext",
        ),
        (
            dict(
                evidence_scope="abstract",
                evidence_count=3,
                relevance=0.05,
                max_retrieval_score=0.1,
                entail=0.9,
                neutral=0.05,
                contradict=0.05,
            ),
            "irrelevant_citation",
            "R5:irrelevant",
        ),
        (
            dict(
                evidence_scope="abstract",
                evidence_count=3,
                relevance=0.7,
                entail=0.52,
                neutral=0.46,
                contradict=0.02,
            ),
            "insufficient_evidence",
            "R8:abstain(margin=0.06)",
        ),
        (
            dict(evidence_scope="abstract", evidence_count=3, relevance=0.7),
            "insufficient_evidence",
            "R4b:nli_not_run",
        ),
    ],
)
async def test_support_rules(found_meta: Any, signals: dict[str, Any], status: str, rule: str) -> None:
    s = SupportSignals(**signals)
    d = decide(found_meta, s, DecisionThresholds())
    assert d.final_status == status and rule in d.rules_fired and d.calibrated is False
    text = explain(d, found_meta, s, "en").text
    assert "uncalibrated" in text or d.confidence is None
    assert "provisional" in text
