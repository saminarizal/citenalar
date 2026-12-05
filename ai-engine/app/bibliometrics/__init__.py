"""Bibliometrik dasar atas satu result set (FR-ANL-01/02).

Prinsip:
- Jumlah sitasi diambil dari SATU provider yang dipilih; tidak pernah dijumlahkan atau dicampur
  lintas provider. Record tanpa jumlah sitasi dari provider itu tidak ikut metrik sitasi, dan
  jumlahnya dilaporkan (`publications_with_citation_data`).
- Semua angka berlaku untuk result set ini saja (bukan profil penulis/jurnal resmi).

Definisi:
- h-index: h terbesar sehingga h publikasi masing-masing disitasi ≥ h kali.
- g-index (Egghe 2006): g terbesar sehingga g publikasi teratas bersama-sama disitasi ≥ g² kali;
  dibatasi jumlah publikasi (tanpa publikasi fiktif).
- i10-index: jumlah publikasi dengan ≥ 10 sitasi.
- cites/year = total sitasi ÷ (tahun acuan - tahun terbit paling awal + 1).
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from itertools import accumulate

from pydantic import BaseModel, Field


class BiblioRecord(BaseModel):
    title: str | None = None
    year: int | None = None
    venue: str | None = None
    sources: list[str] = Field(default_factory=list)
    citations: int | None = None  # dari provider terpilih saja
    ref: str | None = None  # cluster_id atau identifier lain


class CountItem(BaseModel):
    key: str
    count: int


class MostCited(BaseModel):
    ref: str | None
    title: str | None
    year: int | None
    citations: int


class BiblioMetrics(BaseModel):
    scope_note: str
    citation_source_provider: str
    reference_year: int
    total_publications: int
    publications_with_citation_data: int
    total_citations: int
    cites_per_paper: float | None
    cites_per_year: float | None
    years_span: int | None
    h_index: int
    g_index: int
    i10_index: int
    year_distribution: list[CountItem]
    unknown_year: int
    venue_distribution: list[CountItem]
    source_distribution: list[CountItem]
    most_cited: list[MostCited]


def h_index(counts: list[int]) -> int:
    c = sorted(counts, reverse=True)
    return sum(1 for i, v in enumerate(c, start=1) if v >= i)


def g_index(counts: list[int]) -> int:
    c = sorted(counts, reverse=True)
    g = 0
    for i, total in enumerate(accumulate(c), start=1):
        if total >= i * i:
            g = i
    return g


def compute(
    records: list[BiblioRecord],
    citation_source_provider: str,
    reference_year: int | None = None,
    top_n: int = 10,
) -> BiblioMetrics:
    ref_year = reference_year or datetime.now(UTC).year
    with_data = [r for r in records if r.citations is not None]
    counts = [r.citations for r in with_data if r.citations is not None]
    total = sum(counts)
    years = [r.year for r in with_data if r.year is not None]
    span = (ref_year - min(years) + 1) if years else None
    ycount = Counter(r.year for r in records if r.year is not None)
    vcount = Counter((r.venue or "").strip() for r in records if (r.venue or "").strip())
    scount = Counter(s for r in records for s in r.sources)
    top = sorted(with_data, key=lambda r: -(r.citations or 0))[:top_n]
    return BiblioMetrics(
        scope_note=(
            f"Dihitung dari result set ini ({len(records)} publikasi) dengan jumlah sitasi dari "
            f"{citation_source_provider} saja; bukan metrik resmi penulis atau jurnal. "
            f"{len(records) - len(with_data)} publikasi tanpa data sitasi {citation_source_provider} "
            "tidak ikut metrik sitasi."
        ),
        citation_source_provider=citation_source_provider,
        reference_year=ref_year,
        total_publications=len(records),
        publications_with_citation_data=len(with_data),
        total_citations=total,
        cites_per_paper=round(total / len(with_data), 2) if with_data else None,
        cites_per_year=round(total / span, 2) if span and span > 0 else None,
        years_span=span,
        h_index=h_index(counts),
        g_index=g_index(counts),
        i10_index=sum(1 for c in counts if c >= 10),
        year_distribution=[CountItem(key=str(y), count=n) for y, n in sorted(ycount.items())],
        unknown_year=sum(1 for r in records if r.year is None),
        venue_distribution=[CountItem(key=v, count=n) for v, n in vcount.most_common(15)],
        source_distribution=[CountItem(key=s, count=n) for s, n in sorted(scount.items())],
        most_cited=[
            MostCited(ref=r.ref, title=r.title, year=r.year, citations=r.citations or 0) for r in top
        ],
    )
