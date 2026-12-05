"""Experiment Lab (docs/15, docs/16): dataset, snapshot metadata, run metode, tuning, metrik.

Protokol yang ditegakkan kode ini:
- Ambang hanya di-tune pada split `val`; split `test` dijalankan dengan ambang beku.
- Metadata provider dibekukan dalam snapshot bertanggal agar semua metode melihat data yang sama.
- Setiap run menyimpan konfigurasi lengkap, hash dataset/snapshot, commit model, versi library,
  perangkat keras, seed, dan commit git — tanpa itu hasil tidak boleh dilaporkan.
- Mode `metadata_source="provided"` (support-only) memakai metadata dari dataset; selalu dilabeli
  dan hanya mengevaluasi tahap S3–S7, bukan existence/metadata.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import platform
import random
import shutil
import subprocess
import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.academic_retrieval.deduplication import UnifiedRecord
from app.academic_retrieval.metadata_normalizer import Author, Identifiers
from app.decision_engine import Decision, DecisionThresholds, SupportSignals, decide, decide_similarity
from app.evidence_retrieval import UserEvidence
from app.metadata_verification import MetadataVerification, MetadataVerifier, ReferenceInput
from app.model_management import ModelManager
from app.pipeline import CitationInput, Method, PipelineConfig, verify_citation
from app.semantic_verification import TfidfModel

STATUSES = [
    "supported",
    "unsupported",
    "contradictory",
    "invalid_metadata",
    "irrelevant_citation",
    "suspected_fabricated",
    "unverified",
    "insufficient_evidence",
]
ABSTAIN = {"unverified", "insufficient_evidence"}
Split = Literal["train", "val", "test"]


class LabItem(BaseModel):
    """Subset skema docs/15 §3 yang dibutuhkan runner; kolom lain dipertahankan (extra=allow)."""

    model_config = ConfigDict(extra="allow")

    citation_id: str
    document_id: str | None = None
    claim_text: str
    citation_context: str | None = None
    reference_raw: str | None = None
    reference_title: str | None = None
    authors: list[str] = Field(default_factory=list)
    publication_year: str | int | None = None
    doi: str | None = None
    venue: str | None = None
    abstract: str | None = None
    evidence_text: str | None = None
    evidence_source_type: Literal["abstract", "fulltext", "user_document"] | None = None
    ground_truth: str
    split: Split
    source_group: str
    error_origin: Literal["natural", "synthetic"] = "natural"
    dataset_version: str | None = None
    license: str | None = None

    def reference(self) -> ReferenceInput:
        return ReferenceInput(
            raw=self.reference_raw,
            doi=self.doi,
            title=self.reference_title,
            authors=self.authors,
            year=self.publication_year,
            venue=self.venue,
        )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_items(path: Path) -> list[LabItem]:
    items = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.strip():
            try:
                items.append(LabItem.model_validate_json(line))
            except ValueError as exc:
                raise ValueError(f"{path}:{n}: {exc}") from exc
    return items


def write_jsonl(path: Path, rows: Iterable[BaseModel | dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(
                (r.model_dump_json() if isinstance(r, BaseModel) else json.dumps(r, ensure_ascii=False))
                + "\n"
            )


# ----------------------------------------------------------------- validate
class ValidationReport(BaseModel):
    n: int
    errors: list[str]
    warnings: list[str]
    by_split: dict[str, dict[str, int]]
    group_leakage: dict[str, list[str]]


def validate_items(items: list[LabItem]) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    ids = Counter(i.citation_id for i in items)
    errors += [f"citation_id duplikat: {k} ({v}×)" for k, v in ids.items() if v > 1]
    errors += [
        f"{i.citation_id}: ground_truth '{i.ground_truth}' tidak dikenal"
        for i in items
        if i.ground_truth not in STATUSES
    ]
    by_split: dict[str, Counter[str]] = defaultdict(Counter)
    groups: dict[str, set[str]] = defaultdict(set)
    for i in items:
        by_split[i.split][i.ground_truth] += 1
        groups[i.source_group].add(i.split)
    leakage = {g: sorted(s) for g, s in groups.items() if len(s) > 1}
    if leakage:
        warnings.append(
            f"{len(leakage)} source_group muncul di >1 split (risiko kebocoran; docs/15 §9 grouped split)."
        )
    synthetic = sum(i.error_origin == "synthetic" for i in items)
    if synthetic:
        warnings.append(f"{synthetic} item sintetis — laporkan terpisah dari item natural.")
    return ValidationReport(
        n=len(items),
        errors=errors,
        warnings=warnings,
        by_split={k: dict(v) for k, v in by_split.items()},
        group_leakage=leakage,
    )


# ----------------------------------------------------------------- snapshot
class SnapshotRow(BaseModel):
    citation_id: str
    snapshot_at: str
    providers: list[str] | None
    metadata: MetadataVerification


async def build_snapshot(
    items: list[LabItem], verifier: MetadataVerifier, providers: list[str] | None, concurrency: int = 4
) -> list[SnapshotRow]:
    sem = asyncio.Semaphore(concurrency)

    async def one(i: LabItem) -> SnapshotRow:
        async with sem:
            meta = await verifier.verify(i.reference(), providers)
        return SnapshotRow(
            citation_id=i.citation_id,
            snapshot_at=datetime.now(UTC).isoformat(timespec="seconds"),
            providers=providers,
            metadata=meta,
        )

    return list(await asyncio.gather(*(one(i) for i in items)))


def load_snapshot(path: Path) -> dict[str, SnapshotRow]:
    rows = [
        SnapshotRow.model_validate_json(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()
    ]
    return {r.citation_id: r for r in rows}


def provided_metadata(i: LabItem) -> MetadataVerification:
    """Mode support-only: metadata dari dataset, diberi label `provided` (bukan hasil lookup)."""
    rec = UnifiedRecord(
        cluster_id=f"provided:{i.citation_id}",
        title=i.reference_title,
        authors=[Author(name=a) for a in i.authors],
        year=int(str(i.publication_year)[:4]) if str(i.publication_year or "")[:4].isdigit() else None,
        venue=i.venue,
        abstract=i.abstract if i.evidence_source_type in (None, "abstract") else None,
        abstract_available=bool(i.abstract),
        identifiers=Identifiers(doi=i.doi),
        sources=["dataset"],
        field_provenance={"abstract": "dataset"} if i.abstract else {},
    )
    return MetadataVerification(existence="found", coverage="full", match_method="provided", matched=rec)


# ---------------------------------------------------------------------- run
class Prediction(BaseModel):
    citation_id: str
    split: str
    error_origin: str
    gold: str
    pred: str
    decision: Decision
    metadata: MetadataVerification
    support: SupportSignals | None = None
    similarity: float | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    timings_ms: dict[str, int] = Field(default_factory=dict)


def m1_label(d: Decision, meta: MetadataVerification) -> str:
    """Pemetaan eksplisit M1 (docs/16 §2): referensi valid → supported* (batas bawah)."""
    if meta.existence == "found" and d.final_status == "insufficient_evidence":
        return "supported"
    return d.final_status


def environment_info(models: ModelManager | None) -> dict[str, Any]:
    import importlib.metadata as md

    import psutil

    libs: dict[str, str | None] = {}
    for pkg in ("torch", "transformers", "sentence-transformers", "numpy", "rapidfuzz", "httpx", "pydantic"):
        try:
            libs[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            libs[pkg] = None
    git = shutil.which("git")
    commit = None
    if git:
        try:
            out = subprocess.run(  # noqa: S603 — argumen statis, hanya membaca commit
                [git, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5, check=False
            )
            commit = out.stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            commit = None
    device = None
    if libs["torch"]:
        try:
            from app.model_management import select_device

            device = select_device()
        except Exception:  # informasi saja; perangkat tidak wajib terdeteksi
            device = None
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
        "device": device,
        "libraries": libs,
        "git_commit": commit,
    }


def set_seed(seed: int) -> None:
    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed)
    except ImportError:
        pass
    try:
        import torch

        torch.manual_seed(seed)
    except ImportError:
        pass


async def run_items(
    items: list[LabItem],
    cfg: PipelineConfig,
    verifier: MetadataVerifier,
    models: ModelManager,
    snapshot: dict[str, SnapshotRow] | None,
    metadata_source: Literal["snapshot", "provided"],
    tfidf_corpus: list[str] | None = None,
) -> list[Prediction]:
    tfidf = TfidfModel().fit(tfidf_corpus) if cfg.method == "M2" and tfidf_corpus else None
    out: list[Prediction] = []
    for i in items:
        if metadata_source == "provided":
            meta = provided_metadata(i)
        else:
            if snapshot is None or i.citation_id not in snapshot:
                raise ValueError(f"Snapshot tidak memuat {i.citation_id}; jalankan `lab snapshot` dulu.")
            meta = snapshot[i.citation_id].metadata
        ev = []
        if i.evidence_text:
            ev.append(
                UserEvidence(
                    text=i.evidence_text, label="dataset", source_type=i.evidence_source_type or "fulltext"
                )
            )
        res = await verify_citation(
            CitationInput(
                claim=i.claim_text, context=i.citation_context, reference=i.reference(), evidence_texts=ev
            ),
            cfg,
            verifier,
            models,
            tfidf=tfidf,
            metadata=meta,
        )
        pred = m1_label(res.decision, meta) if cfg.method == "M1" else res.decision.final_status
        out.append(
            Prediction(
                citation_id=i.citation_id,
                split=i.split,
                error_origin=i.error_origin,
                gold=i.ground_truth,
                pred=pred,
                decision=res.decision,
                metadata=meta,
                support=res.support,
                similarity=res.similarity,
                evidence_ids=[h.chunk.id for h in res.evidence],
                timings_ms=res.timings_ms,
            )
        )
    return out


# ------------------------------------------------------------------ metrics
class ClassMetrics(BaseModel):
    precision: float
    recall: float
    f1: float
    support: int


class Metrics(BaseModel):
    n: int
    accuracy: float
    macro_f1: float
    macro_f1_ci95: tuple[float, float] | None
    weighted_f1: float
    labels: list[str]
    per_class: dict[str, ClassMetrics]
    confusion: dict[str, dict[str, int]]
    abstention_rate: float
    selective_accuracy: float | None  # akurasi pada item yang tidak diabstain
    note: str = "macro-F1 atas gabungan label gold ∪ prediksi; CI = bootstrap persentil (1.000 resample)."


def _f1(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def macro_f1(gold: Sequence[str], pred: Sequence[str]) -> float:
    labels = sorted(set(gold) | set(pred))
    if not labels:
        return 0.0
    fs = []
    for lab in labels:
        tp = sum(g == lab and p == lab for g, p in zip(gold, pred, strict=True))
        fp = sum(g != lab and p == lab for g, p in zip(gold, pred, strict=True))
        fn = sum(g == lab and p != lab for g, p in zip(gold, pred, strict=True))
        fs.append(_f1(tp, fp, fn)[2])
    return sum(fs) / len(fs)


def compute_metrics(gold: list[str], pred: list[str], seed: int = 13, n_boot: int = 1000) -> Metrics:
    n = len(gold)
    labels = [s for s in STATUSES if s in set(gold) | set(pred)]
    per: dict[str, ClassMetrics] = {}
    for lab in labels:
        tp = sum(g == lab and p == lab for g, p in zip(gold, pred, strict=True))
        fp = sum(g != lab and p == lab for g, p in zip(gold, pred, strict=True))
        fn = sum(g == lab and p != lab for g, p in zip(gold, pred, strict=True))
        p_, r_, f_ = _f1(tp, fp, fn)
        per[lab] = ClassMetrics(precision=round(p_, 4), recall=round(r_, 4), f1=round(f_, 4), support=tp + fn)
    conf = {g: {p: 0 for p in labels} for g in labels}
    for g, p in zip(gold, pred, strict=True):
        conf[g][p] += 1
    weighted = sum(per[lab].f1 * per[lab].support for lab in labels) / n if n else 0.0
    kept = [(g, p) for g, p in zip(gold, pred, strict=True) if p not in ABSTAIN]
    ci = None
    if n >= 2:
        rng = random.Random(seed)
        vals = []
        for _ in range(n_boot):
            idx = [rng.randrange(n) for _ in range(n)]
            vals.append(macro_f1([gold[i] for i in idx], [pred[i] for i in idx]))
        vals.sort()
        ci = (round(vals[int(0.025 * n_boot)], 4), round(vals[int(0.975 * n_boot) - 1], 4))
    return Metrics(
        n=n,
        accuracy=round(sum(g == p for g, p in zip(gold, pred, strict=True)) / n, 4) if n else 0.0,
        macro_f1=round(macro_f1(gold, pred), 4),
        macro_f1_ci95=ci,
        weighted_f1=round(weighted, 4),
        labels=labels,
        per_class=per,
        confusion=conf,
        abstention_rate=round(sum(p in ABSTAIN for p in pred) / n, 4) if n else 0.0,
        selective_accuracy=round(sum(g == p for g, p in kept) / len(kept), 4) if kept else None,
    )


# ------------------------------------------------------------------- tuning
class TuneResult(BaseModel):
    method: str
    objective: str = "macro_f1"
    split: str
    n: int
    best: dict[str, int | float | str]
    best_score: float
    grid_size: int
    dataset_sha256: str | None = None
    tuned_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


def _grid(lo: float, hi: float, step: float) -> list[float]:
    n = round((hi - lo) / step)
    return [round(lo + k * step, 4) for k in range(n + 1)]


def tune(preds: list[Prediction], method: Method, base: DecisionThresholds) -> TuneResult:
    """Pilih ambang yang memaksimalkan macro-F1 pada prediksi split val (sinyal sudah tersimpan)."""
    if any(p.split != "val" for p in preds):
        raise ValueError("Tuning hanya boleh memakai split 'val'.")
    gold = [p.gold for p in preds]
    best: tuple[float, dict[str, int | float | str]] = (-1.0, {})
    count = 0
    if method == "M1":
        # Kebijakan metadata (bukan ambang skor): seberapa berat kesalahan metadata sebelum INVALID_METADATA,
        # dan berapa indikator untuk SUSPECTED_FABRICATED. Grid dimulai dari 2 karena CN-045 mewajibkan
        # ≥2 indikator (≥1 kuat); profil hasil tuning tidak boleh melanggar kriteria penerimaan produk.
        for sev in ("critical", "major", "minor"):
            for k in (2, 3):
                count += 1
                th = base.model_copy(
                    update={"invalid_metadata_min_severity": sev, "fabrication_min_indicators": k}
                )
                pred = [m1_label(decide(p.metadata, None, th), p.metadata) for p in preds]
                s = macro_f1(gold, pred)
                if s > best[0]:
                    best = (s, {"invalid_metadata_min_severity": sev, "fabrication_min_indicators": k})
    elif method in ("M2", "M3"):
        for tau in _grid(0.0, 1.0, 0.02):
            count += 1
            pred = [
                decide_similarity(
                    p.metadata,
                    p.similarity,
                    tau,
                    p.support.evidence_scope
                    if p.support
                    else ("abstract" if p.similarity is not None else "none"),
                    base,
                ).final_status
                for p in preds
            ]
            s = macro_f1(gold, pred)
            if s > best[0]:
                best = (s, {"similarity_threshold": tau})
    elif method in ("M6", "M7"):
        for te in _grid(0.3, 0.9, 0.05):
            for tc in _grid(0.3, 0.9, 0.05):
                for ta in (0.0, 0.05, 0.1, 0.2):
                    count += 1
                    th = base.model_copy(update={"tau_entail": te, "tau_contra": tc, "tau_abstain": ta})
                    pred = [decide(p.metadata, p.support, th).final_status for p in preds]
                    s = macro_f1(gold, pred)
                    if s > best[0]:
                        best = (s, {"tau_entail": te, "tau_contra": tc, "tau_abstain": ta})
    else:
        raise ValueError(f"Metode {method} tidak memiliki ambang yang di-tune.")
    return TuneResult(
        method=method, split="val", n=len(preds), best=best[1], best_score=round(best[0], 4), grid_size=count
    )


# ----------------------------------------------------------------- compare
def mcnemar_exact(a_correct: list[bool], b_correct: list[bool]) -> tuple[int, int, float]:
    """(b01, b10, p dua sisi) — uji binomial eksak pada pasangan diskordan."""
    b01 = sum((not a) and b for a, b in zip(a_correct, b_correct, strict=True))
    b10 = sum(a and (not b) for a, b in zip(a_correct, b_correct, strict=True))
    n = b01 + b10
    if n == 0:
        return b01, b10, 1.0
    k = min(b01, b10)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return b01, b10, min(1.0, 2 * p)


def holm(pvals: dict[str, float]) -> dict[str, float]:
    order = sorted(pvals, key=lambda k: pvals[k])
    m = len(order)
    out: dict[str, float] = {}
    running = 0.0
    for rank, k in enumerate(order):
        adj = min(1.0, (m - rank) * pvals[k])
        running = max(running, adj)
        out[k] = round(running, 6)
    return out


def paired_bootstrap_diff(
    gold: list[str], a: list[str], b: list[str], seed: int = 13, n_boot: int = 1000
) -> tuple[float, tuple[float, float]]:
    rng = random.Random(seed)
    n = len(gold)
    diffs = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        g = [gold[i] for i in idx]
        diffs.append(macro_f1(g, [b[i] for i in idx]) - macro_f1(g, [a[i] for i in idx]))
    diffs.sort()
    return round(macro_f1(gold, b) - macro_f1(gold, a), 4), (
        round(diffs[int(0.025 * n_boot)], 4),
        round(diffs[int(0.975 * n_boot) - 1], 4),
    )


def now_id(method: str) -> str:
    return f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{method}"


def elapsed(t0: float) -> float:
    return round(time.perf_counter() - t0, 2)
