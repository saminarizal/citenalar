"""PubMed via NCBI E-utilities (https://eutils.ncbi.nlm.nih.gov/entrez/eutils/).

Batas resmi: 3 rps per IP tanpa key; 10 rps dengan API key. Parameter `tool` & `email` dikirim
sesuai pedoman NCBI. Detail record diambil lewat efetch XML (diparse dengan defusedxml).
PubMed tidak menyediakan citation count.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any, ClassVar
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as DET

from app.academic_retrieval.metadata_normalizer import (
    Author,
    Identifiers,
    ProviderSearchResult,
    Publication,
    SearchQuery,
    normalize_doi,
    utcnow_iso,
    year_from_text,
)
from app.academic_retrieval.providers._http_base import HttpProvider
from app.academic_retrieval.providers.base_provider import (
    ConnectionResult,
    ProviderInfo,
    ProviderStatus,
)
from app.academic_retrieval.providers.base_provider import (
    ProviderCapability as C,
)
from app.academic_retrieval.rate_limiter import RatePolicy

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
FETCH_BATCH = 200
MAX_RETMAX = 1000


def _q(term: str) -> str:
    return '"' + term.replace('"', " ").strip() + '"'


def build_term(query: SearchQuery) -> str:
    parts: list[str] = []
    if query.doi:
        d = normalize_doi(query.doi) or query.doi
        parts.append(f"{_q(d)}[aid]")
    if query.keywords:
        parts.append(f"({query.keywords})")
    if query.title:
        parts.append(f"{_q(query.title)}[ti]")
    if query.author:
        parts.append(f"{_q(query.author)}[au]")
    if query.year_from or query.year_to:
        parts.append(f"{query.year_from or 1800}:{query.year_to or 3000}[dp]")
    return " AND ".join(parts)


class PubMedProvider(HttpProvider):
    info = ProviderInfo(
        id="pubmed",
        display_name="PubMed",
        reference_category="A",
        access_mode="api",
        capabilities=frozenset(
            {
                C.SEARCH,
                C.BY_DOI,
                C.BY_TITLE,
                C.BY_AUTHOR,
                C.KEYWORDS,
                C.YEAR_FILTER,
                C.METADATA,
                C.ABSTRACT,
                C.RELATED,
                C.FULLTEXT_AVAILABILITY,
                C.TEST_CONNECTION,
            }
        ),
        requires_api_key=False,
        homepage="https://www.ncbi.nlm.nih.gov/books/NBK25497/",
        key_signup_url="https://www.ncbi.nlm.nih.gov/account/settings/",
        notes=["Cakupan biomedis.", "API key opsional menaikkan batas 3 → 10 rps."],
    )
    rate_policies: ClassVar[Mapping[str, RatePolicy]] = {"default": RatePolicy(2.5, 1)}

    def policies(self) -> Mapping[str, RatePolicy]:
        return {"default": RatePolicy(2.5, 1), "keyed": RatePolicy(8, 2)}

    @property
    def _endpoint(self) -> str:
        return "keyed" if self.credentials.api_key else "default"

    def _params(self, extra: Mapping[str, Any]) -> dict[str, Any]:
        p: dict[str, Any] = {"tool": "CiteNalar", **extra}
        if self.credentials.contact_email:
            p["email"] = self.credentials.contact_email
        if self.credentials.api_key:
            p["api_key"] = self.credentials.api_key
        return p

    async def _call(self, util: str, params: Mapping[str, Any]) -> Any:
        async def call() -> Any:
            resp = await self.http.request(
                "GET", f"{BASE}/{util}", params=self._params(params), endpoint_class=self._endpoint
            )
            assert resp is not None
            return resp

        return await self.guarded(call)

    async def _esearch(self, term: str, retmax: int) -> tuple[list[str], int]:
        resp = await self._call(
            "esearch.fcgi",
            {"db": "pubmed", "term": term, "retmax": retmax, "retmode": "json", "sort": "relevance"},
        )
        data = resp.json().get("esearchresult", {})
        return list(data.get("idlist") or []), int(data.get("count") or 0)

    async def _efetch(self, pmids: list[str]) -> list[Publication]:
        out: list[Publication] = []
        for i in range(0, len(pmids), FETCH_BATCH):
            chunk = pmids[i : i + FETCH_BATCH]
            resp = await self._call("efetch.fcgi", {"db": "pubmed", "id": ",".join(chunk), "retmode": "xml"})
            root = DET.fromstring(resp.content)
            out.extend(self.parse_article(a) for a in root.findall("PubmedArticle"))
        return out

    async def search(self, query: SearchQuery) -> ProviderSearchResult:
        term = build_term(query)
        retmax = min(query.max_results, MAX_RETMAX)
        ids, total = await self._esearch(term, retmax)
        items = await self._efetch(ids)
        warnings = (
            [] if query.max_results <= MAX_RETMAX else [f"PubMed dibatasi {MAX_RETMAX} hasil per pencarian."]
        )
        return ProviderSearchResult(
            provider=self.id, items=items, total=total, warnings=warnings, translated_query={"term": term}
        )

    async def get_by_doi(self, dois: list[str]) -> dict[str, Publication | None]:
        out: dict[str, Publication | None] = {}
        for raw in dois:
            d = normalize_doi(raw)
            if d is None:
                out[raw] = None
                continue
            ids, _ = await self._esearch(f"{_q(d)}[aid]", 2)
            pubs = await self._efetch(ids) if ids else []
            out[d] = next((p for p in pubs if p.identifiers.doi == d), None)
        return out

    async def test_connection(self) -> ConnectionResult:
        t0 = time.perf_counter()
        resp = await self._call("einfo.fcgi", {"db": "pubmed", "retmode": "json"})
        info = resp.json().get("einforesult", {}).get("dbinfo", [{}])
        count = info[0].get("count") if isinstance(info, list) and info else None
        self.last_status = ProviderStatus.CONNECTED
        level = "api_key (10 rps)" if self.credentials.api_key else "tanpa key (3 rps)"
        return ConnectionResult(
            ProviderStatus.CONNECTED,
            self.elapsed_ms(t0),
            f"Terhubung ke PubMed ({level}).",
            quota={"pubmed_records": count},
            access_level=level,
        )

    @staticmethod
    def _text(el: Element | None) -> str | None:
        if el is None:
            return None
        t = "".join(el.itertext()).strip()
        return t or None

    @classmethod
    def parse_article(cls, art: Element) -> Publication:
        cit = art.find("MedlineCitation")
        article = cit.find("Article") if cit is not None else None
        pmid = cls._text(cit.find("PMID")) if cit is not None else None
        ids: dict[str, str] = {}
        for aid in art.findall("PubmedData/ArticleIdList/ArticleId"):
            if aid.text:
                ids[aid.get("IdType", "")] = aid.text.strip()
        title = cls._text(article.find("ArticleTitle")) if article is not None else None
        abstract_parts = []
        if article is not None:
            for at in article.findall("Abstract/AbstractText"):
                txt = cls._text(at)
                if txt:
                    label = at.get("Label")
                    abstract_parts.append(f"{label}: {txt}" if label else txt)
        authors = []
        if article is not None:
            for au in article.findall("AuthorList/Author"):
                last, fore = cls._text(au.find("LastName")), cls._text(au.find("ForeName"))
                coll = cls._text(au.find("CollectiveName"))
                name = " ".join(x for x in [fore, last] if x) or coll
                if name:
                    authors.append(Author(name=name, given=fore, family=last))
        journal = article.find("Journal") if article is not None else None
        venue = cls._text(journal.find("Title")) if journal is not None else None
        year = None
        if journal is not None:
            year = year_from_text(cls._text(journal.find("JournalIssue/PubDate/Year"))) or year_from_text(
                cls._text(journal.find("JournalIssue/PubDate/MedlineDate"))
            )
        issn = [i.text.strip() for i in (journal.findall("ISSN") if journal is not None else []) if i.text]
        pmcid = ids.get("pmc")
        lang = cls._text(article.find("Language")) if article is not None else None
        doc_types = [
            cls._text(t)
            for t in (article.findall("PublicationTypeList/PublicationType") if article is not None else [])
        ]
        return Publication(
            provider="pubmed",
            provider_record_id=pmid,
            title=title,
            authors=authors,
            year=year,
            venue=venue,
            issn=issn,
            document_type=doc_types[0] if doc_types else None,
            language=lang,
            abstract=" ".join(abstract_parts) or None,
            identifiers=Identifiers(doi=normalize_doi(ids.get("doi")), pmid=pmid, pmcid=pmcid),
            # Ada di PMC belum tentu termasuk OA subset; status OA dicek saat full-text diambil (Phase 4).
            is_open_access=None,
            oa_url=f"https://www.ncbi.nlm.nih.gov/pmc/articles/{pmcid}/" if pmcid else None,
            access_note="Tersedia di PubMed Central; lisensi full-text belum dicek." if pmcid else None,
            citation_count=None,
            source_url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None,
            retrieved_at=utcnow_iso(),
        )
