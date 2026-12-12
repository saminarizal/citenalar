"""Retrieval hibrida BM25 + dense (ExactVectorIndex) + RRF (HCV-RAG S4; ADR-0011).

Korpus evidence per sitasi kecil (puluhan–ribuan potongan), jadi pencarian vektor eksak
(perkalian matriks) cukup cepat dan menghindari konflik OpenMP torch × faiss di macOS (ADR-0011).
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any, Literal

from pydantic import BaseModel

from app.evidence_retrieval import EvidenceChunk
from app.semantic_verification import tokenize

RRF_K = 60
Mode = Literal["hybrid", "bm25", "dense"]


class BM25:
    """Okapi BM25 (k1=1.5, b=0.75), idf Lucene (selalu ≥ 0)."""

    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.docs = [tokenize(d) for d in docs]
        self.tf = [Counter(d) for d in self.docs]
        self.avgdl = (sum(len(d) for d in self.docs) / len(self.docs)) if self.docs else 0.0
        df: Counter[str] = Counter()
        for d in self.docs:
            df.update(set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, query: str) -> list[float]:
        q = tokenize(query)
        out = []
        for tf, d in zip(self.tf, self.docs, strict=True):
            dl = len(d) or 1
            s = 0.0
            for t in q:
                f = tf.get(t, 0)
                if f:
                    s += (
                        self.idf.get(t, 0.0)
                        * f
                        * (self.k1 + 1)
                        / (f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
                    )
            out.append(round(s, 6))
        return out


class ExactVectorIndex:
    """Indeks cosine eksak di atas vektor ter-normalisasi L2 (numpy)."""

    def __init__(self, vectors: Any) -> None:
        import numpy as np

        self.np = np
        self.vectors = np.asarray(vectors, dtype=np.float32)

    def search(self, query: Any, k: int) -> list[tuple[int, float]]:
        np = self.np
        if len(self.vectors) == 0:
            return []
        sims = self.vectors @ np.asarray(query, dtype=np.float32)
        k = min(k, len(sims))
        idx = np.argsort(-sims, kind="stable")[:k]
        return [(int(i), float(sims[i])) for i in idx]


class RetrievedEvidence(BaseModel):
    chunk: EvidenceChunk
    rank: int
    bm25: float
    bm25_rank: int
    dense: float | None = None
    dense_rank: int | None = None
    rrf: float


def _ranks(scores: list[float]) -> list[int]:
    order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))
    r = [0] * len(scores)
    for pos, i in enumerate(order, start=1):
        r[i] = pos
    return r


def retrieve(
    claim: str,
    chunks: list[EvidenceChunk],
    embedder: Any | None,
    k: int = 5,
    mode: Mode = "hybrid",
) -> list[RetrievedEvidence]:
    """Kembalikan top-k potongan. Tanpa embedder hanya BM25 (mode dense/hybrid → ValueError)."""
    if not chunks:
        return []
    texts = [c.text for c in chunks]
    bm = BM25(texts).scores(claim)
    bm_rank = _ranks(bm)
    dense: list[float] | None = None
    dense_rank: list[int] | None = None
    if mode in ("hybrid", "dense"):
        if embedder is None:
            raise ValueError("Retrieval dense membutuhkan model embedding.")
        vecs = _encode_query_passages(embedder, claim, texts)
        hits = ExactVectorIndex(vecs[1:]).search(vecs[0], len(texts))
        cal = getattr(embedder, "calibrate", None)
        dense = [0.0] * len(texts)
        for i, s in hits:
            dense[i] = round(cal(s) if cal else s, 6)
        dense_rank = _ranks(dense)
    fused: list[float] = []
    for i in range(len(texts)):
        s = 0.0
        if mode in ("hybrid", "bm25"):
            s += 1.0 / (RRF_K + bm_rank[i])
        if dense_rank is not None and mode in ("hybrid", "dense"):
            s += 1.0 / (RRF_K + dense_rank[i])
        fused.append(round(s, 6))
    order = sorted(range(len(texts)), key=lambda i: (-fused[i], i))[:k]
    return [
        RetrievedEvidence(
            chunk=chunks[i],
            rank=pos,
            bm25=bm[i],
            bm25_rank=bm_rank[i],
            dense=dense[i] if dense is not None else None,
            dense_rank=dense_rank[i] if dense_rank is not None else None,
            rrf=fused[i],
        )
        for pos, i in enumerate(order, start=1)
    ]


def _encode_query_passages(embedder: Any, query: str, passages: list[str]) -> Any:
    f = getattr(embedder, "encode_query_passages", None)
    return f(query, passages) if f else embedder.encode([query, *passages])


def max_retrieval_score(hits: list[RetrievedEvidence]) -> float | None:
    """Skor 0–1 untuk aturan R5: cosine dense terbaik (dipotong ke [0, 1]); None tanpa dense."""
    vals = [h.dense for h in hits if h.dense is not None]
    return round(max(0.0, min(1.0, max(vals))), 6) if vals else None
