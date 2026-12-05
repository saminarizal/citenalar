"""Endpoint provider akademik & impor (docs/08 §3)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, EmailStr, Field

from app.academic_retrieval import authors
from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import ProviderSearchResult, Publication, SearchQuery
from app.academic_retrieval.providers.base_provider import CapabilityNotSupportedError
from app.academic_retrieval.providers.external_import_provider import (
    ImportFormat,
    ImportResult,
    Origin,
    import_bibliographic,
)
from app.academic_retrieval.providers.google_scholar_provider import (
    browser_author_profile_url,
    browser_search_url,
)
from app.academic_retrieval.providers.openalex_provider import OpenAlexProvider
from app.academic_retrieval.providers.semantic_scholar_provider import SemanticScholarProvider
from app.academic_retrieval.query_translator import QuerySyntaxError
from app.academic_retrieval.registry import ProviderRegistry
from app.core.errors import ErrorCode, error_response

router = APIRouter(prefix="/v1", tags=["providers"])


def _registry(request: Request) -> ProviderRegistry:
    reg: ProviderRegistry = request.app.state.providers
    return reg


def _provider_error(err: ProviderError) -> JSONResponse:
    status = {
        ErrorCode.PROVIDER_RATE_LIMITED: 429,
        ErrorCode.PROVIDER_AUTH_REQUIRED: 401 if err.http_status != 403 else 403,
        ErrorCode.PROVIDER_SUBSCRIPTION_REQUIRED: 403,
        ErrorCode.QUERY_UNSUPPORTED: 400,
    }.get(err.code, 502)
    extra: dict[str, Any] = {k: v for k, v in err.to_dict().items() if k not in {"code", "message"}}
    return error_response(status, err.code, err.message, **extra)


def _not_found(provider_id: str) -> JSONResponse:
    return error_response(404, ErrorCode.NOT_FOUND, f"Provider '{provider_id}' tidak dikenal")


class ProviderView(BaseModel):
    id: str
    display_name: str
    reference_category: str
    access_mode: str
    capabilities: list[str]
    requires_api_key: bool
    has_api_key: bool
    has_insttoken: bool
    status: str
    last_error: str | None
    homepage: str
    key_signup_url: str | None
    notes: list[str]


@router.get("/providers", response_model=list[ProviderView])
async def list_providers(request: Request) -> list[ProviderView]:
    out = []
    for p in _registry(request).all():
        i = p.info
        out.append(
            ProviderView(
                id=i.id,
                display_name=i.display_name,
                reference_category=i.reference_category,
                access_mode=i.access_mode,
                capabilities=sorted(c.value for c in i.capabilities),
                requires_api_key=i.requires_api_key,
                has_api_key=bool(p.credentials.api_key),
                has_insttoken=bool(p.credentials.insttoken),
                status=p.last_status.value,
                last_error=p.last_error,
                homepage=i.homepage,
                key_signup_url=i.key_signup_url,
                notes=i.notes,
            )
        )
    return out


class CredentialsIn(BaseModel):
    api_key: str | None = Field(default=None, max_length=512)
    insttoken: str | None = Field(default=None, max_length=512)


@router.put(
    "/providers/{provider_id}/credentials", status_code=204, response_class=Response, response_model=None
)
async def set_credentials(provider_id: str, body: CredentialsIn, request: Request) -> Response:
    reg = _registry(request)
    if reg.get(provider_id) is None:
        return _not_found(provider_id)
    reg.set_credentials(provider_id, body.api_key, body.insttoken)
    return Response(status_code=204)


class ContactIn(BaseModel):
    contact_email: EmailStr | None = None


@router.put("/providers/contact", status_code=204, response_class=Response, response_model=None)
async def set_contact(body: ContactIn, request: Request) -> Response:
    _registry(request).set_contact_email(str(body.contact_email) if body.contact_email else None)
    return Response(status_code=204)


@router.post("/providers/{provider_id}/test")
async def test_connection(provider_id: str, request: Request) -> Any:
    p = _registry(request).get(provider_id)
    if p is None:
        return _not_found(provider_id)
    try:
        return (await p.test_connection()).to_dict()
    except ProviderError as err:
        return {
            "status": err.status.value,
            "latency_ms": None,
            "detail": err.message,
            "quota": None,
            "access_level": None,
            "http_status": err.http_status,
        }


@router.post("/providers/{provider_id}/search", response_model=ProviderSearchResult)
async def search(provider_id: str, query: SearchQuery, request: Request) -> Any:
    p = _registry(request).get(provider_id)
    if p is None:
        return _not_found(provider_id)
    if query.is_empty():
        return error_response(
            400,
            ErrorCode.VALIDATION_ERROR,
            "Query kosong: isi kata kunci, judul, penulis, DOI, PMID, jurnal, atau ISSN.",
        )
    try:
        return await p.search(query)
    except QuerySyntaxError as exc:
        return error_response(400, ErrorCode.VALIDATION_ERROR, str(exc))
    except CapabilityNotSupportedError as exc:
        return error_response(400, ErrorCode.QUERY_UNSUPPORTED, str(exc))
    except ProviderError as err:
        return _provider_error(err)


class DoiLookupIn(BaseModel):
    dois: list[str] = Field(min_length=1, max_length=500)


class DoiLookupOut(BaseModel):
    provider: str
    results: dict[str, Publication | None]


@router.post("/providers/{provider_id}/lookup-doi", response_model=DoiLookupOut)
async def lookup_doi(provider_id: str, body: DoiLookupIn, request: Request) -> Any:
    p = _registry(request).get(provider_id)
    if p is None:
        return _not_found(provider_id)
    try:
        return DoiLookupOut(provider=provider_id, results=await p.get_by_doi(body.dois))
    except CapabilityNotSupportedError as exc:
        return error_response(400, ErrorCode.QUERY_UNSUPPORTED, str(exc))
    except ProviderError as err:
        return _provider_error(err)


class AuthorProviderError(BaseModel):
    provider: str
    code: str
    message: str


class AuthorSearchOut(BaseModel):
    query: str
    orcid: str | None
    results: list[authors.AuthorCandidate]
    errors: list[AuthorProviderError]
    notes: list[str]


@router.get("/authors/search", response_model=AuthorSearchOut)
async def search_authors(request: Request, q: str, providers: str = "openalex,s2", limit: int = 10) -> Any:
    """Kandidat penulis per sumber, apa adanya. Penggabungan diputuskan pengguna (nama sama ≠ orang sama)."""
    q = q.strip()
    if not q or len(q) > 200:
        return error_response(
            400, ErrorCode.VALIDATION_ERROR, "Isi nama penulis atau ORCID (maks. 200 karakter)."
        )
    limit = max(1, min(limit, 25))
    reg = _registry(request)
    orcid = authors.parse_orcid(q)
    results: list[authors.AuthorCandidate] = []
    errors: list[AuthorProviderError] = []
    notes: list[str] = []
    for pid in [p for p in providers.split(",") if p in authors.AUTHOR_PROVIDERS]:
        prov = reg.get(pid)
        if prov is None:
            continue
        if pid == "s2" and orcid:
            notes.append("Semantic Scholar tidak mendukung pencarian penulis lewat ORCID; dilewati.")
            continue
        try:
            if isinstance(prov, OpenAlexProvider):
                results.extend(await authors.oa_search_authors(prov, q, limit))
            elif isinstance(prov, SemanticScholarProvider):
                results.extend(await authors.s2_search_authors(prov, q, limit))
        except ProviderError as err:
            errors.append(AuthorProviderError(provider=pid, code=str(err.code), message=err.message))
    return AuthorSearchOut(query=q, orcid=orcid, results=results, errors=errors, notes=notes)


@router.get("/authors/{provider_id}/{author_id}/works", response_model=authors.AuthorWorks)
async def author_works(request: Request, provider_id: str, author_id: str, limit: int = 200) -> Any:
    if (
        provider_id not in authors.AUTHOR_PROVIDERS
        or not author_id
        or len(author_id) > 64
        or "/" in author_id
    ):
        return error_response(404, ErrorCode.NOT_FOUND, "Penulis tidak dikenal")
    prov = _registry(request).get(provider_id)
    if prov is None:
        return _not_found(provider_id)
    limit = max(1, min(limit, 500))
    try:
        if isinstance(prov, OpenAlexProvider):
            return await authors.oa_author_works(prov, author_id, limit)
        if isinstance(prov, SemanticScholarProvider):
            return await authors.s2_author_works(prov, author_id, limit)
    except ProviderError as err:
        return _provider_error(err)
    return _not_found(provider_id)


@router.get("/providers/requests")
async def outgoing_requests(request: Request, limit: int = 100) -> list[dict[str, Any]]:
    """Panel transparansi: request keluar terakhir (tanpa secret)."""
    return [asdict(r) for r in _registry(request).log.recent(min(max(limit, 1), 500))]


class BrowserLinkOut(BaseModel):
    url: str
    note: str


@router.post("/providers/gscholar/browser-link", response_model=BrowserLinkOut)
async def gscholar_link(query: SearchQuery) -> BrowserLinkOut:
    return BrowserLinkOut(
        url=browser_search_url(query),
        note="Buka di browser Anda. CiteNalar tidak mengambil halaman Google Scholar secara otomatis.",
    )


class AuthorLinkIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


@router.post("/providers/gscholar_profile/browser-link", response_model=BrowserLinkOut)
async def gscholar_profile_link(body: AuthorLinkIn) -> BrowserLinkOut:
    return BrowserLinkOut(
        url=browser_author_profile_url(body.name),
        note="Buka profil, ekspor publikasi, lalu impor ke CiteNalar.",
    )


class ImportIn(BaseModel):
    format: ImportFormat
    origin: Origin = "other"
    content: str
    filename: str | None = Field(default=None, max_length=260)


@router.post("/import/bibliographic", response_model=ImportResult)
async def import_records(body: ImportIn) -> Any:
    try:
        return import_bibliographic(body.content, body.format, body.origin)
    except ValueError as exc:
        return error_response(413, ErrorCode.VALIDATION_ERROR, str(exc))
