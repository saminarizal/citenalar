"""Perangkat anotasi DS-SUPPORT (docs/15 §3 langkah 7, §5; guideline docs/25).

Alur pilot:
  candidates DOC… → annotate-export (satu CSV per anotator, buta terhadap model & anotator lain)
  → anotator mengisi kolom `label` → agreement (κ Cohen, α Krippendorff, matriks kebingungan,
  daftar ketidaksepakatan untuk adjudikasi) → adjudicate → dataset LabItem berlabel manusia.

Prinsip: model yang diuji tidak dipakai menentukan label (docs/15 §6); CSV tidak memuat prediksi model.
"""

from __future__ import annotations

import csv
import hashlib
import io
import random
from collections import Counter, defaultdict
from collections.abc import Iterable
from itertools import combinations
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.citation_extraction import extract
from app.document_processing import parse_document
from app.lab import LabItem
from app.metadata_verification import MetadataVerifier, ReferenceInput

LABELS = ["supported", "unsupported", "contradictory", "irrelevant", "insufficient_evidence"]
SKIP = "skip"  # item tidak layak (ekstraksi salah, bukan klaim) — dikeluarkan, tidak dihitung dalam κ
STATUS_OF = {
    "supported": "supported",
    "unsupported": "unsupported",
    "contradictory": "contradictory",
    "irrelevant": "irrelevant_citation",
    "insufficient_evidence": "insufficient_evidence",
}
CSV_COLUMNS = [
    "item_id",
    "claim",
    "context",
    "cited_reference",
    "evidence_abstract",
    "label",
    "confidence",
    "note",
]


class Candidate(BaseModel):
    """Pasangan klaim–referensi belum berlabel. Sengaja tanpa `ground_truth` agar tak bisa dievaluasi."""

    item_id: str
    document_id: str
    document_name: str
    claim_text: str
    citation_context: str | None = None
    reference_raw: str | None = None
    reference_title: str | None = None
    authors: list[str] = Field(default_factory=list)
    publication_year: str | int | None = None
    doi: str | None = None
    venue: str | None = None
    abstract: str | None = None
    abstract_source: list[str] = Field(default_factory=list)
    evidence_source_type: Literal["abstract"] = "abstract"
    source_group: str
    license: str | None = None


class CandidateReport(BaseModel):
    document: str
    claims: int
    pairs: int
    kept: int
    skipped: dict[str, int]


def _safe(v: Any) -> Any:
    # Cegah formula injection saat CSV dibuka di spreadsheet (sama dengan app.reporting)
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def _unsafe(v: str) -> str:
    return v[1:] if v[:2] in ("'=", "'+", "'-", "'@") else v


# -------------------------------------------------------------- candidates
async def candidates_from_document(
    data: bytes,
    name: str,
    verifier: MetadataVerifier,
    providers: list[str] | None = None,
    doc_license: str | None = None,
) -> tuple[list[Candidate], CandidateReport]:
    """Ekstrak pasangan klaim–referensi lalu ambil abstrak referensi (lingkup pilot: abstrak saja)."""
    doc = parse_document(data, name)
    ex = extract(doc)
    doc_id = "doc-" + hashlib.sha256(data).hexdigest()[:12]
    refs = {r.id: r for r in ex.references}
    meta_cache: dict[str, Any] = {}
    skipped: Counter[str] = Counter()
    out: list[Candidate] = []
    pairs = 0
    for c in ex.claims:
        for rid in c.reference_ids:
            pairs += 1
            r = refs.get(rid)
            if r is None:
                skipped["reference_missing"] += 1
                continue
            if rid not in meta_cache:
                meta_cache[rid] = await verifier.verify(
                    ReferenceInput(
                        raw=r.raw, doi=r.doi, title=r.title, authors=r.authors, year=r.year, venue=r.venue
                    ),
                    providers,
                )
            meta = meta_cache[rid]
            rec = meta.matched
            if meta.existence != "found" or rec is None:
                skipped["reference_not_found"] += 1
                continue
            if not rec.abstract:
                skipped["no_abstract"] += 1
                continue
            doi = rec.identifiers.doi or r.doi
            out.append(
                Candidate(
                    item_id=f"{doc_id}-{c.citation_id}-{rid}",
                    document_id=doc_id,
                    document_name=name,
                    claim_text=c.text,
                    citation_context=c.context,
                    reference_raw=r.raw,
                    reference_title=rec.title or r.title,
                    authors=[a.name for a in rec.authors] or r.authors,
                    publication_year=rec.year or r.year,
                    doi=doi,
                    venue=rec.venue or r.venue,
                    abstract=rec.abstract,
                    abstract_source=[rec.field_provenance.get("abstract", "?")],
                    source_group=f"doc:{doc_id}",
                    license=doc_license,
                )
            )
    return out, CandidateReport(
        document=name, claims=len(ex.claims), pairs=pairs, kept=len(out), skipped=dict(skipped)
    )


# ------------------------------------------------------------------ export
def export_csv(cands: Iterable[Candidate], annotator: str, seed: int = 13) -> str:
    """CSV buta untuk satu anotator: urutan diacak per anotator, tanpa prediksi model atau label lain."""
    rows = list(cands)
    rng = random.Random(f"{seed}:{annotator}")
    rng.shuffle(rows)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
    w.writeheader()
    for c in rows:
        ref = c.reference_raw or f"{', '.join(c.authors[:3])} ({c.publication_year}). {c.reference_title}"
        w.writerow(
            {
                "item_id": c.item_id,
                "claim": _safe(c.claim_text),
                "context": _safe(c.citation_context or ""),
                "cited_reference": _safe(ref),
                "evidence_abstract": _safe(c.abstract or ""),
                "label": "",
                "confidence": "",
                "note": "",
            }
        )
    return buf.getvalue()


class Annotation(BaseModel):
    item_id: str
    label: str
    confidence: int | None = None
    note: str | None = None


def read_annotations(text: str) -> tuple[dict[str, Annotation], list[str]]:
    """Baca CSV terisi. Mengembalikan (anotasi valid, galat). Baris tanpa label dilewati (belum diisi)."""
    out: dict[str, Annotation] = {}
    errors: list[str] = []
    for n, row in enumerate(csv.DictReader(io.StringIO(text.lstrip("﻿"))), start=2):
        iid = (row.get("item_id") or "").strip()
        label = (row.get("label") or "").strip().lower().replace(" ", "_")
        if not iid:
            errors.append(f"baris {n}: item_id kosong")
            continue
        if not label:
            continue
        if label not in (*LABELS, SKIP):
            errors.append(f"baris {n} ({iid}): label '{label}' tidak dikenal")
            continue
        if iid in out:
            errors.append(f"baris {n}: item_id {iid} ganda")
            continue
        conf_raw = (row.get("confidence") or "").strip()
        conf = int(conf_raw) if conf_raw.isdigit() and 1 <= int(conf_raw) <= 3 else None
        if conf_raw and conf is None:
            errors.append(f"baris {n} ({iid}): confidence harus 1–3")
        out[iid] = Annotation(
            item_id=iid, label=label, confidence=conf, note=_unsafe(row.get("note") or "") or None
        )
    return out, errors


# --------------------------------------------------------------- agreement
def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe == 1.0:
        return 1.0 if po == 1.0 else None  # tak terdefinisi: kedua anotator memakai satu label yang sama
    return round((po - pe) / (1 - pe), 4)


def krippendorff_alpha_nominal(units: list[list[str]]) -> float | None:
    """α nominal; unit dengan <2 nilai diabaikan (data hilang diperbolehkan)."""
    o: defaultdict[tuple[str, str], float] = defaultdict(float)
    for vals in units:
        m = len(vals)
        if m < 2:
            continue
        for i, j in ((i, j) for i in range(m) for j in range(m) if i != j):
            o[(vals[i], vals[j])] += 1 / (m - 1)
    nc: defaultdict[str, float] = defaultdict(float)
    for (c, _), v in o.items():
        nc[c] += v
    n = sum(nc.values())
    if n <= 1:
        return None
    d_o = sum(v for (c, k), v in o.items() if c != k) / n
    d_e = sum(nc[c] * nc[k] for c in nc for k in nc if c != k) / (n * (n - 1))
    if d_e == 0:
        return None
    return round(1 - d_o / d_e, 4)


class PairAgreement(BaseModel):
    annotators: tuple[str, str]
    n: int  # item yang dilabeli keduanya (tanpa skip)
    raw_agreement: float | None
    kappa: float | None
    kappa_ci95: tuple[float, float] | None
    confusion: dict[str, dict[str, int]]


class AgreementReport(BaseModel):
    annotators: list[str]
    items_total: int
    items_labelled_by_all: int
    skipped: dict[str, int]
    label_counts: dict[str, dict[str, int]]
    pairs: list[PairAgreement]
    alpha_nominal: float | None
    disagreements: list[dict[str, str]]
    target_kappa: float = 0.6
    note: str = "κ dilaporkan apa adanya; ambang kelayakan 0,6 (docs/15 §5) bukan jaminan kualitas label."


def _kappa_ci(a: list[str], b: list[str], seed: int = 13, n_boot: int = 1000) -> tuple[float, float] | None:
    if len(a) < 10:
        return None
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        idx = [rng.randrange(len(a)) for _ in range(len(a))]
        k = cohen_kappa([a[i] for i in idx], [b[i] for i in idx])
        if k is not None:
            vals.append(k)
    if len(vals) < n_boot // 2:
        return None
    vals.sort()
    return round(vals[int(0.025 * len(vals))], 4), round(vals[int(0.975 * len(vals)) - 1], 4)


def agreement(ann: dict[str, dict[str, Annotation]]) -> AgreementReport:
    names = sorted(ann)
    if len(names) < 2:
        raise ValueError("Butuh anotasi dari minimal dua anotator.")
    items = sorted(set().union(*(set(v) for v in ann.values())))
    skipped = {n: sum(a.label == SKIP for a in ann[n].values()) for n in names}
    pairs = []
    for x, y in combinations(names, 2):
        ids = [
            i for i in items if i in ann[x] and i in ann[y] and SKIP not in (ann[x][i].label, ann[y][i].label)
        ]
        a = [ann[x][i].label for i in ids]
        b = [ann[y][i].label for i in ids]
        conf: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for p, q in zip(a, b, strict=True):
            conf[p][q] += 1
        pairs.append(
            PairAgreement(
                annotators=(x, y),
                n=len(ids),
                raw_agreement=round(sum(p == q for p, q in zip(a, b, strict=True)) / len(ids), 4)
                if ids
                else None,
                kappa=cohen_kappa(a, b),
                kappa_ci95=_kappa_ci(a, b),
                confusion={k: dict(v) for k, v in conf.items()},
            )
        )
    units = [[ann[n][i].label for n in names if i in ann[n] and ann[n][i].label != SKIP] for i in items]
    disagreements = []
    for i in items:
        labels = {n: ann[n][i].label for n in names if i in ann[n]}
        if len(set(labels.values())) > 1:
            disagreements.append({"item_id": i, **labels})
    return AgreementReport(
        annotators=names,
        items_total=len(items),
        items_labelled_by_all=sum(all(i in ann[n] for n in names) for i in items),
        skipped=skipped,
        label_counts={n: dict(Counter(a.label for a in ann[n].values())) for n in names},
        pairs=pairs,
        alpha_nominal=krippendorff_alpha_nominal(units),
        disagreements=disagreements,
    )


# -------------------------------------------------------------- adjudicate
def adjudicate(
    cands: list[Candidate],
    ann: dict[str, dict[str, Annotation]],
    adjudication: dict[str, Annotation],
    split_of: dict[str, Literal["train", "val", "test"]] | None = None,
    dataset_version: str = "ds-support-pilot-0.1.0",
) -> tuple[list[LabItem], dict[str, int]]:
    """Label akhir: sepakat semua anotator → label itu; selain itu wajib ada di berkas adjudikasi.
    Item `skip` (oleh adjudikator, atau oleh semua anotator) dikeluarkan."""
    names = sorted(ann)
    stats: Counter[str] = Counter()
    out: list[LabItem] = []
    for c in cands:
        labels = [ann[n][c.item_id].label for n in names if c.item_id in ann[n]]
        if len(labels) < len(names):
            stats["incomplete"] += 1
            continue
        if c.item_id in adjudication:
            final, flag = adjudication[c.item_id].label, "adjudicated"
        elif len(set(labels)) == 1:
            final, flag = labels[0], "agreed"
        else:
            stats["needs_adjudication"] += 1
            continue
        if final == SKIP:
            stats["skipped"] += 1
            continue
        stats[flag] += 1
        split = (split_of or {}).get(c.source_group, _hash_split(c.source_group))
        out.append(
            LabItem.model_validate(
                {
                    "citation_id": c.item_id,
                    "document_id": c.document_id,
                    "claim_text": c.claim_text,
                    "citation_context": c.citation_context,
                    "reference_raw": c.reference_raw,
                    "reference_title": c.reference_title,
                    "authors": c.authors,
                    "publication_year": c.publication_year,
                    "doi": c.doi,
                    "venue": c.venue,
                    "abstract": c.abstract,
                    "evidence_source_type": "abstract",
                    "ground_truth": STATUS_OF[final],
                    "split": split,
                    "source_group": c.source_group,
                    "error_origin": "natural",
                    "dataset_version": dataset_version,
                    "license": c.license,
                    "annotation_source": "human",
                    "annotator_ids": names,
                    "agreement_flag": flag,
                    "annotation_labels": dict(zip(names, labels, strict=True)),
                }
            )
        )
    return out, dict(stats)


def _hash_split(group: str) -> Literal["val", "test"]:
    """Grouped split 50/50 per dokumen sumber (tanpa fine-tuning: val untuk ambang, test sekali uji)."""
    return "val" if int(hashlib.sha256(group.encode()).hexdigest(), 16) % 2 == 0 else "test"
