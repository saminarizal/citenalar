from __future__ import annotations

import pytest

from app.academic_retrieval.metadata_normalizer import Publication, SearchQuery
from app.academic_retrieval.query_translator import (
    And,
    Not,
    Or,
    PostFilters,
    QuerySyntaxError,
    Term,
    apply_post_filters,
    parse_boolean,
    render_generic,
    translate,
)


def q(**kw: object) -> SearchQuery:
    return SearchQuery(**kw)  # type: ignore[arg-type]


# ------------------------------------------------------------------ parser
def test_parse_implicit_and_phrase_and_negation() -> None:
    ast = parse_boolean('citation "large language model" -survey')
    assert ast == And((Term("citation"), Term("large language model", exact=True), Not(Term("survey"))))


def test_parse_precedence_or_binds_looser_than_and() -> None:
    ast = parse_boolean("a b OR c")
    assert ast == Or((And((Term("a"), Term("b"))), Term("c")))


def test_parse_groups_fields_and_not_keyword() -> None:
    ast = parse_boolean('(llm OR gpt) AND title:"citation" NOT au:smith')
    assert ast == And(
        (
            Or((Term("llm"), Term("gpt"))),
            Term("citation", exact=True, field="title"),
            Not(Term("smith", field="author")),
        )
    )


def test_lowercase_operators_are_words_and_hyphenated_words_stay_whole() -> None:
    assert parse_boolean("covid-19 and vaccine") == And((Term("covid-19"), Term("and"), Term("vaccine")))


@pytest.mark.parametrize(
    "bad",
    ['"unterminated', "(a OR b", "a OR b)", "a AND", "()", "title:(a)", "OR a"],
)
def test_syntax_errors_are_reported(bad: str) -> None:
    with pytest.raises(QuerySyntaxError):
        parse_boolean(bad)


def test_only_exclusions_is_rejected() -> None:
    with pytest.raises(QuerySyntaxError):
        translate("crossref", q(exclude=["survey"]))
    with pytest.raises(QuerySyntaxError):
        translate("pubmed", q(keywords="-survey"))


def test_render_generic_roundtrip_is_readable() -> None:
    ast = parse_boolean('(llm OR gpt) "citation error" -survey')
    assert ast is not None
    assert render_generic(ast) == '(llm OR gpt) AND "citation error" AND NOT survey'


# ---------------------------------------------------------------- renderers
BOOL = q(keywords='(llm OR gpt) "citation error" -survey', year_from=2020, year_to=2024)


def test_pubmed_full_boolean() -> None:
    t = translate("pubmed", BOOL)
    assert t.params["term"] == '(llm OR gpt) AND "citation error" AND 2020:2024[dp] NOT survey'
    assert t.warnings == [] and not t.post_filters.active()


def test_scopus_full_boolean() -> None:
    t = translate("scopus", BOOL)
    assert t.params["query"] == (
        '(TITLE-ABS-KEY(llm) OR TITLE-ABS-KEY(gpt)) AND TITLE-ABS-KEY("citation error") '
        "AND PUBYEAR > 2019 AND PUBYEAR < 2025 AND NOT TITLE-ABS-KEY(survey)"
    )


def test_openalex_boolean_in_search_param() -> None:
    t = translate("openalex", BOOL)
    assert t.params["search"] == '(llm OR gpt) AND "citation error" NOT survey'
    assert t.params["filter"] == "publication_year:2020-2024"
    assert not t.post_filters.active()


def test_openalex_plain_words_stay_plain() -> None:
    t = translate("openalex", q(keywords="citation hallucination"))
    assert t.params == {"search": "citation hallucination"}


def test_crossref_degrades_with_warnings_and_post_filter() -> None:
    t = translate("crossref", BOOL)
    assert t.params["query.bibliographic"] == "llm gpt citation error"
    assert t.params["filter"] == "from-pub-date:2020,until-pub-date:2024"
    assert any("OR" in w for w in t.warnings)
    assert any("NOT" in w for w in t.warnings)
    assert any("frasa" in w for w in t.warnings)
    assert t.post_filters.exclude == [Term("survey")]


def test_s2_plain_text_hyphen_and_post_filter() -> None:
    t = translate("s2", q(keywords="covid-19 vaccine -survey", issn="1234-567x", journal="Nature, Medicine"))
    assert t.params["query"] == "covid 19 vaccine"
    assert t.params["venue"] == "Nature  Medicine"
    assert t.post_filters.exclude == [Term("survey")]
    assert t.post_filters.issn == "1234-567X"
    assert any("hubung" in w for w in t.warnings)


def test_s2_without_positive_text_is_unsupported_not_empty() -> None:
    t = translate("s2", q(issn="1234-5678"))
    assert not t.supported and t.reason and "kata kunci" in t.reason


def test_pmid_mode_and_crossref_unsupported() -> None:
    assert translate("pubmed", q(pmid="26017442")).mode == "pmid"
    cr = translate("crossref", q(pmid="26017442"))
    assert not cr.supported and cr.reason and "PMID" in cr.reason


def test_doi_mode_warns_when_other_criteria_ignored() -> None:
    t = translate("openalex", q(doi="https://doi.org/10.1038/NATURE14539", keywords="x"))
    assert t.mode == "doi" and t.params == {"doi": "10.1038/nature14539"}
    assert t.warnings


def test_invalid_doi_rejected() -> None:
    with pytest.raises(QuerySyntaxError):
        translate("crossref", q(doi="not-a-doi"))


def test_openalex_title_and_author_go_to_filter_and_lookup() -> None:
    t = translate("openalex", q(title="Deep learning", author="LeCun", issn="00280836"))
    assert t.params["filter"] == "title.search:Deep learning,primary_location.source.issn:0028-0836"
    assert t.author_lookup == ["LeCun"]
    assert "search" not in t.params


def test_or_not_is_unsupported_in_pubmed() -> None:
    t = translate("pubmed", q(keywords="a OR NOT b"))
    assert not t.supported


# --------------------------------------------------------------- post filter
def _pub(
    title: str, abstract: str | None = None, venue: str | None = None, issn: list[str] | None = None
) -> Publication:
    return Publication(provider="x", title=title, abstract=abstract, venue=venue, issn=issn or [])


def test_post_filter_exclusion_uses_title_and_abstract() -> None:
    items = [
        _pub("A survey of citation errors"),
        _pub("Citation errors", abstract="We present a systematic survey"),
        _pub("Citation errors in LLMs", abstract="Detection method"),
        _pub("Citation surveyor tool"),  # 'surveyor' ≠ 'survey' (batas kata)
    ]
    kept, notes = apply_post_filters(items, PostFilters(exclude=[Term("survey")]))
    assert [p.title for p in kept] == ["Citation errors in LLMs", "Citation surveyor tool"]
    assert "2 hasil dibuang" in notes[0]
    assert "tanpa abstrak" in notes[0]


def test_post_filter_compound_not() -> None:
    items = [_pub("llm citation"), _pub("llm only"), _pub("citation only")]
    kept, _ = apply_post_filters(items, PostFilters(exclude=[And((Term("llm"), Term("citation")))]))
    assert [p.title for p in kept] == ["llm only", "citation only"]


def test_post_filter_issn_drops_records_without_issn() -> None:
    items = [_pub("a", issn=["1234-5678"]), _pub("b"), _pub("c", issn=["9999-9999"])]
    kept, notes = apply_post_filters(items, PostFilters(issn="1234-5678"))
    assert [p.title for p in kept] == ["a"]
    assert "2 hasil dibuang" in notes[0]
