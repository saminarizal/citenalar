"""Orkestrator pencarian multi-sumber (FR-SRCH-01/05/06, CN-021).

Satu job = fan-out paralel ke provider terpilih. Setiap provider punya status sendiri
(pending → running → completed/failed/timed_out/skipped/cancelled). Kegagalan satu provider tidak
menghentikan yang lain; hasil parsial tetap didedup dan ditampilkan bersama status sumber yang gagal.
Query yang tidak bisa diekspresikan provider → `skipped` dengan alasan (tanpa request jaringan).
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import OrderedDict
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.academic_retrieval.cache import SearchCache, cache_key
from app.academic_retrieval.deduplication import DedupStats, UnifiedRecord, deduplicate
from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import ProviderSearchResult, SearchQuery, utcnow_iso
from app.academic_retrieval.notices import attach_notices
from app.academic_retrieval.providers.base_provider import BaseAcademicProvider, ProviderStatus
from app.academic_retrieval.query_translator import build_ast, render_generic, translate, validate
from app.academic_retrieval.registry import ProviderRegistry

log = logging.getLogger("citenalar.search")

MAX_JOBS = 20


class RunState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class JobState(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SearchOptions(BaseModel):
    providers: list[str] = Field(min_length=1, max_length=10)
    max_results_per_provider: int = Field(default=50, ge=1, le=1000)
    use_cache: bool = True
    dedup: bool = True
    timeout_s: float = Field(default=120.0, ge=5.0, le=600.0)


class ProviderRun(BaseModel):
    provider: str
    state: RunState = RunState.PENDING
    count: int = 0
    total: int | None = None
    cached: bool = False
    cached_at: str | None = None
    warnings: list[str] = Field(default_factory=list)
    translated_query: dict[str, Any] = Field(default_factory=dict)
    error: dict[str, Any] | None = None
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: int | None = None


class JobStatus(BaseModel):
    job_id: str
    state: JobState
    query: SearchQuery
    query_canonical: str | None
    options: SearchOptions
    providers: list[ProviderRun]
    partial: bool
    dedup: DedupStats | None = None
    created_at: str
    finished_at: str | None = None


class SearchJob:
    def __init__(self, query: SearchQuery, options: SearchOptions) -> None:
        self.id = uuid.uuid4().hex
        self.query = query.model_copy(update={"max_results": options.max_results_per_provider})
        self.options = options
        self.state = JobState.RUNNING
        self.runs: dict[str, ProviderRun] = {p: ProviderRun(provider=p) for p in options.providers}
        self.results: dict[str, ProviderSearchResult] = {}
        self.records: list[UnifiedRecord] = []
        self.dedup: DedupStats | None = None
        self.created_at = utcnow_iso()
        self.finished_at: str | None = None
        self.task: asyncio.Task[None] | None = None
        ast = build_ast(query) if not (query.doi or query.pmid) else None
        self.canonical = render_generic(ast) if ast is not None else None

    def status(self) -> JobStatus:
        partial = any(r.state not in (RunState.COMPLETED, RunState.SKIPPED) for r in self.runs.values())
        return JobStatus(
            job_id=self.id,
            state=self.state,
            query=self.query,
            query_canonical=self.canonical,
            options=self.options,
            providers=list(self.runs.values()),
            partial=partial and self.state != JobState.RUNNING,
            dedup=self.dedup,
            created_at=self.created_at,
            finished_at=self.finished_at,
        )


class UnknownProviderError(ValueError):
    pass


class SearchOrchestrator:
    def __init__(self, registry: ProviderRegistry, cache: SearchCache | None) -> None:
        self.registry = registry
        self.cache = cache
        self.jobs: OrderedDict[str, SearchJob] = OrderedDict()

    def start(self, query: SearchQuery, options: SearchOptions) -> SearchJob:
        """Validasi sinkron (QuerySyntaxError/UnknownProviderError → 400), lalu jalankan di background."""
        validate(query)
        seen: list[str] = []
        for pid in options.providers:
            if self.registry.get(pid) is None:
                raise UnknownProviderError(f"Provider '{pid}' tidak dikenal")
            if pid not in seen:
                seen.append(pid)
        options = options.model_copy(update={"providers": seen})
        job = SearchJob(query, options)
        self._store(job)
        job.task = asyncio.create_task(self._run(job), name=f"search-{job.id}")
        return job

    def get(self, job_id: str) -> SearchJob | None:
        return self.jobs.get(job_id)

    async def cancel(self, job_id: str) -> SearchJob | None:
        job = self.jobs.get(job_id)
        if job is None:
            return None
        if job.task is not None and not job.task.done():
            job.task.cancel()
            await asyncio.gather(job.task, return_exceptions=True)
        return job

    async def aclose(self) -> None:
        for job in list(self.jobs.values()):
            await self.cancel(job.id)

    def _store(self, job: SearchJob) -> None:
        self.jobs[job.id] = job
        while len(self.jobs) > MAX_JOBS:
            oldest = next((j for j in self.jobs.values() if j.state != JobState.RUNNING), None)
            if oldest is None:
                break
            del self.jobs[oldest.id]

    async def _run(self, job: SearchJob) -> None:
        tasks = [asyncio.create_task(self._run_provider(job, pid)) for pid in job.options.providers]
        try:
            await asyncio.gather(*tasks)
            job.state = JobState.COMPLETED
        except asyncio.CancelledError:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            job.state = JobState.CANCELLED
        finally:
            ordered = [job.results[p] for p in job.options.providers if p in job.results]
            job.records, job.dedup = deduplicate(ordered, enabled=job.options.dedup)
            if job.state == JobState.COMPLETED:
                await attach_notices(job.records, self.registry)
            job.finished_at = utcnow_iso()

    async def _run_provider(self, job: SearchJob, pid: str) -> None:
        run = job.runs[pid]
        provider = self.registry.get(pid)
        assert provider is not None
        t = translate(pid, job.query)
        run.translated_query = t.to_dict()
        if not t.supported:
            run.state = RunState.SKIPPED
            run.warnings.append(t.reason or "Query tidak didukung provider ini.")
            return
        run.state = RunState.RUNNING
        run.started_at = utcnow_iso()
        t0 = time.perf_counter()
        key = cache_key(
            pid, {"translation": t.to_dict(), "max": job.query.max_results, "access": _access(provider)}
        )
        try:
            hit = await self.cache.get(key) if (self.cache and job.options.use_cache) else None
            if hit is not None:
                result, cached_at = hit
                run.cached, run.cached_at = True, cached_at
            else:
                result = await asyncio.wait_for(provider.search(job.query), job.options.timeout_s)
                if self.cache is not None:
                    await self.cache.put(
                        key, pid, {"translation": t.to_dict(), "max": job.query.max_results}, result
                    )
            job.results[pid] = result
            run.count, run.total = len(result.items), result.total
            run.warnings.extend(result.warnings)
            if result.translated_query:
                run.translated_query["native"] = result.translated_query
            run.state = RunState.COMPLETED
        except ProviderError as err:
            run.state = RunState.FAILED
            run.error = err.to_dict()
        except TimeoutError:
            run.state = RunState.TIMED_OUT
            run.error = {
                "code": "PROVIDER_UNAVAILABLE",
                "provider": pid,
                "provider_status": ProviderStatus.UNAVAILABLE.value,
                "message": f"Tidak ada jawaban dalam {job.options.timeout_s:.0f} detik.",
            }
        except asyncio.CancelledError:
            run.state = RunState.CANCELLED
            raise
        except Exception as exc:  # satu provider tidak boleh menjatuhkan job
            log.exception("provider %s gagal tak terduga", pid)
            run.state = RunState.FAILED
            run.error = {"code": "INTERNAL", "provider": pid, "message": f"{exc.__class__.__name__}: {exc}"}
        finally:
            run.finished_at = utcnow_iso()
            run.duration_ms = int((time.perf_counter() - t0) * 1000)


def _access(p: BaseAcademicProvider) -> dict[str, bool]:
    """Tingkat akses memengaruhi hasil (mis. tampilan Scopus) — tanpa nilai secret."""
    return {"api_key": bool(p.credentials.api_key), "insttoken": bool(p.credentials.insttoken)}


def sort_records(records: list[UnifiedRecord], sort: str) -> list[UnifiedRecord]:
    """relevance | year_desc | year_asc | title | citations:<provider> (tidak pernah lintas provider)."""
    if sort == "relevance":
        return records
    if sort == "year_desc":
        return sorted(records, key=lambda r: (r.year is None, -(r.year or 0)))
    if sort == "year_asc":
        return sorted(records, key=lambda r: (r.year is None, r.year or 0))
    if sort == "title":
        return sorted(records, key=lambda r: (r.title or "").casefold())
    if sort.startswith("citations:"):
        prov = sort.split(":", 1)[1]
        return sorted(records, key=lambda r: (r.citation_count(prov) is None, -(r.citation_count(prov) or 0)))
    raise ValueError(f"Urutan '{sort}' tidak dikenal")
