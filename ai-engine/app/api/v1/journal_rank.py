"""Peringkat jurnal: kuartil SJR (SCImago, diimpor pengguna) dan akreditasi SINTA (lihat app.journal_rank).

- GET /v1/journal-rank/status — data SJR yang terpasang dan ukuran cache SINTA.
- POST /v1/journal-rank/sjr — impor CSV SCImago (`content_base64` + `filename`); DELETE menghapusnya.
- POST /v1/journal-rank/lookup — peringkat untuk daftar jurnal (ISSN/nama venue); SINTA dicek bila `sinta`.
- DELETE /v1/journal-rank/sinta-cache — kosongkan cache SINTA.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import __version__
from app.core.errors import ErrorCode, error_response
from app.journal_rank import (
    JournalQuery,
    JournalRankOut,
    SintaClient,
    SjrImportError,
    SjrIndex,
    rank_journals,
)

router = APIRouter(prefix="/v1/journal-rank", tags=["journal-rank"])
MAX_QUERIES = 200
MAX_CSV_BYTES = 64 * 1024 * 1024


def _stores(request: Request) -> tuple[SjrIndex, SintaClient]:
    st = request.app.state
    if getattr(st, "journal_rank", None) is None:
        root = st.settings.data_dir / "journal-rank"
        ua = f"CiteNalar/{__version__} (+https://citenalar.pages.dev)"
        st.journal_rank = (SjrIndex(root), SintaClient(root, ua))
    stores: tuple[SjrIndex, SintaClient] = st.journal_rank
    return stores


@router.get("/status", response_model=None)
async def status(request: Request) -> dict[str, Any]:
    sjr, sinta = _stores(request)
    info = await asyncio.to_thread(sjr.info)
    return {"sjr": info.model_dump(), "sinta": {"cached": sinta.cache_size()}}


class SjrUpload(BaseModel):
    filename: str
    content_base64: str


@router.post("/sjr", response_model=None)
async def import_sjr(body: SjrUpload, request: Request) -> JSONResponse | dict[str, Any]:
    sjr, _ = _stores(request)
    try:
        data = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        return error_response(400, ErrorCode.VALIDATION_ERROR, "Isi berkas bukan base64 yang valid.")
    if len(data) > MAX_CSV_BYTES:
        return error_response(400, ErrorCode.VALIDATION_ERROR, "Berkas terlalu besar (maks. 64 MB).")
    try:
        info = await asyncio.to_thread(sjr.import_csv, data, body.filename)
    except SjrImportError as exc:
        return error_response(400, ErrorCode.VALIDATION_ERROR, str(exc))
    return info.model_dump()


@router.delete("/sjr", response_model=None)
async def delete_sjr(request: Request) -> dict[str, Any]:
    sjr, _ = _stores(request)
    await asyncio.to_thread(sjr.delete)
    return {"deleted": True}


class LookupIn(BaseModel):
    journals: list[JournalQuery] = Field(default_factory=list)
    sinta: bool = True


@router.post("/lookup", response_model=None)
async def lookup(body: LookupIn, request: Request) -> JSONResponse | dict[str, Any]:
    if len(body.journals) > MAX_QUERIES:
        return error_response(
            400, ErrorCode.VALIDATION_ERROR, f"Paling banyak {MAX_QUERIES} jurnal per permintaan."
        )
    sjr, sinta = _stores(request)
    out: list[JournalRankOut] = await rank_journals(body.journals, sjr, sinta, check_sinta=body.sinta)
    return {"results": [r.model_dump() for r in out], "sjr": sjr.info().model_dump()}


@router.delete("/sinta-cache", response_model=None)
async def clear_sinta(request: Request) -> dict[str, Any]:
    _, sinta = _stores(request)
    await asyncio.to_thread(sinta.clear)
    return {"cleared": True}
