"""Klien Zotero Web API v3 (https://www.zotero.org/support/dev/web_api/v3/basics).

- Key dikirim di header `Zotero-API-Key` per permintaan dan tidak pernah disimpan atau dicatat oleh engine.
- Impor: item tingkat atas (tanpa lampiran dan catatan) dari seluruh pustaka atau satu koleksi, dipetakan ke
  `Publication` (provider "zotero").
- Kirim: item baru dibuat per 50 (batas API); item yang DOI atau judulnya sudah ada di Zotero
  tidak dibuat lagi.
- Batas laju: `Backoff` dan `Retry-After` dihormati; permintaan dijalankan berurutan (≤ 4 sesuai anjuran).
"""

from __future__ import annotations

import asyncio
import re
import secrets
from collections.abc import Awaitable, Callable
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from app.academic_retrieval.metadata_normalizer import (
    Author,
    Identifiers,
    Publication,
    normalize_doi,
    normalize_title,
    year_from_text,
)

BASE = "https://api.zotero.org"
PAGE = 100
WRITE_BATCH = 50
MAX_WAIT_S = 30.0
_DOI_IN_EXTRA = re.compile(r"^\s*DOI:\s*(\S+)", re.IGNORECASE | re.MULTILINE)


class ZoteroError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class KeyInfo(BaseModel):
    user_id: int
    username: str | None = None
    can_read: bool
    can_write: bool


class Collection(BaseModel):
    key: str
    name: str
    parent: str | None = None
    num_items: int | None = None


class ImportResult(BaseModel):
    items: list[Publication]
    library_version: int | None = None
    skipped: int = 0  # catatan mandiri dan item tanpa judul


ExportType = Literal["journalArticle", "conferencePaper", "preprint", "book", "bookSection", "document"]


class ExportItem(BaseModel):
    title: str = Field(min_length=1, max_length=2000)
    authors: list[str] = Field(default_factory=list, max_length=500)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    abstract: str | None = None
    url: str | None = None
    document_type: str | None = None  # tipe dari provider (journal-article, proceedings-article, ...)


class ExportOutcome(BaseModel):
    index: int
    outcome: Literal["created", "exists", "failed"]
    key: str | None = None
    message: str | None = None


# --------------------------------------------------------------------------- pemetaan
_VENUE_FIELD: dict[str, str | None] = {
    "journalArticle": "publicationTitle",
    "conferencePaper": "proceedingsTitle",
    "preprint": "repository",
    "bookSection": "bookTitle",
    "document": "publisher",
    "book": None,
}
_HAS_DOI = {"journalArticle", "conferencePaper", "preprint"}


def zotero_type(document_type: str | None) -> ExportType:
    t = (document_type or "").lower().replace("_", "-")
    if any(k in t for k in ("proceedings", "conference")):
        return "conferencePaper"
    if any(k in t for k in ("preprint", "posted-content")):
        return "preprint"
    if "chapter" in t or t == "book-section":
        return "bookSection"
    if t in ("book", "monograph", "edited-book"):
        return "book"
    return "journalArticle"


def creator(name: str) -> dict[str, str]:
    """ "Santos, J." → last/first; "Jane Santos" → first/last; satu kata → name."""
    n = " ".join(name.split())
    if "," in n:
        last, first = (p.strip() for p in n.split(",", 1))
        return {"creatorType": "author", "lastName": last, "firstName": first}
    parts = n.rsplit(" ", 1)
    if len(parts) == 2:
        return {"creatorType": "author", "firstName": parts[0], "lastName": parts[1]}
    return {"creatorType": "author", "name": n}


def to_zotero(item: ExportItem, collection_key: str | None) -> dict[str, Any]:
    t = zotero_type(item.document_type)
    data: dict[str, Any] = {
        "itemType": t,
        "title": item.title,
        "creators": [creator(a) for a in item.authors if a.strip()],
        "tags": [{"tag": "CiteNalar"}],
        "collections": [collection_key] if collection_key else [],
        "relations": {},
    }
    if item.year:
        data["date"] = str(item.year)
    if item.abstract:
        data["abstractNote"] = item.abstract
    vf = _VENUE_FIELD[t]
    if vf and item.venue:
        data[vf] = item.venue
    doi = normalize_doi(item.doi)
    if doi:
        if t in _HAS_DOI:
            data["DOI"] = doi
        else:
            data["extra"] = f"DOI: {doi}"
    if item.url:
        data["url"] = item.url
    elif doi:
        data["url"] = f"https://doi.org/{doi}"
    return data


def from_zotero(it: dict[str, Any]) -> Publication | None:
    d = it.get("data") or {}
    title = (d.get("title") or "").strip()
    if not title or d.get("itemType") in ("note", "attachment", "annotation"):
        return None
    doi = normalize_doi(d.get("DOI"))
    if doi is None and (m := _DOI_IN_EXTRA.search(d.get("extra") or "")):
        doi = normalize_doi(m.group(1))
    authors = []
    for c in d.get("creators") or []:
        name = c.get("name") or " ".join(x for x in (c.get("firstName"), c.get("lastName")) if x)
        if name:
            authors.append(Author(name=name, given=c.get("firstName"), family=c.get("lastName")))
    venue = next(
        (
            d.get(f)
            for f in ("publicationTitle", "proceedingsTitle", "bookTitle", "repository", "websiteTitle")
            if d.get(f)
        ),
        None,
    )
    issn = [s.strip() for s in re.split(r"[,;\s]+", d.get("ISSN") or "") if s.strip()]
    return Publication(
        provider="zotero",
        provider_record_id=it.get("key") or d.get("key"),
        title=title,
        authors=authors,
        year=year_from_text(d.get("date")),
        venue=venue,
        publisher=d.get("publisher") or None,
        issn=issn,
        document_type=d.get("itemType"),
        language=d.get("language") or None,
        abstract=(d.get("abstractNote") or "").strip() or None,
        identifiers=Identifiers(doi=doi),
        source_url=d.get("url") or (f"https://doi.org/{doi}" if doi else None),
    )


# ----------------------------------------------------------------------------- klien
class ZoteroClient:
    def __init__(
        self,
        api_key: str,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._key = api_key
        self._sleep = sleep
        self._http = httpx.AsyncClient(
            base_url=BASE,
            transport=transport,
            timeout=30.0,
            headers={"Zotero-API-Key": api_key, "Zotero-API-Version": "3", "User-Agent": "CiteNalar"},
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> ZoteroClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def _request(self, method: str, url: str, **kw: Any) -> httpx.Response:
        for attempt in range(3):
            try:
                r = await self._http.request(method, url, **kw)
            except httpx.TransportError as exc:
                raise ZoteroError(503, f"Zotero tidak dapat dihubungi: {type(exc).__name__}.") from exc
            wait = _seconds(r.headers.get("Retry-After"))
            if r.status_code in (429, 503) and attempt < 2:
                await self._sleep(min(wait if wait is not None else 2.0 * (attempt + 1), MAX_WAIT_S))
                continue
            if (b := _seconds(r.headers.get("Backoff"))) is not None:
                await self._sleep(min(b, MAX_WAIT_S))
            if r.status_code >= 400:
                raise ZoteroError(r.status_code, _message(r))
            return r
        raise ZoteroError(
            429, "Zotero membatasi permintaan; coba lagi beberapa menit lagi."
        )  # pragma: no cover

    async def key_info(self) -> KeyInfo:
        r = await self._request("GET", f"/keys/{self._key}")
        j = r.json()
        user = (j.get("access") or {}).get("user") or {}
        return KeyInfo(
            user_id=int(j["userID"]),
            username=j.get("username"),
            can_read=bool(user.get("library")),
            can_write=bool(user.get("write")),
        )

    async def _paged(self, path: str, params: dict[str, Any]) -> tuple[list[dict[str, Any]], int | None]:
        out: list[dict[str, Any]] = []
        version: int | None = None
        start = 0
        while True:
            r = await self._request("GET", path, params={**params, "limit": PAGE, "start": start})
            batch = r.json()
            if version is None and r.headers.get("Last-Modified-Version"):
                version = int(r.headers["Last-Modified-Version"])
            out.extend(batch)
            total = int(r.headers.get("Total-Results") or len(out))
            start += len(batch)
            if not batch or start >= total:
                return out, version

    async def collections(self, user_id: int) -> list[Collection]:
        rows, _ = await self._paged(f"/users/{user_id}/collections", {})
        return sorted(
            (
                Collection(
                    key=c["key"],
                    name=(c.get("data") or {}).get("name") or c["key"],
                    parent=(c.get("data") or {}).get("parentCollection") or None,
                    num_items=(c.get("meta") or {}).get("numItems"),
                )
                for c in rows
            ),
            key=lambda c: c.name.lower(),
        )

    async def import_items(self, user_id: int, collection_key: str | None = None) -> ImportResult:
        base = f"/users/{user_id}" + (f"/collections/{collection_key}" if collection_key else "")
        rows, version = await self._paged(f"{base}/items/top", {"itemType": "-attachment"})
        pubs = [p for p in (from_zotero(r) for r in rows) if p is not None]
        return ImportResult(items=pubs, library_version=version, skipped=len(rows) - len(pubs))

    async def find_existing(self, user_id: int, item: ExportItem) -> str | None:
        doi = normalize_doi(item.doi)
        q, mode = (doi, "everything") if doi else (item.title, "titleCreatorYear")
        r = await self._request(
            "GET",
            f"/users/{user_id}/items",
            params={"q": q, "qmode": mode, "limit": 10, "itemType": "-attachment"},
        )
        want = normalize_title(item.title)
        for it in r.json():
            p = from_zotero(it)
            if p is None:
                continue
            if doi and p.identifiers.doi == doi:
                return p.provider_record_id
            if not doi and normalize_title(p.title) == want:
                return p.provider_record_id
        return None

    async def export_items(
        self, user_id: int, items: list[ExportItem], collection_key: str | None = None
    ) -> list[ExportOutcome]:
        outcomes: list[ExportOutcome] = []
        todo: list[tuple[int, dict[str, Any]]] = []
        for i, it in enumerate(items):
            key = await self.find_existing(user_id, it)
            if key:
                outcomes.append(ExportOutcome(index=i, outcome="exists", key=key))
            else:
                todo.append((i, to_zotero(it, collection_key)))
        for s in range(0, len(todo), WRITE_BATCH):
            chunk = todo[s : s + WRITE_BATCH]
            r = await self._request(
                "POST",
                f"/users/{user_id}/items",
                json=[d for _, d in chunk],
                headers={"Zotero-Write-Token": secrets.token_hex(16)},
            )
            res = r.json()
            ok = {**(res.get("successful") or {}), **(res.get("success") or {})}
            failed = res.get("failed") or {}
            for j, (i, _) in enumerate(chunk):
                v = ok.get(str(j))
                if v is not None:
                    outcomes.append(
                        ExportOutcome(
                            index=i, outcome="created", key=v.get("key") if isinstance(v, dict) else str(v)
                        )
                    )
                elif str(j) in (res.get("unchanged") or {}):
                    outcomes.append(ExportOutcome(index=i, outcome="exists", key=res["unchanged"][str(j)]))
                else:
                    f = failed.get(str(j)) or {}
                    outcomes.append(
                        ExportOutcome(
                            index=i, outcome="failed", message=f.get("message") or "Ditolak Zotero."
                        )
                    )
        return sorted(outcomes, key=lambda o: o.index)


def _seconds(v: str | None) -> float | None:
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None


def _message(r: httpx.Response) -> str:
    return {
        403: "Key Zotero ditolak atau tidak punya akses untuk tindakan ini. "
        "Periksa izin key di zotero.org/settings/keys.",
        404: "Key, pengguna, atau koleksi Zotero tidak ditemukan.",
        412: "Pustaka Zotero berubah di tengah proses; coba lagi.",
        413: "Terlalu banyak item dalam satu permintaan.",
        429: "Zotero membatasi permintaan; coba lagi beberapa menit lagi.",
    }.get(r.status_code, f"Zotero menjawab HTTP {r.status_code}.")
