"""Dokumen & verifikasi (docs/08 §3): parse + ekstraksi sitasi, verifikasi referensi (S2 + keputusan)."""

from __future__ import annotations

import asyncio
import base64
import binascii
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, model_validator

from app.citation_extraction import ExtractionResult, extract
from app.config.settings import EngineSettings
from app.core.errors import ErrorCode, error_response
from app.decision_engine import Decision, decide
from app.document_processing import DocumentError, ParsedDocument, parse_document
from app.explainability import Explanation, explain
from app.metadata_verification import MetadataVerification, MetadataVerifier, ReferenceInput
from app.model_management import REGISTRY, ModelManager, ModelUnavailable, ml_available
from app.pipeline import CitationInput, CitationResult, PipelineConfig, verify_citation
from app.pipeline.jobs import ItemResult, VerificationManager, VerifyJobStatus, VerifyRequest
from app.reporting import to_csv, to_html, to_json
from app.reporting.docx_annotate import AnnotateReport, DocxAnnotation, annotate_docx, annotated_filename

router = APIRouter(prefix="/v1", tags=["verification"])


class ParseIn(BaseModel):
    path: str | None = None  # harus di dalam data dir engine
    filename: str | None = None
    content_base64: str | None = None
    include_sentences: bool = False

    @model_validator(mode="after")
    def _one(self) -> ParseIn:
        if (self.path is None) == (self.content_base64 is None):
            raise ValueError("Isi tepat satu dari path atau content_base64.")
        if self.content_base64 is not None and not self.filename:
            raise ValueError("filename wajib bersama content_base64 (menentukan format).")
        return self


class SectionView(BaseModel):
    index: int
    heading: str | None
    kind: str
    paragraphs: int
    page_start: int | None


class DocumentView(BaseModel):
    source_name: str
    format: str
    pages: int | None
    sections: list[SectionView]
    sentence_count: int
    warnings: list[str]
    parser: dict[str, str]
    sentences: list[dict[str, Any]] | None = None


class ParseOut(BaseModel):
    document: DocumentView
    extraction: ExtractionResult


def _view(doc: ParsedDocument, include_sentences: bool) -> DocumentView:
    return DocumentView(
        source_name=doc.source_name,
        format=doc.format,
        pages=doc.pages,
        sections=[
            SectionView(
                index=s.index,
                heading=s.heading,
                kind=s.kind,
                paragraphs=len(s.paragraphs),
                page_start=s.page_start,
            )
            for s in doc.sections
        ],
        sentence_count=len(doc.sentences),
        warnings=doc.warnings,
        parser=doc.parser,
        sentences=[s.model_dump() for s in doc.sentences] if include_sentences else None,
    )


def _safe_path(settings: EngineSettings, raw: str) -> Path:
    base = settings.data_dir.resolve()
    p = Path(raw)
    p = (base / p).resolve() if not p.is_absolute() else p.resolve()
    if not p.is_relative_to(base):
        raise DocumentError("Path dokumen harus berada di dalam folder data CiteNalar.")
    if not p.is_file():
        raise DocumentError("File dokumen tidak ditemukan.")
    return p


@router.post("/documents/parse", response_model=None)
async def parse(body: ParseIn, request: Request) -> JSONResponse | ParseOut:
    settings: EngineSettings = request.app.state.settings
    try:
        if body.path is not None:
            path = _safe_path(settings, body.path)
            data, name = await asyncio.to_thread(path.read_bytes), path.name
        else:
            assert body.content_base64 is not None and body.filename is not None
            try:
                data = base64.b64decode(body.content_base64, validate=True)
            except binascii.Error:
                return error_response(400, ErrorCode.VALIDATION_ERROR, "content_base64 tidak valid.")
            name = body.filename
        doc = await asyncio.to_thread(parse_document, data, name)
    except DocumentError as exc:
        return error_response(400, ErrorCode.VALIDATION_ERROR, str(exc))
    return ParseOut(document=_view(doc, body.include_sentences), extraction=extract(doc))


class AnnotateIn(BaseModel):
    path: str  # dokumen DOCX di dalam folder data engine; aslinya tidak diubah
    annotations: list[DocxAnnotation] = Field(min_length=1, max_length=2000)
    author: str = Field(default="CiteNalar", max_length=60)


class AnnotateOut(BaseModel):
    filename: str
    content_base64: str
    report: AnnotateReport


@router.post("/documents/annotate", response_model=None)
async def annotate(body: AnnotateIn, request: Request) -> JSONResponse | AnnotateOut:
    """Salinan naskah DOCX dengan hasil verifikasi sebagai komentar Word."""
    settings: EngineSettings = request.app.state.settings
    try:
        path = _safe_path(settings, body.path)
        if path.suffix.lower() != ".docx":
            raise DocumentError("Komentar hanya bisa ditambahkan ke dokumen Word (.docx).")
        data = await asyncio.to_thread(path.read_bytes)
        out, report = await asyncio.to_thread(annotate_docx, data, body.annotations, body.author)
    except DocumentError as exc:
        return error_response(400, ErrorCode.VALIDATION_ERROR, str(exc))
    return AnnotateOut(
        filename=annotated_filename(path.name),
        content_base64=base64.b64encode(out).decode("ascii"),
        report=report,
    )


class VerifyReferenceIn(BaseModel):
    reference: ReferenceInput
    providers: list[str] | None = Field(default=None, max_length=10)
    lang: Literal["id", "en"] = "id"


class VerifyReferenceOut(BaseModel):
    metadata: MetadataVerification
    decision: Decision
    explanation: Explanation


@router.post("/verify/reference", response_model=None)
async def verify_reference(body: VerifyReferenceIn, request: Request) -> JSONResponse | VerifyReferenceOut:
    r = body.reference
    if not any([r.doi, r.title, r.raw]):
        return error_response(
            400, ErrorCode.VALIDATION_ERROR, "Isi minimal salah satu: doi, title, atau raw."
        )
    verifier = MetadataVerifier(request.app.state.providers)
    meta = await verifier.verify(r, body.providers)
    decision = decide(meta)
    return VerifyReferenceOut(
        metadata=meta, decision=decision, explanation=explain(decision, meta, None, body.lang)
    )


# ------------------------------------------------------------------ models
def _models(request: Request) -> ModelManager:
    m: ModelManager = request.app.state.models
    return m


@router.get("/models", response_model=None)
async def list_models(request: Request) -> dict[str, Any]:
    mm = _models(request)
    mem = await asyncio.to_thread(mm.memory)
    return {
        "ml_available": ml_available(),
        "models": [s.model_dump() for s in mm.states()],
        "active": mm.active().model_dump(),
        "ready": mm.ready(),
        "memory": mem.model_dump() if mem else None,
    }


class ActiveModelsIn(BaseModel):
    embedding: str | None = None
    nli: str | None = None
    nli_id: str | None = None


@router.put("/models/active", response_model=None)
async def set_active_models(body: ActiveModelsIn, request: Request) -> JSONResponse | dict[str, Any]:
    """Pilih model yang dipakai. Kosong = model default (embedding/NLI), atau tanpa NLI khusus
    bahasa Indonesia."""
    mm = _models(request)
    try:
        a = await asyncio.to_thread(mm.set_active, body.embedding, body.nli, body.nli_id)
    except ModelUnavailable as exc:
        return error_response(409, ErrorCode.MODEL_NOT_INSTALLED, str(exc))
    except ValueError as exc:
        return error_response(400, ErrorCode.VALIDATION_ERROR, str(exc))
    return a.model_dump()


@router.post("/models/{model_id}/download", status_code=202, response_model=None)
async def download_model(model_id: str, request: Request) -> JSONResponse | dict[str, Any]:
    mm = _models(request)
    if model_id not in REGISTRY:
        return error_response(404, ErrorCode.NOT_FOUND, f"Model '{model_id}' tidak ada di registry")
    if not ml_available():
        return error_response(409, ErrorCode.MODEL_NOT_INSTALLED, "Paket ML belum terpasang.")
    if mm.state(model_id).downloading:
        return mm.state(model_id).model_dump()

    async def run() -> None:
        try:
            await asyncio.to_thread(mm.download, model_id)
        except Exception:  # noqa: S110 — error disimpan di state model dan ditampilkan lewat GET /v1/models
            pass

    task = asyncio.create_task(run())
    request.app.state.background.add(task)
    task.add_done_callback(request.app.state.background.discard)
    await asyncio.sleep(0)
    return mm.state(model_id).model_dump()


@router.post("/models/{model_id}/verify", response_model=None)
async def verify_model(model_id: str, request: Request) -> JSONResponse | dict[str, Any]:
    if model_id not in REGISTRY:
        return error_response(404, ErrorCode.NOT_FOUND, f"Model '{model_id}' tidak ada di registry")
    try:
        bad = await asyncio.to_thread(_models(request).verify, model_id)
    except ModelUnavailable as exc:
        return error_response(409, ErrorCode.MODEL_NOT_INSTALLED, str(exc))
    return {"model_id": model_id, "ok": not bad, "mismatched_files": bad}


# --------------------------------------------------------------- citation
class VerifyCitationIn(CitationInput):
    config: PipelineConfig = Field(default_factory=PipelineConfig)


@router.post("/verify/citation", response_model=None)
async def verify_citation_endpoint(body: VerifyCitationIn, request: Request) -> JSONResponse | CitationResult:
    r = body.reference
    if not any([r.doi, r.title, r.raw]):
        return error_response(
            400, ErrorCode.VALIDATION_ERROR, "Isi minimal salah satu: doi, title, atau raw."
        )
    try:
        return await verify_citation(
            CitationInput(**body.model_dump(exclude={"config"})),
            body.config,
            MetadataVerifier(request.app.state.providers),
            _models(request),
        )
    except ModelUnavailable as exc:
        return error_response(409, ErrorCode.MODEL_NOT_INSTALLED, str(exc))


@router.delete("/models/{model_id}", response_model=None)
async def delete_model(model_id: str, request: Request) -> JSONResponse | dict[str, Any]:
    if model_id not in REGISTRY:
        return error_response(404, ErrorCode.NOT_FOUND, f"Model '{model_id}' tidak ada di registry")
    try:
        removed = await asyncio.to_thread(_models(request).delete, model_id)
    except RuntimeError as exc:
        return error_response(409, ErrorCode.VALIDATION_ERROR, str(exc))
    return {"model_id": model_id, "removed": removed}


# ------------------------------------------------------- document verification jobs
def _vm(request: Request) -> VerificationManager:
    v: VerificationManager = request.app.state.verify
    return v


def _vjob_404(job_id: str) -> JSONResponse:
    return error_response(
        404, ErrorCode.NOT_FOUND, f"Job verifikasi '{job_id}' tidak ditemukan (mungkin kedaluwarsa)"
    )


@router.post("/verify", status_code=202, response_model=None)
async def start_verify(body: VerifyRequest, request: Request) -> JSONResponse | VerifyJobStatus:
    try:
        job = _vm(request).start(body)
    except ModelUnavailable as exc:
        return error_response(409, ErrorCode.MODEL_NOT_INSTALLED, str(exc))
    except ValueError as exc:
        return error_response(400, ErrorCode.VALIDATION_ERROR, str(exc))
    return job.status()


@router.get("/verify/{job_id}", response_model=None)
async def verify_status(job_id: str, request: Request) -> JSONResponse | VerifyJobStatus:
    job = _vm(request).get(job_id)
    return _vjob_404(job_id) if job is None else job.status()


class VerifyResultsPage(BaseModel):
    status: VerifyJobStatus
    offset: int
    limit: int
    items: list[ItemResult]


@router.get("/verify/{job_id}/results", response_model=None)
async def verify_results(
    job_id: str, request: Request, offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=2000)
) -> JSONResponse | VerifyResultsPage:
    job = _vm(request).get(job_id)
    if job is None:
        return _vjob_404(job_id)
    items = job.ordered_results()
    return VerifyResultsPage(
        status=job.status(), offset=offset, limit=limit, items=items[offset : offset + limit]
    )


@router.get("/verify/{job_id}/report", response_model=None)
async def verify_report(
    job_id: str,
    request: Request,
    format: Literal["json", "csv", "html"] = Query("html"),
    lang: Literal["id", "en"] = Query("id"),
) -> Response:
    job = _vm(request).get(job_id)
    if job is None:
        return _vjob_404(job_id)
    if format == "csv":
        body, media, ext = to_csv(job).encode("utf-8-sig"), "text/csv; charset=utf-8", "csv"
    elif format == "json":
        import json

        body, media, ext = (
            json.dumps(to_json(job), ensure_ascii=False, indent=2).encode(),
            "application/json",
            "json",
        )
    else:
        body, media, ext = to_html(job, lang).encode(), "text/html; charset=utf-8", "html"
    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="citenalar-{job.id[:8]}.{ext}"'},
    )
