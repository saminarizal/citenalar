"""Profil penulis dari OpenAlex dan Semantic Scholar (menu Profil penulis).

Prinsip: nama sama ≠ orang sama. Engine hanya mengembalikan KANDIDAT per sumber apa adanya;
penggabungan dilakukan pengguna di desktop (otomatis hanya bila ORCID sama). Indikator (karya,
sitasi, h-index) selalu per sumber dan tidak pernah dijumlahkan.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from app.academic_retrieval.metadata_normalizer import Publication, utcnow_iso
from app.academic_retrieval.providers.openalex_provider import SELECT as OA_SELECT
from app.academic_retrieval.providers.openalex_provider import OpenAlexProvider
from app.academic_retrieval.providers.semantic_scholar_provider import FIELDS as S2_FIELDS
from app.academic_retrieval.providers.semantic_scholar_provider import SemanticScholarProvider

ORCID_RE = re.compile(r"^(?:https?://orcid\.org/)?(\d{4}-\d{4}-\d{4}-\d{3}[\dX])$", re.IGNORECASE)
AUTHOR_PROVIDERS = ("openalex", "s2")


class YearCount(BaseModel):
    year: int
    works: int | None = None
    citations: int | None = None


class AuthorCandidate(BaseModel):
    provider: str
    author_id: str
    name: str
    orcid: str | None = None
    affiliations: list[str] = Field(default_factory=list)
    works_count: int | None = None
    cited_by_count: int | None = None
    h_index: int | None = None
    i10_index: int | None = None
    topics: list[str] = Field(default_factory=list)
    counts_by_year: list[YearCount] = Field(default_factory=list)
    profile_url: str | None = None
    retrieved_at: str = Field(default_factory=utcnow_iso)


class AuthorWorks(BaseModel):
    provider: str
    author_id: str
    items: list[Publication]
    total: int | None = None
    truncated: bool = False


def parse_orcid(text: str) -> str | None:
    m = ORCID_RE.match(text.strip())
    return m.group(1).upper() if m else None


def _orcid_tail(url: str | None) -> str | None:
    return parse_orcid(url) if url else None


# ---------------- OpenAlex ----------------
OA_AUTHOR_SELECT = (
    "id,display_name,orcid,works_count,cited_by_count,summary_stats,"
    "last_known_institutions,topics,counts_by_year"
)


def oa_candidate(a: dict[str, Any]) -> AuthorCandidate:
    aid = (a.get("id") or "").rsplit("/", 1)[-1]
    stats = a.get("summary_stats") or {}
    return AuthorCandidate(
        provider="openalex",
        author_id=aid,
        name=a.get("display_name") or aid,
        orcid=_orcid_tail(a.get("orcid")),
        affiliations=[
            i.get("display_name") for i in (a.get("last_known_institutions") or []) if i.get("display_name")
        ],
        works_count=a.get("works_count"),
        cited_by_count=a.get("cited_by_count"),
        h_index=stats.get("h_index"),
        i10_index=stats.get("i10_index"),
        topics=[t.get("display_name") for t in (a.get("topics") or [])[:5] if t.get("display_name")],
        counts_by_year=sorted(
            (
                YearCount(year=c["year"], works=c.get("works_count"), citations=c.get("cited_by_count"))
                for c in (a.get("counts_by_year") or [])
                if isinstance(c.get("year"), int)
            ),
            key=lambda y: y.year,
        ),
        profile_url=f"https://openalex.org/{aid}" if aid else None,
    )


async def oa_search_authors(p: OpenAlexProvider, query: str, limit: int) -> list[AuthorCandidate]:
    orcid = parse_orcid(query)
    params: dict[str, Any] = {"per_page": limit, "select": OA_AUTHOR_SELECT}
    if orcid:
        params["filter"] = f"orcid:https://orcid.org/{orcid}"
    else:
        params["search"] = query
    data = await p._get("/authors", p._params(params), "search")
    return [oa_candidate(a) for a in data.get("results") or []]


async def oa_author_works(p: OpenAlexProvider, author_id: str, limit: int) -> AuthorWorks:
    items: list[Publication] = []
    total: int | None = None
    cursor: str | None = "*"
    while len(items) < limit:
        per_page = min(100, limit - len(items))
        data = await p._get(
            "/works",
            p._params(
                {
                    "filter": f"authorships.author.id:{author_id}",
                    "sort": "cited_by_count:desc",
                    "per_page": per_page,
                    "cursor": cursor,
                    "select": OA_SELECT,
                }
            ),
        )
        meta = data.get("meta") or {}
        total = meta.get("count", total)
        batch = data.get("results") or []
        items.extend(OpenAlexProvider.normalize(w) for w in batch)
        cursor = meta.get("next_cursor")
        if not batch or not cursor:
            break
    return AuthorWorks(
        provider="openalex",
        author_id=author_id,
        items=items[:limit],
        total=total,
        truncated=total is not None and total > len(items[:limit]),
    )


# ---------------- Semantic Scholar ----------------
S2_AUTHOR_FIELDS = "name,affiliations,paperCount,citationCount,hIndex,externalIds,url"


def s2_candidate(a: dict[str, Any]) -> AuthorCandidate:
    ext = a.get("externalIds") or {}
    orcid = ext.get("ORCID")
    return AuthorCandidate(
        provider="s2",
        author_id=str(a.get("authorId") or ""),
        name=a.get("name") or "",
        orcid=parse_orcid(orcid) if isinstance(orcid, str) else None,
        affiliations=[x for x in (a.get("affiliations") or []) if isinstance(x, str)],
        works_count=a.get("paperCount"),
        cited_by_count=a.get("citationCount"),
        h_index=a.get("hIndex"),
        profile_url=a.get("url"),
    )


async def s2_search_authors(p: SemanticScholarProvider, query: str, limit: int) -> list[AuthorCandidate]:
    data = await p._req("GET", "/author/search", {"query": query, "fields": S2_AUTHOR_FIELDS, "limit": limit})
    return [s2_candidate(a) for a in (data or {}).get("data") or []]


async def s2_author_works(p: SemanticScholarProvider, author_id: str, limit: int) -> AuthorWorks:
    items: list[Publication] = []
    offset = 0
    while len(items) < limit:
        page = min(100, limit - len(items))
        data = await p._req(
            "GET", f"/author/{author_id}/papers", {"fields": S2_FIELDS, "limit": page, "offset": offset}
        )
        batch = (data or {}).get("data") or []
        items.extend(SemanticScholarProvider.normalize(x) for x in batch)
        nxt = (data or {}).get("next")
        if not batch or nxt is None:
            break
        offset = int(nxt)
    items.sort(key=lambda x: -(x.citation_count.count if x.citation_count else -1))
    return AuthorWorks(
        provider="s2", author_id=author_id, items=items[:limit], total=None, truncated=len(items) >= limit
    )
