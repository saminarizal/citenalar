"""Zotero (Web API v3). Key dikirim di body tiap permintaan oleh aplikasi desktop (dari OS secure storage);
engine tidak menyimpan atau mencatatnya.

- POST /v1/zotero/key — cek key: user ID, nama, izin baca/tulis.
- POST /v1/zotero/collections — daftar koleksi.
- POST /v1/zotero/import — item dari seluruh pustaka atau satu koleksi.
- POST /v1/zotero/export — buat item baru; yang sudah ada (DOI/judul sama) tidak dibuat lagi.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.core.errors import ErrorCode, error_response
from app.integrations.zotero import (
    Collection,
    ExportItem,
    ExportOutcome,
    ImportResult,
    KeyInfo,
    ZoteroClient,
    ZoteroError,
)

router = APIRouter(prefix="/v1/zotero", tags=["zotero"])


class KeyIn(BaseModel):
    api_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9]+$")


class CollectionsOut(BaseModel):
    user_id: int
    collections: list[Collection]


class ImportIn(KeyIn):
    collection_key: str | None = Field(default=None, max_length=16, pattern=r"^[A-Za-z0-9]+$")


class ExportIn(ImportIn):
    items: list[ExportItem] = Field(min_length=1, max_length=500)


class ExportOut(BaseModel):
    created: int
    existing: int
    failed: int
    outcomes: list[ExportOutcome]


def _client(request: Request, key: str) -> ZoteroClient:
    return ZoteroClient(key, transport=getattr(request.app.state, "zotero_transport", None))


def _err(exc: ZoteroError) -> JSONResponse:
    code = {
        403: ErrorCode.PROVIDER_AUTH_REQUIRED,
        404: ErrorCode.NOT_FOUND,
        429: ErrorCode.PROVIDER_RATE_LIMITED,
    }.get(exc.status, ErrorCode.PROVIDER_UNAVAILABLE)
    status = exc.status if exc.status in (403, 404, 429) else 502
    return error_response(status, code, exc.message)


async def _user(c: ZoteroClient, need_write: bool = False) -> KeyInfo:
    info = await c.key_info()
    if not info.can_read:
        raise ZoteroError(403, "Key Zotero ini tidak punya izin membaca pustaka pribadi.")
    if need_write and not info.can_write:
        raise ZoteroError(
            403,
            "Key Zotero ini hanya bisa membaca. Aktifkan 'Allow write access' di zotero.org/settings/keys.",
        )
    return info


@router.post("/key", response_model=None)
async def key(body: KeyIn, request: Request) -> KeyInfo | JSONResponse:
    try:
        async with _client(request, body.api_key) as c:
            return await c.key_info()
    except ZoteroError as exc:
        return _err(exc)


@router.post("/collections", response_model=None)
async def collections(body: KeyIn, request: Request) -> CollectionsOut | JSONResponse:
    try:
        async with _client(request, body.api_key) as c:
            info = await _user(c)
            return CollectionsOut(user_id=info.user_id, collections=await c.collections(info.user_id))
    except ZoteroError as exc:
        return _err(exc)


@router.post("/import", response_model=None)
async def import_items(body: ImportIn, request: Request) -> ImportResult | JSONResponse:
    try:
        async with _client(request, body.api_key) as c:
            info = await _user(c)
            return await c.import_items(info.user_id, body.collection_key)
    except ZoteroError as exc:
        return _err(exc)


@router.post("/export", response_model=None)
async def export_items(body: ExportIn, request: Request) -> ExportOut | JSONResponse:
    try:
        async with _client(request, body.api_key) as c:
            info = await _user(c, need_write=True)
            res = await c.export_items(info.user_id, body.items, body.collection_key)
    except ZoteroError as exc:
        return _err(exc)
    count: dict[str, Any] = {k: sum(o.outcome == k for o in res) for k in ("created", "exists", "failed")}
    return ExportOut(created=count["created"], existing=count["exists"], failed=count["failed"], outcomes=res)
