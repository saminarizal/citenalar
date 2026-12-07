"""Job verifikasi dokumen (docs/08 §3 `POST /v1/verify`, K15).

Desktop mengirim daftar klaim final (setelah pengguna meninjau/mengedit pemetaan). Engine:
1. memverifikasi metadata SETIAP referensi unik sekali (paralel terbatas), lalu
2. menilai dukungan tiap klaim secara berurutan (model CPU-bound) memakai metadata tersebut.
Kegagalan satu item tidak menghentikan job; pembatalan mempertahankan hasil yang sudah selesai.
Engine tidak mengirim isi dokumen ke luar: provider hanya menerima DOI/judul/penulis referensi.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections import Counter, OrderedDict
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.academic_retrieval.metadata_normalizer import utcnow_iso
from app.evidence_retrieval import UserEvidence
from app.metadata_verification import MetadataVerification, MetadataVerifier, ReferenceInput
from app.model_management import ActiveModels, ModelManager, ModelUnavailable
from app.pipeline import (
    NEEDS_EMBEDDING,
    NEEDS_NLI,
    CitationInput,
    CitationResult,
    PipelineConfig,
    verify_citation,
)

log = logging.getLogger("citenalar.verify")
MAX_JOBS = 10
PIPELINE_VERSION = "hcv-rag@0.1.0"


class VerifyClaim(BaseModel):
    citation_id: str = Field(min_length=1, max_length=100)
    claim: str = Field(min_length=3, max_length=5000)
    context: str | None = Field(default=None, max_length=20000)
    marker: str | None = Field(default=None, max_length=200)
    reference_id: str = Field(min_length=1, max_length=100)
    reference: ReferenceInput
    evidence_texts: list[UserEvidence] = Field(default_factory=list, max_length=10)


class VerifyRequest(BaseModel):
    claims: list[VerifyClaim] = Field(min_length=1, max_length=2000)
    config: PipelineConfig = Field(default_factory=PipelineConfig)
    reference_concurrency: int = Field(default=4, ge=1, le=8)
    document_name: str | None = Field(default=None, max_length=500)


class ItemResult(BaseModel):
    citation_id: str
    reference_id: str
    marker: str | None = None
    state: Literal["done", "error"]
    result: CitationResult | None = None
    error: dict[str, Any] | None = None


class VerifyJobStatus(BaseModel):
    job_id: str
    state: Literal["running", "completed", "failed", "cancelled"]
    phase: Literal["metadata", "support", "finished"]
    pipeline_version: str = PIPELINE_VERSION
    document_name: str | None
    method: str
    total: int
    done: int
    references_total: int
    references_done: int
    counts: dict[str, int]
    errors: int
    models: dict[str, str]
    created_at: str
    finished_at: str | None = None
    error: str | None = None


class VerifyJob:
    def __init__(self, req: VerifyRequest, models: dict[str, str]) -> None:
        self.id = uuid.uuid4().hex
        self.req = req
        self.state: Literal["running", "completed", "failed", "cancelled"] = "running"
        self.phase: Literal["metadata", "support", "finished"] = "metadata"
        self.metadata: dict[str, MetadataVerification] = {}
        self.results: OrderedDict[str, ItemResult] = OrderedDict()
        self.models = models
        self.created_at = utcnow_iso()
        self.finished_at: str | None = None
        self.error: str | None = None
        self.task: asyncio.Task[None] | None = None

    @property
    def reference_ids(self) -> list[str]:
        return list(dict.fromkeys(c.reference_id for c in self.req.claims))

    def ordered_results(self) -> list[ItemResult]:
        return [self.results[c.citation_id] for c in self.req.claims if c.citation_id in self.results]

    def status(self) -> VerifyJobStatus:
        counts: Counter[str] = Counter(
            r.result.decision.final_status for r in self.results.values() if r.result is not None
        )
        return VerifyJobStatus(
            job_id=self.id,
            state=self.state,
            phase=self.phase,
            document_name=self.req.document_name,
            method=self.req.config.method,
            total=len(self.req.claims),
            done=len(self.results),
            references_total=len(self.reference_ids),
            references_done=len(self.metadata),
            counts=dict(counts),
            errors=sum(r.state == "error" for r in self.results.values()),
            models=self.models,
            created_at=self.created_at,
            finished_at=self.finished_at,
            error=self.error,
        )


class VerificationManager:
    def __init__(self, verifier_factory: Any, models: ModelManager) -> None:
        self._verifier_factory = verifier_factory
        self.models = models
        self.jobs: OrderedDict[str, VerifyJob] = OrderedDict()

    def _model_tags(self, cfg: PipelineConfig) -> dict[str, str]:
        """Pastikan model yang dibutuhkan terpasang SEBELUM job dimulai (gagal cepat, bukan di tengah)."""
        tags: dict[str, str] = {}
        get_active = getattr(self.models, "active", None)
        active = get_active() if get_active else ActiveModels()
        if cfg.method in NEEDS_EMBEDDING:
            mid = cfg.embedding_model or active.embedding
            self.models.require(mid)
            tags["embedding"] = self.models.tag(mid)
        if cfg.method in NEEDS_NLI:
            mid = cfg.nli_model or active.nli
            self.models.require(mid)
            tags["nli"] = self.models.tag(mid)
            if not cfg.nli_model and active.nli_id:
                self.models.require(active.nli_id)
                tags["nli_id"] = self.models.tag(active.nli_id)
        return tags

    def start(self, req: VerifyRequest) -> VerifyJob:
        ids = [c.citation_id for c in req.claims]
        if len(set(ids)) != len(ids):
            raise ValueError("citation_id harus unik dalam satu job.")
        job = VerifyJob(req, self._model_tags(req.config))
        self.jobs[job.id] = job
        while len(self.jobs) > MAX_JOBS:
            oldest = next((j for j in self.jobs.values() if j.state != "running"), None)
            if oldest is None:
                break
            del self.jobs[oldest.id]
        job.task = asyncio.create_task(self._run(job), name=f"verify-{job.id}")
        return job

    def get(self, job_id: str) -> VerifyJob | None:
        return self.jobs.get(job_id)

    async def cancel(self, job_id: str) -> VerifyJob | None:
        job = self.jobs.get(job_id)
        if job is None:
            return None
        if job.task is not None and not job.task.done():
            job.task.cancel()
            await asyncio.gather(job.task, return_exceptions=True)
        return job

    async def aclose(self) -> None:
        for j in list(self.jobs.values()):
            await self.cancel(j.id)

    async def _run(self, job: VerifyJob) -> None:
        verifier: MetadataVerifier = self._verifier_factory()
        cfg = job.req.config
        try:
            refs = {c.reference_id: c.reference for c in job.req.claims}
            sem = asyncio.Semaphore(job.req.reference_concurrency)

            async def meta(rid: str) -> None:
                async with sem:
                    job.metadata[rid] = await verifier.verify(refs[rid], cfg.providers)

            await asyncio.gather(*(meta(r) for r in job.reference_ids))
            job.phase = "support"
            for c in job.req.claims:
                try:
                    res = await verify_citation(
                        CitationInput(
                            claim=c.claim,
                            context=c.context,
                            reference=c.reference,
                            evidence_texts=c.evidence_texts,
                        ),
                        cfg,
                        verifier,
                        self.models,
                        metadata=job.metadata[c.reference_id],
                    )
                    job.results[c.citation_id] = ItemResult(
                        citation_id=c.citation_id,
                        reference_id=c.reference_id,
                        marker=c.marker,
                        state="done",
                        result=res,
                    )
                except asyncio.CancelledError:
                    raise
                except ModelUnavailable as exc:
                    raise RuntimeError(str(exc)) from exc
                except Exception as exc:  # satu klaim gagal tidak menghentikan job
                    log.exception("verifikasi %s gagal", c.citation_id)
                    job.results[c.citation_id] = ItemResult(
                        citation_id=c.citation_id,
                        reference_id=c.reference_id,
                        marker=c.marker,
                        state="error",
                        error={"type": exc.__class__.__name__, "message": str(exc)[:500]},
                    )
            job.state = "completed"
        except asyncio.CancelledError:
            job.state = "cancelled"
        except Exception as exc:
            log.exception("job verifikasi %s gagal", job.id)
            job.state = "failed"
            job.error = f"{exc.__class__.__name__}: {exc}"
        finally:
            job.phase = "finished"
            job.finished_at = utcnow_iso()
