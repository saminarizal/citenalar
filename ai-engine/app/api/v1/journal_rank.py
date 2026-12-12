"""Peringkat jurnal: kuartil Scopus (CiteScore, Scopus API) dan akreditasi SINTA (lihat app.journal_rank).

- GET /v1/journal-rank/status — apakah kunci Scopus/OpenAlex tersedia, ukuran cache.
- POST /v1/journal-rank/lookup — peringkat untuk daftar jurnal (ISSN); SINTA dicek bila `sinta`.
- DELETE /v1/journal-rank/cache — kosongkan cache (Scopus, negara, SINTA).
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import __version__
from app.core.errors import ErrorCode, error_response
from app.journal_rank import (
    CountryClient,
    JournalQuery,
    JournalRankOut,
    ScopusRankClient,
    SintaClient,
    rank_journals,
)

router = APIRouter(prefix="/v1/journal-rank", tags=["journal-rank"])
MAX_QUERIES = 200


def _stores(request: Request) -> tuple[ScopusRankClient, CountryClient, SintaClient]:
    st = request.app.state
    if getattr(st, "journal_rank", None) is None:
        root = st.settings.data_dir / "journal-rank"
        ua = f"CiteNalar/{__version__} (+https://citenalar.pages.dev)"
        reg = st.providers
        st.journal_rank = (
            ScopusRankClient(root, reg.get("scopus")),
            CountryClient(root, reg.get("openalex")),
            SintaClient(root, ua),
        )
    stores: tuple[ScopusRankClient, CountryClient, SintaClient] = st.journal_rank
    return stores


@router.get("/status", response_model=None)
async def status(request: Request) -> dict[str, Any]:
    scopus, countries, sinta = _stores(request)
    return {
        "scopus": {"configured": scopus.configured(), "cached": scopus.cache.size()},
        "openalex": {
            "configured": countries.provider is not None and bool(countries.provider.credentials.api_key)
        },
        "sinta": {"cached": sinta.cache_size()},
    }


class LookupIn(BaseModel):
    journals: list[JournalQuery] = Field(default_factory=list)
    sinta: bool = True


@router.post("/lookup", response_model=None)
async def lookup(body: LookupIn, request: Request) -> JSONResponse | dict[str, Any]:
    if len(body.journals) > MAX_QUERIES:
        return error_response(
            400, ErrorCode.VALIDATION_ERROR, f"Paling banyak {MAX_QUERIES} jurnal per permintaan."
        )
    scopus, countries, sinta = _stores(request)
    out: list[JournalRankOut] = await rank_journals(
        body.journals, scopus, countries, sinta, check_sinta=body.sinta
    )
    return {"results": [r.model_dump() for r in out], "scopus_configured": scopus.configured()}


@router.delete("/cache", response_model=None)
async def clear_cache(request: Request) -> dict[str, Any]:
    scopus, countries, sinta = _stores(request)

    def clear_all() -> None:
        scopus.cache.clear()
        countries.cache.clear()
        sinta.clear()

    await asyncio.to_thread(clear_all)
    return {"cleared": True}
