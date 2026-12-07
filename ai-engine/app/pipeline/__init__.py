"""Pipeline verifikasi sitasi HCV-RAG dan baseline (docs/14, docs/16 §2).

Satu implementasi untuk produk dan Lab (docs/04): metode dipilih lewat konfigurasi.
- M1 metadata saja · M2 metadata + TF-IDF · M3 metadata + SBERT
- M6 metadata + relevansi + NLI dengan premis = abstrak utuh (tanpa retrieval)
- M7 HCV-RAG penuh: metadata + relevansi + retrieval hibrida + NLI + decision engine
Ablasi retrieval (`retrieval=bm25|dense|hybrid`) tersedia untuk M7.
"""

from __future__ import annotations

import asyncio
import time
from typing import Literal

from pydantic import BaseModel, Field

from app.decision_engine import Decision, DecisionThresholds, SupportSignals, decide, decide_similarity
from app.evidence_retrieval import (
    EvidenceChunk,
    UserEvidence,
    chunks_from_record,
    chunks_from_user,
    evidence_scope,
)
from app.explainability import Explanation, explain
from app.hybrid_retrieval import RetrievedEvidence, max_retrieval_score, retrieve
from app.metadata_verification import MetadataVerification, MetadataVerifier, ReferenceInput
from app.model_management import ModelManager
from app.nli import NLIAggregate, aggregate
from app.semantic_verification import TfidfModel

Method = Literal["M1", "M2", "M3", "M6", "M7"]
NEEDS_EMBEDDING: frozenset[str] = frozenset({"M3", "M6", "M7"})
NEEDS_NLI: frozenset[str] = frozenset({"M6", "M7"})


class PipelineConfig(BaseModel):
    method: Method = "M7"
    providers: list[str] | None = None
    top_k: int = Field(default=5, ge=1, le=50)
    retrieval: Literal["hybrid", "bm25", "dense"] = "hybrid"
    embedding_model: str | None = None
    nli_model: str | None = None
    thresholds: DecisionThresholds = Field(default_factory=DecisionThresholds)
    # τ baseline M2/M3 — placeholder sampai di-tune pada validation split (Lab)
    similarity_threshold: float | None = None
    lang: Literal["id", "en"] = "id"


class CitationInput(BaseModel):
    claim: str = Field(min_length=3, max_length=5000)
    context: str | None = Field(default=None, max_length=20000)
    reference: ReferenceInput
    evidence_texts: list[UserEvidence] = Field(default_factory=list, max_length=20)


class CitationResult(BaseModel):
    method: Method
    claim: str
    metadata: MetadataVerification
    evidence: list[RetrievedEvidence] = Field(default_factory=list)
    support: SupportSignals | None = None
    nli: NLIAggregate | None = None
    similarity: float | None = None
    decision: Decision
    explanation: Explanation
    models: dict[str, str] = Field(default_factory=dict)
    timings_ms: dict[str, int] = Field(default_factory=dict)


DEFAULT_SIM_TAU = {"M2": 0.20, "M3": 0.50}


def _record_text(meta: MetadataVerification) -> str | None:
    r = meta.matched
    if r is None:
        return None
    parts = [p for p in (r.title, r.abstract) if p]
    return " ".join(parts) or None


async def verify_citation(
    inp: CitationInput,
    cfg: PipelineConfig,
    verifier: MetadataVerifier,
    models: ModelManager,
    tfidf: TfidfModel | None = None,
    metadata: MetadataVerification | None = None,
) -> CitationResult:
    """`metadata` boleh diberikan (cache Lab) agar tahap S2 tidak diulang lintas metode."""
    t: dict[str, int] = {}
    t0 = time.perf_counter()
    meta = metadata or await verifier.verify(inp.reference, cfg.providers)
    t["metadata"] = int((time.perf_counter() - t0) * 1000)
    found = meta.existence == "found"
    chunks: list[EvidenceChunk] = []
    if found:
        chunks = chunks_from_user(inp.evidence_texts, meta.matched.identifiers.doi if meta.matched else None)
        chunks += chunks_from_record(meta.matched)
    scope = evidence_scope(chunks)
    res_models: dict[str, str] = {}

    if cfg.method == "M1":
        d = decide(meta, None, cfg.thresholds)
        return CitationResult(
            method="M1",
            claim=inp.claim,
            metadata=meta,
            decision=d,
            explanation=explain(d, meta, None, cfg.lang),
            timings_ms=t,
        )

    if cfg.method in ("M2", "M3"):
        text = _record_text(meta) if found else None
        if inp.evidence_texts and found:
            text = " ".join([text or "", *[e.text for e in inp.evidence_texts]]).strip()
        sim: float | None = None
        t1 = time.perf_counter()
        if text:
            if cfg.method == "M2":
                model = tfidf or TfidfModel().fit([text])
                sim = model.similarity(inp.claim, text)
                res_models["tfidf"] = f"tfidf(n_docs={model.n_docs})"
            else:
                emb = models.embedder(cfg.embedding_model)
                sim = await asyncio.to_thread(emb.similarity, inp.claim, text)
                res_models["embedding"] = emb.tag
        t["similarity"] = int((time.perf_counter() - t1) * 1000)
        tau = (
            cfg.similarity_threshold if cfg.similarity_threshold is not None else DEFAULT_SIM_TAU[cfg.method]
        )
        d = decide_similarity(
            meta,
            sim,
            tau,
            scope if text else "none",
            cfg.thresholds,
            "tfidf" if cfg.method == "M2" else "sbert",
        )
        return CitationResult(
            method=cfg.method,
            claim=inp.claim,
            metadata=meta,
            similarity=sim,
            decision=d,
            explanation=explain(d, meta, None, cfg.lang),
            models=res_models,
            timings_ms=t,
        )

    # M6 / M7
    support: SupportSignals | None = None
    nli_agg: NLIAggregate | None = None
    hits: list[RetrievedEvidence] = []
    if found and chunks:
        emb = models.embedder(cfg.embedding_model)
        nli_for = getattr(models, "nli_for", None)
        nli = nli_for(inp.claim, cfg.nli_model) if nli_for else models.nli(cfg.nli_model)
        res_models.update({"embedding": emb.tag, "nli": nli.tag})
        rec_text = _record_text(meta) or ""
        t1 = time.perf_counter()
        relevance = await asyncio.to_thread(emb.similarity, inp.claim, rec_text) if rec_text else None
        t["relevance"] = int((time.perf_counter() - t1) * 1000)
        t2 = time.perf_counter()
        if cfg.method == "M6":
            whole = " ".join(c.text for c in chunks)  # premis = abstrak/dokumen utuh (dipotong 512 token)
            premises = [whole]
            hits = []
            max_ret = None
        else:
            hits = await asyncio.to_thread(retrieve, inp.claim, chunks, emb, cfg.top_k, cfg.retrieval)
            premises = [h.chunk.text for h in hits]
            max_ret = max_retrieval_score(hits)
        t["retrieval"] = int((time.perf_counter() - t2) * 1000)
        t3 = time.perf_counter()
        scores = await asyncio.to_thread(nli.predict, premises, inp.claim)
        nli_agg = aggregate(scores)
        t["nli"] = int((time.perf_counter() - t3) * 1000)
        support = SupportSignals(
            evidence_scope=scope,
            evidence_count=len(premises),
            relevance=round(relevance, 6) if relevance is not None else None,
            max_retrieval_score=max_ret,
            entail=nli_agg.entail,
            neutral=nli_agg.neutral,
            contradict=nli_agg.contradict,
            models=res_models,
        )
    d = decide(meta, support, cfg.thresholds)
    t["total"] = int((time.perf_counter() - t0) * 1000)
    return CitationResult(
        method=cfg.method,
        claim=inp.claim,
        metadata=meta,
        evidence=hits,
        support=support,
        nli=nli_agg,
        decision=d,
        explanation=explain(d, meta, support, cfg.lang),
        models=res_models,
        timings_ms=t,
    )
