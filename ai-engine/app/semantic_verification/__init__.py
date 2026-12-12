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
    """Sentence-Transformers dari direktori lokal (tanpa jaringan).

    `encode` = teks sumber (passage), `encode_queries` = klaim/kalimat yang dicari buktinya. Model seperti e5
    meminta awalan berbeda untuk keduanya; untuk MiniLM awalannya kosong. `calibrate` memetakan skor kosinus
    model ini ke skala MiniLM (lihat ModelSpec.score_map), supaya ambang yang sama tetap bermakna.
    """

    def __init__(self, path: Path, tag: str, spec: Any | None = None) -> None:
        import os

        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        from sentence_transformers import SentenceTransformer

        from app.model_management import configure_threads, select_device

        configure_threads()
        self.device = select_device()
        self.model = SentenceTransformer(str(path), device=self.device)
        self.spec = spec
        self.query_prefix: str = getattr(spec, "query_prefix", "") or ""
        self.passage_prefix: str = getattr(spec, "passage_prefix", "") or ""
        max_len = getattr(spec, "max_seq_length", None)
        if max_len:
            self.model.max_seq_length = int(max_len)
        self.tag = tag

    def _encode(self, texts: list[str], batch_size: int) -> Any:
        return self.model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )

    def encode(self, texts: list[str], batch_size: int = 32) -> Any:
        """Vektor ter-normalisasi L2 (cosine = dot product) untuk teks sumber. numpy array (n, d)."""
        p = self.passage_prefix
        return self._encode([p + t for t in texts] if p else texts, batch_size)

    def encode_queries(self, texts: list[str], batch_size: int = 32) -> Any:
        p = self.query_prefix
        return self._encode([p + t for t in texts] if p else texts, batch_size)

    def encode_query_passages(self, query: str, passages: list[str], batch_size: int = 32) -> Any:
        """Baris 0 = kueri, baris 1.. = sumber (bentuk yang sama dengan encode([query, *passages]))."""
        import numpy as np

        if not self.query_prefix and not self.passage_prefix:
            return self._encode([query, *passages], batch_size)
        q = self.encode_queries([query], batch_size)
        if not passages:
            return q
        return np.vstack([q, self.encode(passages, batch_size)])

    def calibrate(self, score: float) -> float:
        if self.spec is None:
            return score
        from app.model_management import map_score

        return map_score(self.spec, score)

    def similarity(self, a: str, b: str) -> float:
        """Kemiripan kueri `a` dengan teks sumber `b`, pada skala MiniLM."""
        v = self.encode_query_passages(a, [b])
        return self.calibrate(float((v[0] * v[1]).sum()))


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
