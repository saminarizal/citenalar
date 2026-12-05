"""Kemiripan semantik klaim ↔ publikasi (HCV-RAG S3) dan TF-IDF (baseline M2).

Kemiripan BUKAN bukti kebenaran: dipakai sebagai sinyal relevansi (R5) dan fitur baseline.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

_TOKEN = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")
STOPWORDS = frozenset(
    (
        "a an the and or of in on for to with by from as at is are was were be been being this that these "
        "those it its we our they their there here than then also such can may might into over under between "
        "among not no "
        # bahasa Indonesia
        "yang dan di ke dari pada untuk dengan oleh dalam adalah ini itu tersebut sebagai atau juga tidak"
    ).split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS and len(t) > 1]


class Embedder:
    """Sentence-Transformers dari direktori lokal (tanpa jaringan)."""

    def __init__(self, path: Path, tag: str) -> None:
        import os

        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        from sentence_transformers import SentenceTransformer

        from app.model_management import configure_threads, select_device

        configure_threads()
        self.device = select_device()
        self.model = SentenceTransformer(str(path), device=self.device)
        self.tag = tag

    def encode(self, texts: list[str], batch_size: int = 32) -> Any:
        """Vektor ter-normalisasi L2 (cosine = dot product). numpy array (n, d)."""
        return self.model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )

    def similarity(self, a: str, b: str) -> float:
        v = self.encode([a, b])
        return float((v[0] * v[1]).sum())


class TfidfModel:
    """TF-IDF sederhana (log-tf, smooth idf, L2). Di-fit pada korpus dokumen (mis. abstrak split train)."""

    def __init__(self) -> None:
        self.idf: dict[str, float] = {}
        self.n_docs = 0

    def fit(self, docs: list[str]) -> TfidfModel:
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(tokenize(d)))
        self.n_docs = len(docs)
        self.idf = {t: math.log((1 + self.n_docs) / (1 + c)) + 1.0 for t, c in df.items()}
        return self

    def vector(self, text: str) -> dict[str, float]:
        tf = Counter(tokenize(text))
        default_idf = math.log(1 + self.n_docs) + 1.0
        v = {t: (1 + math.log(c)) * self.idf.get(t, default_idf) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    def similarity(self, a: str, b: str) -> float:
        va, vb = self.vector(a), self.vector(b)
        if len(va) > len(vb):
            va, vb = vb, va
        return round(sum(x * vb.get(t, 0.0) for t, x in va.items()), 6)
