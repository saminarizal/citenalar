from __future__ import annotations

import json

from app.academic_retrieval.providers.external_import_provider import import_bibliographic

BIB = r"""
@article{lecun2015,
  title = {Deep {L}earning},
  author = {LeCun, Yann and Bengio, Yoshua and Hinton, Geoffrey},
  journal = {Nature},
  year = {2015},
  doi = {10.1038/nature14539}
}
@inproceedings{x2020, title={A conference paper}, author={Doe, Jane}, booktitle={Proc. X}, year={2020}}
"""

RIS = """TY  - JOUR
TI  - Deep learning
AU  - LeCun, Yann
AU  - Hinton, Geoffrey
PY  - 2015
JO  - Nature
DO  - 10.1038/nature14539
AB  - An abstract.
ER  -
"""

# Header ala ekspor Publish or Perish
POP_CSV = """Cites,Authors,Title,Year,Source,Publisher,ArticleURL,DOI,Abstract
80142,"Y LeCun, Y Bengio, G Hinton",Deep learning,2015,Nature,nature.com,https://www.nature.com/articles/nature14539,10.1038/nature14539,
,J Doe,,2020,X,,,,
"""

CSL = [
    {
        "id": "1",
        "type": "article-journal",
        "title": "Deep learning",
        "author": [{"family": "LeCun", "given": "Yann"}],
        "issued": {"date-parts": [[2015, 5]]},
        "container-title": "Nature",
        "DOI": "10.1038/nature14539",
    }
]


def test_bibtex() -> None:
    r = import_bibliographic(BIB, "bibtex", "gscholar")
    assert len(r.records) == 2
    p = r.records[0]
    assert p.title == "Deep Learning" and p.year == 2015 and p.venue == "Nature"
    assert p.identifiers.doi == "10.1038/nature14539"
    assert [a.family for a in p.authors] == ["LeCun", "Bengio", "Hinton"]
    assert p.provider == "import:gscholar"
    assert r.records[1].venue == "Proc. X"


def test_ris() -> None:
    r = import_bibliographic(RIS, "ris", "zotero")
    p = r.records[0]
    assert p.title == "Deep learning" and p.year == 2015 and p.venue == "Nature"
    assert len(p.authors) == 2 and p.abstract == "An abstract."


def test_pop_csv_keeps_citation_source_and_reports_bad_rows() -> None:
    r = import_bibliographic(POP_CSV, "csv", "pop")
    assert len(r.records) == 1
    p = r.records[0]
    assert p.citation_count and p.citation_count.count == 80142 and p.citation_count.provider == "gscholar"
    assert len(p.authors) == 3
    assert any("judul kosong" in e for e in r.errors)


def test_csv_without_title_column() -> None:
    r = import_bibliographic("a,b\n1,2\n", "csv", "other")
    assert r.records == [] and r.errors


def test_csl_json() -> None:
    r = import_bibliographic(json.dumps(CSL), "json", "mendeley")
    p = r.records[0]
    assert p.year == 2015 and p.authors[0].family == "LeCun"


def test_bad_json_reports_error() -> None:
    r = import_bibliographic("{not json", "json", "other")
    assert r.records == [] and r.errors


def test_bibtex_latex_accents() -> None:
    r = import_bibliographic(
        r"@article{a, title={Sch{\"o}n {Theory}}, author={M{\"u}ller, J{\"o}rg}, year={2019}}",
        "bibtex",
        "other",
    )
    assert r.records[0].title == "Schön Theory"
    assert r.records[0].authors[0].family == "Müller"
