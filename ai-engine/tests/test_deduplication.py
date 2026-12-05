from __future__ import annotations

from app.academic_retrieval.deduplication import deduplicate, first_author_key
from app.academic_retrieval.metadata_normalizer import (
    Author,
    CitationCount,
    Identifiers,
    ProviderSearchResult,
    Publication,
)

T = "2026-12-05T00:00:00+00:00"
TITLE = "Deep learning for citation hallucination detection"


def pub(
    provider: str,
    title: str = TITLE,
    *,
    doi: str | None = None,
    year: int | None = 2024,
    authors: list[str] | None = None,
    cites: int | None = None,
    **ids: str,
) -> Publication:
    return Publication(
        provider=provider,
        title=title,
        year=year,
        authors=[Author(name=a) for a in (authors if authors is not None else ["Ana Smith"])],
        identifiers=Identifiers(doi=doi, **ids),
        citation_count=CitationCount(provider=provider, count=cites, retrieved_at=T)
        if cites is not None
        else None,
        retrieved_at=T,
    )


def res(provider: str, *items: Publication) -> ProviderSearchResult:
    return ProviderSearchResult(provider=provider, items=list(items))


def test_first_author_key_variants() -> None:
    for name in ["Yann LeCun", "LeCun Y", "LeCun Y.", "LeCun, Yann", "Y. LeCun", "Yann LeCún"]:
        assert first_author_key([Author(name=name)]) == "lecun", name
    assert first_author_key([Author(name="Xin Wu")]) == "wu"
    assert first_author_key([Author(name="x", family="van der Berg")]) == "berg"
    assert first_author_key([]) is None


def test_same_doi_merges_and_citations_are_not_summed() -> None:
    out, stats = deduplicate(
        [
            res("crossref", pub("crossref", doi="10.1234/ABC", cites=10)),
            res("openalex", pub("openalex", doi="https://doi.org/10.1234/abc", cites=12, openalex="W1")),
        ]
    )
    assert stats.clusters == 1 and stats.merged_records == 1
    r = out[0]
    assert r.cluster_id == "doi:10.1234/abc"
    assert r.sources == ["crossref", "openalex"]
    assert {c.provider: c.count for c in r.citation_counts} == {"crossref": 10, "openalex": 12}
    assert r.metadata_status == "consistent"
    assert r.identifiers.openalex == "W1"


def test_identical_title_different_doi_not_merged_but_flagged() -> None:
    """AC CN-023."""
    out, stats = deduplicate(
        [
            res("crossref", pub("crossref", doi="10.1234/a")),
            res("openalex", pub("openalex", doi="10.1234/b")),
        ]
    )
    assert stats.clusters == 2
    a, b = sorted(out, key=lambda r: r.cluster_id)
    assert a.possible_duplicates == [b.cluster_id] and b.possible_duplicates == [a.cluster_id]


def test_pmid_link_cannot_bridge_two_different_dois() -> None:
    out, stats = deduplicate(
        [
            res("pubmed", pub("pubmed", doi="10.1234/a", pmid="1")),
            res("openalex", pub("openalex", doi="10.1234/b", pmid="1")),
        ]
    )
    assert stats.clusters == 2 and stats.doi_conflicts_blocked == 1
    assert all(r.possible_duplicates for r in out)


def test_title_year_author_merges_record_without_doi() -> None:
    out, _ = deduplicate(
        [
            res("crossref", pub("crossref", doi="10.1234/a", authors=["Ana Smith"])),
            res("scopus", pub("scopus", authors=["Smith A."], scopus_eid="2-s2.0-1")),
        ]
    )
    assert len(out) == 1
    assert out[0].identifiers.scopus_eid == "2-s2.0-1"


def test_title_match_with_different_year_is_flagged_not_merged() -> None:
    out, _ = deduplicate(
        [
            res("crossref", pub("crossref", year=2024)),
            res("s2", pub("s2", year=2023)),
        ]
    )
    assert len(out) == 2 and all(r.possible_duplicates for r in out)


def test_short_titles_never_fuzzy_merge() -> None:
    out, _ = deduplicate([res("crossref", pub("crossref", "Editorial")), res("s2", pub("s2", "Editorial"))])
    assert len(out) == 2 and not any(r.possible_duplicates for r in out)


def test_conflicts_and_provenance() -> None:
    out, _ = deduplicate(
        [
            res("crossref", pub("crossref", doi="10.1234/a", year=2021)),
            res("openalex", pub("openalex", doi="10.1234/a", year=2022)),
        ]
    )
    r = out[0]
    assert r.year == 2021 and r.field_provenance["year"] == "crossref"
    assert r.metadata_status == "conflict"
    assert r.conflicts[0].field == "year" and r.conflicts[0].values == {"crossref": 2021, "openalex": 2022}


def test_relevance_rrf_rewards_agreement() -> None:
    shared = "Shared paper about retrieval augmented verification"
    out, _ = deduplicate(
        [
            res(
                "crossref",
                pub("crossref", "Only in crossref, ranked first ok", doi="10.1234/x"),
                pub("crossref", shared, doi="10.1234/s"),
            ),
            res("openalex", pub("openalex", shared, doi="10.1234/s")),
        ]
    )
    assert out[0].cluster_id == "doi:10.1234/s" and out[0].relevance_score == 1.0
    assert out[1].relevance_score is not None and out[1].relevance_score < 1.0


def test_dedup_disabled_keeps_every_record() -> None:
    out, stats = deduplicate(
        [
            res("crossref", pub("crossref", doi="10.1234/a")),
            res("openalex", pub("openalex", doi="10.1234/a")),
        ],
        enabled=False,
    )
    assert stats.clusters == 2 and len({r.cluster_id for r in out}) == 2
