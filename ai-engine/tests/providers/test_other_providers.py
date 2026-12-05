"""OpenAlex, PubMed, Semantic Scholar, Scopus, Google Scholar — fixture SINTETIS sesuai skema dokumentasi.
Verifikasi terhadap API asli ada di tests/live."""

from __future__ import annotations

import json

import httpx
import pytest

from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import SearchQuery
from app.academic_retrieval.providers.base_provider import (
    CapabilityNotSupportedError,
    ProviderCredentials,
    ProviderStatus,
)
from app.academic_retrieval.providers.google_scholar_provider import GoogleScholarProvider, browser_search_url
from app.academic_retrieval.providers.openalex_provider import OpenAlexProvider
from app.academic_retrieval.providers.pubmed_provider import PubMedProvider, build_term
from app.academic_retrieval.providers.scopus_provider import ScopusProvider, build_query
from app.academic_retrieval.providers.semantic_scholar_provider import SemanticScholarProvider
from app.core.errors import ErrorCode

from .helpers import Recorder, json_response, no_sleep

# ---------------- OpenAlex ----------------
OA_WORK = {
    "id": "https://openalex.org/W1",
    "doi": "https://doi.org/10.1038/nature14539",
    "display_name": "Deep learning",
    "publication_year": 2015,
    "authorships": [{"author": {"display_name": "Yann LeCun", "orcid": None}}],
    "primary_location": {"source": {"display_name": "Nature", "issn": ["0028-0836"]}},
    "type": "article",
    "open_access": {"is_oa": False, "oa_url": None},
    "cited_by_count": 50000,
    "abstract_inverted_index": {"Deep": [0], "learning": [1]},
    "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/26017442"},
}


async def test_openalex_requires_key() -> None:
    p = OpenAlexProvider(sleep=no_sleep)
    assert p.last_status is ProviderStatus.NOT_CONFIGURED
    with pytest.raises(ProviderError) as ei:
        await p.search(SearchQuery(keywords="x"))
    assert ei.value.status is ProviderStatus.NOT_CONFIGURED


async def test_openalex_author_two_step_and_normalize() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/authors":
            return json_response(
                {"results": [{"id": "https://openalex.org/A9", "display_name": "Yann LeCun"}]}
            )
        return json_response({"meta": {"count": 1, "next_cursor": None}, "results": [OA_WORK]})

    rec = Recorder(handler)
    p = OpenAlexProvider(transport=rec.transport, sleep=no_sleep)
    p.set_credentials(ProviderCredentials(api_key="k"))
    res = await p.search(SearchQuery(keywords="deep learning", author="LeCun", year_from=2015, year_to=2015))
    works_params = rec.requests[-1].url.params
    assert "authorships.author.id:A9" in works_params["filter"]
    assert "publication_year:2015-2015" in works_params["filter"]
    assert any("A9" in w for w in res.warnings)
    pub = res.items[0]
    assert pub.identifiers.doi == "10.1038/nature14539" and pub.identifiers.pmid == "26017442"
    assert (
        pub.abstract == "Deep learning" and pub.citation_count and pub.citation_count.provider == "openalex"
    )


async def test_openalex_doi_batch_filter() -> None:
    rec = Recorder(lambda _: json_response({"meta": {"count": 1}, "results": [OA_WORK]}))
    p = OpenAlexProvider(transport=rec.transport, sleep=no_sleep)
    p.set_credentials(ProviderCredentials(api_key="k"))
    out = await p.get_by_doi(["10.1038/nature14539", "10.1234/missing"])
    assert rec.requests[0].url.params["filter"] == "doi:10.1038/nature14539|10.1234/missing"
    assert out["10.1038/nature14539"] is not None and out["10.1234/missing"] is None


# ---------------- PubMed ----------------
EFETCH_XML = b"""<?xml version="1.0"?>
<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>123</PMID><Article>
<Journal><ISSN>1234-5678</ISSN><JournalIssue><PubDate><Year>2021</Year></PubDate></JournalIssue>
<Title>Journal of Tests</Title></Journal>
<ArticleTitle>Citation <i>accuracy</i> in medicine</ArticleTitle>
<Abstract><AbstractText Label="BACKGROUND">Errors are common.</AbstractText><AbstractText>More text.</AbstractText></Abstract>
<AuthorList><Author><LastName>Doe</LastName><ForeName>Jane</ForeName></Author></AuthorList>
<Language>eng</Language><PublicationTypeList><PublicationType>Journal Article</PublicationType></PublicationTypeList>
</Article></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.1234/ABC</ArticleId>
<ArticleId IdType="pmc">PMC999</ArticleId></ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>"""


def test_pubmed_term_builder() -> None:
    term = build_term(
        SearchQuery(keywords="citation error", title="accuracy", author="Doe J", year_from=2020, year_to=2022)
    )
    assert term == 'citation AND error AND "accuracy"[ti] AND "Doe J"[au] AND 2020:2022[dp]'


async def test_pubmed_search_esearch_then_efetch() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("esearch.fcgi"):
            return json_response({"esearchresult": {"count": "1", "idlist": ["123"]}})
        return httpx.Response(200, content=EFETCH_XML, headers={"content-type": "text/xml"})

    rec = Recorder(handler)
    p = PubMedProvider(transport=rec.transport, sleep=no_sleep)
    p.set_credentials(ProviderCredentials(contact_email="me@example.org"))
    res = await p.search(SearchQuery(keywords="citation"))
    assert rec.requests[0].url.params["tool"] == "CiteNalar"
    assert rec.requests[0].url.params["email"] == "me@example.org"
    pub = res.items[0]
    assert pub.title == "Citation accuracy in medicine"
    assert pub.abstract == "BACKGROUND: Errors are common. More text."
    assert pub.identifiers.doi == "10.1234/abc" and pub.identifiers.pmcid == "PMC999"
    assert pub.is_open_access is None  # ada di PMC ≠ OA subset
    assert pub.citation_count is None


def test_pubmed_rejects_xml_entities() -> None:
    evil = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]><PubmedArticleSet>&e;</PubmedArticleSet>'
    from defusedxml import ElementTree as DET
    from defusedxml.common import EntitiesForbidden

    with pytest.raises(EntitiesForbidden):
        DET.fromstring(evil)


# ---------------- Semantic Scholar ----------------
S2_PAPER = {
    "paperId": "abc",
    "title": "Deep learning",
    "authors": [{"name": "Yann LeCun"}],
    "year": 2015,
    "venue": "Nature",
    "externalIds": {"DOI": "10.1038/nature14539", "PubMed": "26017442"},
    "abstract": None,
    "citationCount": 40000,
    "isOpenAccess": False,
    "openAccessPdf": None,
    "publicationTypes": ["JournalArticle"],
    "url": "https://www.semanticscholar.org/paper/abc",
}


async def test_s2_batch_doi_and_key_header() -> None:
    rec = Recorder(lambda _: json_response([S2_PAPER, None]))
    p = SemanticScholarProvider(transport=rec.transport, sleep=no_sleep)
    p.set_credentials(ProviderCredentials(api_key="s2key"))
    out = await p.get_by_doi(["10.1038/nature14539", "10.1234/none"])
    req = rec.requests[0]
    assert req.method == "POST" and req.headers["x-api-key"] == "s2key"
    assert json.loads(req.content)["ids"] == ["DOI:10.1038/nature14539", "DOI:10.1234/none"]
    assert out["10.1038/nature14539"] is not None and out["10.1234/none"] is None


async def test_s2_author_warning() -> None:
    rec = Recorder(lambda _: json_response({"total": 1, "data": [S2_PAPER]}))
    p = SemanticScholarProvider(transport=rec.transport, sleep=no_sleep)
    res = await p.search(SearchQuery(keywords="deep", author="LeCun", year_from=2015))
    assert rec.requests[0].url.params["year"] == "2015-"
    assert any("filter penulis" in w for w in res.warnings)


# ---------------- Scopus ----------------
def test_scopus_query_builder_escapes() -> None:
    q = build_query(SearchQuery(keywords='llm (citation) "x"', author="Smith", year_from=2020, year_to=2024))
    # Kurung = pengelompokan boolean, "x" = frasa; karakter khusus Scopus tidak pernah lolos mentah.
    assert q == (
        'TITLE-ABS-KEY(llm) AND TITLE-ABS-KEY(citation) AND TITLE-ABS-KEY("x") '
        "AND AUTH(Smith) AND PUBYEAR > 2019 AND PUBYEAR < 2025"
    )
    q2 = build_query(SearchQuery(keywords="a{b} OR c\\d", title='T "q"'))
    assert "{" not in q2 and "\\" not in q2


async def test_scopus_403_is_subscription_required() -> None:
    rec = Recorder(lambda _: json_response({"service-error": {"status": {"statusText": "Forbidden"}}}, 403))
    p = ScopusProvider(transport=rec.transport, sleep=no_sleep)
    p.set_credentials(ProviderCredentials(api_key="k", insttoken="t"))
    with pytest.raises(ProviderError) as ei:
        await p.search(SearchQuery(keywords="x"))
    assert ei.value.status is ProviderStatus.SUBSCRIPTION_REQUIRED
    assert ei.value.code is ErrorCode.PROVIDER_SUBSCRIPTION_REQUIRED
    assert rec.requests[0].headers["X-ELS-Insttoken"] == "t"
    assert p.last_status is ProviderStatus.SUBSCRIPTION_REQUIRED


async def test_scopus_empty_result_entry() -> None:
    body = {
        "search-results": {
            "opensearch:totalResults": "0",
            "entry": [{"@_fa": "true", "error": "Result set was empty"}],
        }
    }
    rec = Recorder(lambda _: json_response(body))
    p = ScopusProvider(transport=rec.transport, sleep=no_sleep)
    p.set_credentials(ProviderCredentials(api_key="k"))
    res = await p.search(SearchQuery(keywords="zzz"))
    assert res.items == [] and res.total == 0


def test_scopus_normalize() -> None:
    e = {
        "dc:title": "T",
        "dc:creator": "Smith J.",
        "prism:publicationName": "J",
        "prism:coverDate": "2020-05-01",
        "prism:doi": "10.1234/X",
        "eid": "2-s2.0-1",
        "citedby-count": "12",
        "openaccessFlag": "false",
    }
    pub = ScopusProvider.normalize(e)
    assert pub.year == 2020 and pub.identifiers.scopus_eid == "2-s2.0-1"
    assert pub.citation_count and pub.citation_count.count == 12 and pub.is_open_access is False


# ---------------- Google Scholar ----------------
async def test_gscholar_is_manual_only() -> None:
    p = GoogleScholarProvider()
    assert p.last_status is ProviderStatus.MANUAL_IMPORT_ONLY
    with pytest.raises(CapabilityNotSupportedError):
        await p.search(SearchQuery(keywords="x"))
    url = browser_search_url(SearchQuery(keywords="citation hallucination", year_from=2023))
    assert url.startswith("https://scholar.google.com/scholar?") and "as_ylo=2023" in url


async def test_s2_429_with_key_hints_at_key_problem() -> None:
    from app.academic_retrieval.errors import ProviderError
    from app.academic_retrieval.http_client import RetryPolicy
    from app.academic_retrieval.providers.base_provider import ProviderCredentials
    from app.academic_retrieval.providers.semantic_scholar_provider import SemanticScholarProvider

    body = {
        "message": "Too Many Requests. Please wait and try again or apply for a key for higher rate limits."
    }
    rec = Recorder(lambda _: json_response(body, 429))
    p = SemanticScholarProvider(transport=rec.transport, retry=RetryPolicy(max_retries=0), sleep=no_sleep)
    p.set_credentials(ProviderCredentials(api_key="K"))
    with pytest.raises(ProviderError) as ei:
        await p.test_connection()
    assert "key" in ei.value.message.lower() and ei.value.http_status == 429
    await p.aclose()
