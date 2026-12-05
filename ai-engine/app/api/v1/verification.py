"""Dokumen & verifikasi (docs/08 §3): parse + ekstraksi sitasi, verifikasi referensi (S2 + keputusan)."""

from __future__ import annotations

import asyncio
import base64
import binascii
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from app.citation_extraction import ExtractionResult, extract
from app.config.settings import EngineSettings
from app.core.errors import ErrorCode, error_response
from app.decision_engine import Decision, decide
from app.document_processing import DocumentError, ParsedDocument, parse_document
from app.explainability import Explanation, explain
from app.metadata_verification import MetadataVerification, MetadataVerifier, ReferenceInput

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
