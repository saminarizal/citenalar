"""Kalibrasi skala skor model embedding kandidat terhadap all-MiniLM-L6-v2 (Lab, docs/16).

Masalah: ambang relevansi (tau_irrelevant 0,25, tau_retrieval 0,30) dan ambang keselarasan paragraf
disetel pada skor kosinus MiniLM. Model lain punya sebaran skor berbeda (e5, misalnya, jarang di bawah
0,7), jadi ambang yang sama tidak bermakna.

Cara: pada split val, susun pasangan (klaim, judul+abstrak) yang relevan (dokumen yang memang dikutip) dan
pasangan acak (klaim dengan dokumen dari kelompok sumber lain). Hitung skor MiniLM dan skor kandidat untuk
semua pasangan, lalu cocokkan kuantilnya (quantile matching) → titik [skor_kandidat, skor_minilm].
Pemetaan monoton, jadi urutan (dan daya pisah) kandidat tidak berubah; hanya skalanya yang disamakan.

Evaluasi di split test (sekali): AUC relevan vs acak (skor mentah), dan pada ambang 0,25 setelah pemetaan:
- fir = proporsi pasangan RELEVAN yang jatuh di bawah ambang (salah dianggap tidak relevan; makin kecil
  makin baik)
- det = proporsi pasangan ACAK yang jatuh di bawah ambang (benar dianggap tidak relevan; makin besar makin
  baik)
Pasangan acak hanya pendekatan "sitasi tidak relevan"; data SciFact berbahasa Inggris (lihat batasan di
laporan).

"""

from __future__ import annotations

import random
from typing import Any

from app.lab import LabItem

QUANTILES = [i / 20 for i in range(21)]
REFERENCE = "minilm-l6-v2"


def _text(i: LabItem) -> str:
    return " ".join(p for p in (i.reference_title, i.abstract) if p)


def build_pairs(items: list[LabItem], seed: int = 13) -> list[tuple[str, str, int]]:
    """(klaim, teks, label) dengan label 1 = relevan, 0 = acak dari kelompok sumber lain."""
    rng = random.Random(seed)
    usable = [i for i in items if i.abstract]
    docs: dict[str, str] = {}
    for i in usable:
        docs.setdefault(i.source_group, _text(i))
    groups = sorted(docs)
    out: list[tuple[str, str, int]] = []
    seen: set[tuple[str, str]] = set()
    for i in usable:
        key = (i.claim_text, i.source_group)
        if key in seen:
            continue
        seen.add(key)
        out.append((i.claim_text, docs[i.source_group], 1))
        if len(groups) > 1:
            g = i.source_group
            while g == i.source_group:
                g = rng.choice(groups)
            out.append((i.claim_text, docs[g], 0))
    return out


def raw_scores(emb: Any, pairs: list[tuple[str, str, int]]) -> list[float]:
    """Kosinus mentah (tanpa pemetaan), kueri = klaim, sumber = judul+abstrak."""
    import numpy as np

    claims = sorted({c for c, _, _ in pairs})
    texts = sorted({t for _, t, _ in pairs})
    q = emb.encode_queries(claims) if hasattr(emb, "encode_queries") else emb.encode(claims)
    p = emb.encode(texts)
    qi = {c: k for k, c in enumerate(claims)}
    pi = {t: k for k, t in enumerate(texts)}
    return [round(float(np.dot(q[qi[c]], p[pi[t]])), 6) for c, t, _ in pairs]


def _quantile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    pos = q * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def fit_map(cand: list[float], ref: list[float]) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for q in QUANTILES:
        x, y = round(_quantile(cand, q), 4), round(_quantile(ref, q), 4)
        if pts and x <= pts[-1][0]:
            continue
        pts.append((x, y))
    return pts


def auc(scores: list[float], labels: list[int]) -> float:
    pos = [s for s, y in zip(scores, labels, strict=True) if y == 1]
    neg = [s for s, y in zip(scores, labels, strict=True) if y == 0]
    if not pos or not neg:
        return float("nan")
    wins = 0.0
    for p in pos:
        for n in neg:
            wins += 1.0 if p > n else 0.5 if p == n else 0.0
    return round(wins / (len(pos) * len(neg)), 4)


def rates(scores: list[float], labels: list[int], tau: float) -> dict[str, float]:
    rel = [s for s, y in zip(scores, labels, strict=True) if y == 1]
    rnd = [s for s, y in zip(scores, labels, strict=True) if y == 0]
    return {
        "fir": round(sum(s < tau for s in rel) / len(rel), 4) if rel else float("nan"),
        "det": round(sum(s < tau for s in rnd) / len(rnd), 4) if rnd else float("nan"),
    }
