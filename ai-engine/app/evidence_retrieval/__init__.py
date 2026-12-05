"""Akuisisi & pemotongan evidence (HCV-RAG S4 input; docs/14 §4).

Urutan sumber: (1) dokumen yang diberikan pengguna untuk referensi itu, (2) full-text OA legal
(belum diimplementasikan — direncanakan: PMC OA via E-utilities, `openAccessPdf` S2/OpenAlex),
(3) abstrak dari provider. Tidak ada paywall bypass. Setiap potongan menyimpan asal-usulnya.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.academic_retrieval.deduplication import UnifiedRecord
from app.document_processing import split_sentences

SourceType = Literal["abstract", "fulltext", "user_document"]


class EvidenceChunk(BaseModel):
    id: str
    text: str
    source_type: SourceType
    doi: str | None = None
    url: str | None = None
    section: str | None = None
    page: int | None = None
    source_provider: str | None = None
    retrieved_at: str | None = None
    label: str | None = None


class UserEvidence(BaseModel):
    text: str = Field(max_length=500_000)
    label: str | None = None
    source_type: Literal["user_document", "fulltext", "abstract"] = "user_document"


def windows(sentences: list[str], size: int = 3, stride: int = 2) -> list[str]:
    if not sentences:
        return []
    if len(sentences) <= size:
        return [" ".join(sentences)]
    out: list[str] = []
    for i in range(0, len(sentences), stride):
        w = sentences[i : i + size]
        if len(w) < 2 and out:
            break
        out.append(" ".join(w))
        if i + size >= len(sentences):
            break
    return out


def chunks_from_record(rec: UnifiedRecord | None, size: int = 3, stride: int = 2) -> list[EvidenceChunk]:
    if rec is None or not rec.abstract:
        return []
    sents = split_sentences(rec.abstract)
    prov = rec.field_provenance.get("abstract")
    retrieved = next((m.retrieved_at for m in rec.members if m.provider == prov), None)
    return [
        EvidenceChunk(
            id=f"abs{i + 1}",
            text=t,
            source_type="abstract",
            doi=rec.identifiers.doi,
            url=rec.source_url,
            section="abstract",
            source_provider=prov,
            retrieved_at=retrieved,
        )
        for i, t in enumerate(windows(sents, size, stride))
    ]


def chunks_from_user(
    items: list[UserEvidence], doi: str | None, size: int = 3, stride: int = 2
) -> list[EvidenceChunk]:
    out: list[EvidenceChunk] = []
    for j, it in enumerate(items):
        paragraphs = [p for p in it.text.replace("\r\n", "\n").split("\n\n") if p.strip()]
        for para in paragraphs:
            for t in windows(split_sentences(" ".join(para.split())), size, stride):
                out.append(
                    EvidenceChunk(
                        id=f"u{j + 1}.{len(out) + 1}",
                        text=t,
                        source_type=it.source_type,
                        doi=doi,
                        label=it.label,
                    )
                )
    return out


def evidence_scope(chunks: list[EvidenceChunk]) -> Literal["none", "abstract", "fulltext", "user_document"]:
    kinds = {c.source_type for c in chunks}
    if "user_document" in kinds:
        return "user_document"
    if "fulltext" in kinds:
        return "fulltext"
    if "abstract" in kinds:
        return "abstract"
    return "none"
