"""Crossref — fixture berasal dari respons API asli (direkam 2026-12-05)."""

from __future__ import annotations

import httpx

from app.academic_retrieval.metadata_normalizer import SearchQuery
from app.academic_retrieval.providers.base_provider import ProviderCredentials, ProviderStatus
from app.academic_retrieval.providers.crossref_provider import CrossrefProvider

from .helpers import Recorder, json_response, load_fixture, no_sleep


def test_normalize_real_record() -> None:
    msg = load_fixture("crossref", "doi_nature14539.json")["message"]
    pub = CrossrefProvider.normalize(msg)
    assert pub.title == "Deep learning"
    assert pub.year == 2015
    assert pub.venue == "Nature"
    assert pub.identifiers.doi == "10.1038/nature14539"
    assert [a.family for a in pub.authors] == ["LeCun", "Bengio", "Hinton"]
    assert pub.citation_count is not None and pub.citation_count.provider == "crossref"


def _provider(handler: object, email: str | None = "dev@example.org") -> tuple[CrossrefProvider, Recorder]:
    rec = Recorder(handler)  # type: ignore[arg-type]
    p = CrossrefProvider(transport=rec.transport, sleep=no_sleep)
    p.set_credentials(ProviderCredentials(contact_email=email))
    return p, rec


async def test_search_sends_score_sort_and_mailto() -> None:
    data = load_fixture("crossref", "query_bibliographic.json")

    def handler(_: httpx.Request) -> httpx.Response:
        return json_response(data)

    p, rec = _provider(handler)
    res = await p.search(
        SearchQuery(title="Deep learning", author="Hinton", year_from=2015, year_to=2015, max_results=3)
    )
    params = rec.requests[0].url.params
    # Regresi: tanpa sort=score, cursor paging Crossref mengembalikan urutan non-relevan.
    assert params["sort"] == "score" and params["order"] == "desc"
    assert params["mailto"] == "dev@example.org"
    assert params["query.author"] == "Hinton"
    assert params["filter"] == "from-pub-date:2015,until-pub-date:2015"
    assert "language" not in params["select"]  # 'language' bukan select yang valid
    assert res.items[0].identifiers.doi == "10.1038/nature14539"
    assert p.last_status is ProviderStatus.CONNECTED


async def test_public_pool_without_email() -> None:
    p, rec = _provider(lambda _: json_response({"message": {"items": [], "total-results": 0}}), email=None)
    await p.search(SearchQuery(keywords="x", max_results=1))
    assert "mailto" not in rec.requests[0].url.params


async def test_doi_lookup_404_is_none_not_fabricated() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if "nature14539" in req.url.path:
            return json_response(load_fixture("crossref", "doi_nature14539.json"))
        return httpx.Response(404, text="Resource not found.")

    p, _ = _provider(handler)
    out = await p.get_by_doi(["https://doi.org/10.1038/NATURE14539", "10.9999/nope", "garbage"])
    assert out["10.1038/nature14539"] is not None
    assert out["10.9999/nope"] is None
    assert out["garbage"] is None
