from __future__ import annotations

import pytest

from app.citation_extraction import extract, find_markers, parse_entry, split_entries, strip_markers
from app.document_processing import parse_document


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("Models fail [1], [3-5].", [("numeric", [1]), ("numeric", [3, 4, 5])]),
        ("As in [2, 7–8].", [("numeric", [2, 7, 8])]),
        (
            "Vision improved (LeCun et al., 2015; Krizhevsky & Hinton, 2012a, p. 4).",
            [("author_year", [("lecun", "2015"), ("krizhevsky", "2012a")])],
        ),
        ("Smith and Doe (2020) disagree.", [("author_year", [("smith", "2020")])]),
        (
            "Menurut Putra dkk. (2021) stabil (lihat Wijaya, 2019).",
            [("author_year", [("wijaya", "2019")]), ("author_year", [("putra", "2021")])],
        ),
        ("Data from van der Berg (2019).", [("author_year", [("berg", "2019")])]),
        ("The sample (n = 30) was small (see Table 2) in 2020.", []),
    ],
)
def test_find_markers(sentence: str, expected: list[tuple[str, list[object]]]) -> None:
    got = [(style, nums or keys) for _, style, nums, keys in find_markers(sentence)]
    assert got == expected


def test_strip_markers_leaves_clean_claim() -> None:
    assert strip_markers("As shown, models fail [1], [3-5].") == "As shown, models fail."
    assert strip_markers("Vision improved (LeCun et al., 2015).") == "Vision improved."
    assert strip_markers("Smith and Doe (2020) disagree.") == "Smith and Doe disagree."


@pytest.mark.parametrize(
    "raw",
    [
        "LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep learning. Nature, 521(7553), 436–444. https://doi.org/10.1038/nature14539",
        'Y. LeCun, Y. Bengio, and G. Hinton, "Deep learning," Nature, vol. 521, no. 7553, pp. 436-444, 2015, doi: 10.1038/nature14539.',
        "LeCun Y, Bengio Y, Hinton G. Deep learning. Nature. 2015;521(7553):436-44. doi:10.1038/nature14539",
    ],
)
def test_parse_entry_apa_ieee_vancouver(raw: str) -> None:
    e = parse_entry("r1", None, raw)
    assert e.authors == ["LeCun", "Bengio", "Hinton"]
    assert e.year == "2015" and e.title == "Deep learning" and e.venue == "Nature"
    assert e.doi == "10.1038/nature14539"


def test_parse_entry_particles_and_question_title() -> None:
    e = parse_entry(
        "r",
        None,
        "van der Berg, A. J., & Lee, K. (2019). Citation errors in science: A review? Journal of Things, 3(1), 1–9.",
    )
    assert e.authors == ["van der Berg", "Lee"] and e.first_author_key == "berg"
    assert e.title == "Citation errors in science: A review?" and e.venue == "Journal of Things"


def test_doi_split_across_lines_is_rejoined() -> None:
    entries = split_entries(
        ['[1] A. B, "Title here," X, 2020, doi: 10.1234/abc-', "def.ghi.", '[2] C. D, "Other," Y, 2021.']
    )
    assert parse_entry("r1", 1, entries[0][1]).doi == "10.1234/abc-def.ghi"


def test_split_unnumbered_apa_entries_without_blank_lines() -> None:
    lines = [
        "LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep",
        "learning. Nature, 521, 436.",
        "Smith, J. (2020). Another",
        "paper. Venue.",
    ]
    assert [t for _, t in split_entries(lines)] == [
        "LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep learning. Nature, 521, 436.",
        "Smith, J. (2020). Another paper. Venue.",
    ]


def test_extract_numeric_mapping_and_claims() -> None:
    md = (
        b"# Intro\n\nDeep learning changed vision [1]. Later work disagreed [2], [9].\n\n"
        b"# References\n\n"
        b'[1] Y. LeCun, Y. Bengio, and G. Hinton, "Deep learning," Nature, vol. 521, 2015, doi: 10.1038/nature14539.\n'
        b'[2] A. Smith, "Training things," Venue, 2020.\n'
        b'[3] B. Uncited, "Never cited," Venue, 2021.\n'
    )
    ex = extract(parse_document(md, "p.md"))
    assert ex.style == "numeric"
    assert [(c.marker, c.map_status, c.reference_ids) for c in ex.citations] == [
        ("[1]", "mapped", ["r1"]),
        ("[2]", "mapped", ["r2"]),
        ("[9]", "unmatched", []),
    ]
    assert ex.claims[0].text == "Deep learning changed vision."
    assert "Later work" in ex.claims[0].context
    assert ex.stats["references_uncited"] == 1 and ex.stats["references_with_doi"] == 1


def test_extract_author_year_ambiguous_and_suffix() -> None:
    md = (
        b"# Intro\n\nOne claim (Smith, 2020). Another claim (Smith, 2020a). Third claim (Lee, 2019).\n\n"
        b"# References\n\n"
        b"Smith, J. (2020a). First paper title. Venue.\n\n"
        b"Smith, J. (2020b). Second paper title. Venue.\n\n"
        b"Lee, K. (2019). Lee paper title. Venue.\n"
    )
    ex = extract(parse_document(md, "p.md"))
    assert ex.style == "author_year"
    statuses = [(c.author_key, c.year, c.map_status) for c in ex.citations]
    assert statuses == [
        ("smith", "2020", "ambiguous"),
        ("smith", "2020a", "mapped"),
        ("lee", "2019", "mapped"),
    ]
    assert ex.citations[0].candidates == ["r1", "r2"]
