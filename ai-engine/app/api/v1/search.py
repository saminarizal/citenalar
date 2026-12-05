"""Unified search, cache dan bibliometrik (docs/08 §3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, model_validator

from app.academic_retrieval.cache import SearchCache
from app.academic_retrieval.deduplication import UnifiedRecord
from app.academic_retrieval.metadata_normalizer import SearchQuery
from app.academic_retrieval.orchestrator import (
    JobStatus,
    SearchOptions,
    SearchOrchestrator,
    UnknownProviderError,
    sort_records,
)
from app.academic_retrieval.query_translator import QuerySyntaxError, build_ast, render_generic, translate
from app.academic_retrieval.registry import ProviderRegistry
from app.bibliometrics import BiblioMetrics, BiblioRecord, compute
from app.core.errors import ErrorCode, error_response

router = APIRouter(prefix="/v1", tags=["search"])


def _orch(request: Request) -> SearchOrchestrator:
    o: SearchOrchestrator = request.app.state.search
    return o


def _cache(request: Request) -> SearchCache | None:
    c: SearchCache | None = request.app.state.cache
    return c


def _bad(msg: str) -> JSONResponse:
    return error_response(400, ErrorCode.VALIDATION_ERROR, msg)


def _job_404(job_id: str) -> JSONResponse:
    return error_response(
        404, ErrorCode.NOT_FOUND, f"Job '{job_id}' tidak ditemukan (mungkin sudah kedaluwarsa)"
    )


class TranslateIn(BaseModel):
    query: SearchQuery
    providers: list[str] = Field(min_length=1, max_length=10)


@router.post("/search/translate", response_model=None)
async def translate_preview(body: TranslateIn, request: Request) -> JSONResponse | dict[str, Any]:
    reg: ProviderRegistry = request.app.state.providers
    try:
        ast = None if (body.query.doi or body.query.pmid) else build_ast(body.query)
        out = []
        for pid in body.providers:
            p = reg.get(pid)
            if p is None:
                return _bad(f"Provider '{pid}' tidak dikenal")
            d = translate(pid, body.query).to_dict()
            d["provider_status"] = p.last_status.value
            out.append(d)
    except QuerySyntaxError as exc:
        return _bad(str(exc))
    return {"query_canonical": render_generic(ast) if ast is not None else None, "translations": out}


class SearchIn(SearchOptions):
    query: SearchQuery


@router.post("/search", status_code=202, response_model=None)
async def start_search(body: SearchIn, request: Request) -> JSONResponse | JobStatus:
    opts = SearchOptions(**body.model_dump(exclude={"query"}))
    try:
        job = _orch(request).start(body.query, opts)
    except (QuerySyntaxError, UnknownProviderError) as exc:
        return _bad(str(exc))
    return job.status()


@router.get("/search/{job_id}", response_model=None)
async def job_status(job_id: str, request: Request) -> JSONResponse | JobStatus:
    job = _orch(request).get(job_id)
    return _job_404(job_id) if job is None else job.status()


class ResultsPage(BaseModel):
    job_id: str
    state: str
    total: int
    offset: int
    limit: int
    sort: str
    items: list[UnifiedRecord]


@router.get("/search/{job_id}/results", response_model=None)
async def job_results(
    job_id: str,
    request: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    sort: str = Query("relevance"),
) -> JSONResponse | ResultsPage:
    job = _orch(request).get(job_id)
    if job is None:
        return _job_404(job_id)
    try:
        ordered = sort_records(job.records, sort)
    except ValueError as exc:
        return _bad(str(exc))
    return ResultsPage(
        job_id=job.id,
        state=job.state.value,
        total=len(ordered),
        offset=offset,
        limit=limit,
        sort=sort,
        items=ordered[offset : offset + limit],
    )


@router.delete("/jobs/{job_id}", response_model=None)
async def cancel_job(job_id: str, request: Request) -> JSONResponse | JobStatus:
    job = await _orch(request).cancel(job_id)
    if job is not None:
        return job.status()
    vjob = await request.app.state.verify.cancel(job_id)
    if vjob is not None:
        return JSONResponse(vjob.status().model_dump())
    return _job_404(job_id)


class BiblioIn(BaseModel):
    citation_source_provider: str
    job_id: str | None = None
    records: list[BiblioRecord] | None = None
    reference_year: int | None = Field(default=None, ge=1900, le=2200)

    @model_validator(mode="after")
    def _one_source(self) -> BiblioIn:
        if (self.job_id is None) == (self.records is None):
            raise ValueError("Isi tepat satu dari job_id atau records.")
        return self


@router.post("/bibliometrics", response_model=None)
async def bibliometrics(body: BiblioIn, request: Request) -> JSONResponse | BiblioMetrics:
    prov = body.citation_source_provider
    if body.job_id is not None:
        job = _orch(request).get(body.job_id)
        if job is None:
            return _job_404(body.job_id)
        records = [
            BiblioRecord(
                title=r.title,
                year=r.year,
                venue=r.venue,
                sources=r.sources,
                citations=r.citation_count(prov),
                ref=r.cluster_id,
            )
            for r in job.records
        ]
    else:
        records = body.records or []
    return compute(records, prov, body.reference_year)


@router.get("/cache/stats", response_model=None)
async def cache_stats(request: Request) -> dict[str, Any]:
    c = _cache(request)
    return {"enabled": c is not None, **(c.stats() if c else {})}


@router.delete("/cache", status_code=204, response_class=Response, response_model=None)
async def clear_cache(request: Request, provider: str | None = None) -> Response:
    c = _cache(request)
    if c is not None:
        c.clear(provider)
    return Response(status_code=204)
