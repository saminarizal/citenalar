"""Deduplikasi bertingkat + penggabungan dengan provenance per field (FR-RES-03, CN-023).

Aturan (berurutan, tidak pernah menggabungkan dua DOI berbeda):
1. DOI ternormalisasi sama → satu klaster.
2. Identifier provider sama (PMID, PMCID, OpenAlex, S2, Scopus EID, arXiv) → satu klaster,
   kecuali kedua sisi sudah memiliki DOI berbeda (dicatat sebagai `doi_conflicts_blocked`).
3. Judul ternormalisasi (≥ 20 karakter) + tahun + nama belakang penulis pertama sama → satu klaster
   (dengan larangan DOI berbeda yang sama).
4. Judul identik di klaster berbeda (mis. DOI berbeda, tahun berbeda, preprint vs terbit) → TIDAK
   digabung; keduanya ditandai `possible_duplicates` untuk ditinjau pengguna.

Field hasil diambil dari sumber berprioritas tertinggi yang memiliki nilai; sumber dicatat di
`field_provenance`. Perbedaan nilai antar-sumber dicatat di `conflicts` (metadata_status=conflict).
Jumlah sitasi TIDAK digabung/dijumlahkan: satu entri per provider.

Skor relevansi = Reciprocal Rank Fusion (k=60) atas peringkat tiap provider, dinormalisasi ke 0-1.
Ini ukuran kesepakatan peringkat antar-sumber, bukan ukuran kebenaran atau kualitas.
"""

from __future__ import annotations

import hashlib
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.academic_retrieval.metadata_normalizer import (
    Author,
    CitationCount,
    EditorialNotice,
    Identifiers,
    ProviderSearchResult,
    Publication,
    normalize_doi,
    normalize_title,
)

RRF_K = 60
MIN_TITLE_KEY_LEN = 20
ID_FIELDS = ("pmid", "pmcid", "openalex", "s2", "scopus_eid", "arxiv")

# Urutan prioritas sumber per field. Sumber impor (import:*) dan yang tak dikenal berada di akhir.
_DEFAULT = ["crossref", "pubmed", "scopus", "openalex", "s2"]
PRIORITY: dict[str, list[str]] = {
    "title": _DEFAULT,
    "year": _DEFAULT,
    "venue": _DEFAULT,
    "publisher": ["crossref", "scopus", "openalex", "pubmed", "s2"],
    "issn": ["crossref", "openalex", "scopus", "pubmed", "s2"],
    "document_type": ["crossref", "openalex", "scopus", "pubmed", "s2"],
    "language": ["crossref", "pubmed", "openalex", "scopus", "s2"],
    # STANDARD view Scopus hanya memuat penulis pertama → diletakkan setelah sumber dengan daftar lengkap.
    "authors": ["crossref", "pubmed", "openalex", "s2", "scopus"],
    "abstract": ["pubmed", "openalex", "s2", "crossref", "scopus"],
    "source_url": ["crossref", "pubmed", "openalex", "scopus", "s2"],
}


class ClusterMember(BaseModel):
    provider: str
    provider_record_id: str | None = None
    rank: int | None = None
    title: str | None = None
    year: int | None = None
    doi: str | None = None
    retrieved_at: str


class FieldConflict(BaseModel):
    field: str
    values: dict[str, Any]


class UnifiedRecord(BaseModel):
    cluster_id: str
    title: str | None = None
    authors: list[Author] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    publisher: str | None = None
    issn: list[str] = Field(default_factory=list)
    document_type: str | None = None
    language: str | None = None
    abstract: str | None = None
    abstract_available: bool = False
    identifiers: Identifiers = Field(default_factory=Identifiers)
    citation_counts: list[CitationCount] = Field(default_factory=list)
    is_open_access: bool | None = None
    oa_url: str | None = None
    source_url: str | None = None
    sources: list[str] = Field(default_factory=list)
    members: list[ClusterMember] = Field(default_factory=list)
    field_provenance: dict[str, str] = Field(default_factory=dict)
    relevance_score: float | None = None
    metadata_status: Literal["single_source", "consistent", "conflict"] = "single_source"
    conflicts: list[FieldConflict] = Field(default_factory=list)
    possible_duplicates: list[str] = Field(default_factory=list)
    access_notes: list[str] = Field(default_factory=list)
    notices: list[EditorialNotice] = Field(default_factory=list)
    # True bila status retraksi sudah dicek di Crossref (anggota Crossref atau cek DOI terpisah)
    notices_checked: bool = False

    @property
    def retracted(self) -> bool:
        return any(n.type in ("retraction", "withdrawal") for n in self.notices)

    def citation_count(self, provider: str) -> int | None:
        for c in self.citation_counts:
            if c.provider == provider:
                return c.count
        return None


class DedupStats(BaseModel):
    input_records: int
    clusters: int
    merged_records: int
    possible_duplicate_pairs: int
    doi_conflicts_blocked: int
    dedup_enabled: bool


@dataclass
class _Rec:
    provider: str
    rank: int
    pub: Publication
    doi: str | None = None
    title_key: str = ""


@dataclass
class _UF:
    parent: list[int]
    doi: list[str | None]
    blocked: set[tuple[int, int]] = field(default_factory=set)

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return True
        da, db = self.doi[ra], self.doi[rb]
        if da and db and da != db:
            self.blocked.add((min(ra, rb), max(ra, rb)))
            return False
        lo, hi = min(ra, rb), max(ra, rb)
        self.parent[hi] = lo
        self.doi[lo] = da or db
        return True


def _fold(s: str) -> str:
    """Normalisasi untuk kunci: tanpa diakritik, huruf kecil, tanpa tanda baca."""
    decomposed = unicodedata.normalize("NFKD", s)
    return normalize_title("".join(c for c in decomposed if not unicodedata.combining(c)))


def first_author_key(authors: list[Author]) -> str | None:
    """Nama belakang penulis pertama, tahan terhadap 'LeCun Y.', 'Yann LeCun', 'LeCun, Yann'."""
    if not authors:
        return None
    a = authors[0]
    if a.family:
        toks = _fold(a.family).split()
        return toks[-1] if toks else None
    name = a.name.strip()
    if "," in name:
        toks = _fold(name.split(",", 1)[0]).split()
        return toks[-1] if toks else None
    raw = name.replace(".", ". ").split()
    while len(raw) > 1 and _is_initials(raw[-1]):
        raw.pop()
    while len(raw) > 1 and _is_initials(raw[0]):
        raw.pop(0)
    toks = _fold(" ".join(raw)).split()
    return toks[-1] if toks else None


def _is_initials(tok: str) -> bool:
    t = tok.replace(".", "").replace("-", "")
    return (0 < len(t) <= 2 and t.isupper()) or (tok.endswith(".") and len(t) <= 2)


def _rank_of(provider: str, order: list[str]) -> int:
    try:
        return order.index(provider)
    except ValueError:
        return len(order) + (1 if provider.startswith("import:") else 0)


def deduplicate(
    results: list[ProviderSearchResult], *, enabled: bool = True
) -> tuple[list[UnifiedRecord], DedupStats]:
    recs: list[_Rec] = []
    for res in results:
        for rank, pub in enumerate(res.items):
            r = _Rec(res.provider, rank, pub, doi=normalize_doi(pub.identifiers.doi))
            r.title_key = _fold(pub.title or "")
            recs.append(r)
    n = len(recs)
    uf = _UF(list(range(n)), [r.doi for r in recs])

    if enabled:
        # 1) DOI
        first: dict[str, int] = {}
        for i, r in enumerate(recs):
            if r.doi:
                if r.doi in first:
                    uf.union(first[r.doi], i)
                else:
                    first[r.doi] = i
        # 2) identifier provider
        for fname in ID_FIELDS:
            seen: dict[str, int] = {}
            for i, r in enumerate(recs):
                v = getattr(r.pub.identifiers, fname)
                if not v:
                    continue
                key = str(v).strip().lower()
                if key in seen:
                    uf.union(seen[key], i)
                else:
                    seen[key] = i
        # 3) judul + tahun + penulis pertama
        fuzzy: dict[tuple[str, int, str], int] = {}
        for i, r in enumerate(recs):
            fa = first_author_key(r.pub.authors)
            if len(r.title_key) < MIN_TITLE_KEY_LEN or r.pub.year is None or not fa:
                continue
            k = (r.title_key, r.pub.year, fa)
            if k in fuzzy:
                uf.union(fuzzy[k], i)
            else:
                fuzzy[k] = i

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        groups[uf.find(i)].append(i)

    records: list[tuple[int, UnifiedRecord]] = []
    used_ids: set[str] = set()
    for root, idxs in groups.items():
        rec = _merge([recs[i] for i in idxs])
        rec.cluster_id = _unique(_cluster_id(rec), used_ids)
        records.append((root, rec))

    _relevance(records, recs, groups)

    # 4) kemungkinan duplikat: judul identik di klaster berbeda + pasangan DOI yang diblokir
    pairs: set[tuple[str, str]] = set()
    if enabled:
        by_title: dict[str, list[UnifiedRecord]] = defaultdict(list)
        for _, rec in records:
            tk = _fold(rec.title or "")
            if len(tk) >= MIN_TITLE_KEY_LEN:
                by_title[tk].append(rec)
        for group in by_title.values():
            for a in group:
                for b in group:
                    if a is not b:
                        pairs.add((min(a.cluster_id, b.cluster_id), max(a.cluster_id, b.cluster_id)))
        root_to_rec = {root: rec for root, rec in records}
        for ra, rb in uf.blocked:
            ca, cb = root_to_rec.get(uf.find(ra)), root_to_rec.get(uf.find(rb))
            if ca is not None and cb is not None and ca is not cb:
                pairs.add((min(ca.cluster_id, cb.cluster_id), max(ca.cluster_id, cb.cluster_id)))
        by_id = {rec.cluster_id: rec for _, rec in records}
        for x, y in pairs:
            by_id[x].possible_duplicates.append(y)
            by_id[y].possible_duplicates.append(x)
        for rec in by_id.values():
            rec.possible_duplicates.sort()

    out = [rec for _, rec in records]
    out.sort(key=lambda r: (-(r.relevance_score or 0.0), r.cluster_id))
    stats = DedupStats(
        input_records=n,
        clusters=len(out),
        merged_records=n - len(out),
        possible_duplicate_pairs=len(pairs),
        doi_conflicts_blocked=len(uf.blocked),
        dedup_enabled=enabled,
    )
    return out, stats


def _pick(members: list[_Rec], fname: str, getter: Any) -> tuple[Any, str | None]:
    order = PRIORITY.get(fname, _DEFAULT)
    for m in sorted(members, key=lambda r: (_rank_of(r.provider, order), r.rank)):
        v = getter(m.pub)
        if v not in (None, "", []):
            return v, m.provider
    return None, None


_SCALARS: dict[str, Any] = {
    "title": lambda p: p.title,
    "year": lambda p: p.year,
    "venue": lambda p: p.venue,
    "publisher": lambda p: p.publisher,
    "issn": lambda p: p.issn,
    "document_type": lambda p: p.document_type,
    "language": lambda p: p.language,
    "authors": lambda p: p.authors,
    "abstract": lambda p: p.abstract,
    "source_url": lambda p: p.source_url,
}


def _merge(members: list[_Rec]) -> UnifiedRecord:
    rec = UnifiedRecord(cluster_id="")
    for fname, getter in _SCALARS.items():
        v, src = _pick(members, fname, getter)
        if src is not None:
            setattr(rec, fname, v)
            rec.field_provenance[fname] = src
    rec.abstract_available = rec.abstract is not None

    # identifier: nilai pertama per jenis; nilai berbeda → konflik
    ident: dict[str, Any] = {}
    for fname in ("doi", *ID_FIELDS):
        vals: dict[str, str] = {}
        for m in members:
            v = m.doi if fname == "doi" else getattr(m.pub.identifiers, fname)
            if v:
                vals.setdefault(m.provider, str(v))
        distinct = {v.lower() for v in vals.values()}
        if vals:
            ident[fname] = next(iter(vals.values()))
        if len(distinct) > 1:
            rec.conflicts.append(FieldConflict(field=f"identifiers.{fname}", values=vals))
    rec.identifiers = Identifiers(**ident)

    # konflik tahun & judul
    years = {m.provider: m.pub.year for m in members if m.pub.year is not None}
    if len(set(years.values())) > 1:
        rec.conflicts.append(FieldConflict(field="year", values=years))
    titles = {m.provider: m.pub.title for m in members if m.pub.title}
    if len({_fold(t) for t in titles.values()}) > 1:
        rec.conflicts.append(FieldConflict(field="title", values=titles))

    # sitasi: satu per provider, tidak dijumlahkan
    seen: set[str] = set()
    for m in sorted(members, key=lambda r: r.rank):
        c = m.pub.citation_count
        if c is not None and c.provider not in seen:
            rec.citation_counts.append(c)
            seen.add(c.provider)

    oa_values = {m.provider: m.pub.is_open_access for m in members if m.pub.is_open_access is not None}
    if any(oa_values.values()):
        rec.is_open_access = True
        rec.field_provenance["is_open_access"] = next(p for p, v in oa_values.items() if v)
    elif oa_values:
        rec.is_open_access = False
        rec.field_provenance["is_open_access"] = next(iter(oa_values))
    oa_url, src = _pick(members, "oa_url", lambda p: p.oa_url)
    if src:
        rec.oa_url = oa_url
        rec.field_provenance["oa_url"] = src

    seen_notice: set[tuple[str, str | None]] = set()
    for m in sorted(members, key=lambda r: r.rank):
        for n in m.pub.notices:
            if (n.type, n.notice_doi) not in seen_notice:
                seen_notice.add((n.type, n.notice_doi))
                rec.notices.append(n)

    rec.sources = sorted({m.provider for m in members})
    rec.access_notes = sorted({m.pub.access_note for m in members if m.pub.access_note})
    rec.members = [
        ClusterMember(
            provider=m.provider,
            provider_record_id=m.pub.provider_record_id,
            rank=m.rank,
            title=m.pub.title,
            year=m.pub.year,
            doi=m.doi,
            retrieved_at=m.pub.retrieved_at,
        )
        for m in sorted(members, key=lambda r: (r.provider, r.rank))
    ]
    if len(rec.sources) > 1:
        rec.metadata_status = "conflict" if rec.conflicts else "consistent"
    else:
        rec.metadata_status = "conflict" if rec.conflicts else "single_source"
    return rec


def _cluster_id(rec: UnifiedRecord) -> str:
    if rec.identifiers.doi:
        return f"doi:{rec.identifiers.doi}"
    for fname in ID_FIELDS:
        v = getattr(rec.identifiers, fname)
        if v:
            return f"{fname}:{str(v).lower()}"
    basis = f"{_fold(rec.title or '')}|{rec.year}|{first_author_key(rec.authors) or ''}"
    return "t:" + hashlib.sha1(basis.encode(), usedforsecurity=False).hexdigest()[:16]


def _unique(cid: str, used: set[str]) -> str:
    out, k = cid, 2
    while out in used:
        out = f"{cid}#{k}"
        k += 1
    used.add(out)
    return out


def _relevance(
    records: list[tuple[int, UnifiedRecord]], recs: list[_Rec], groups: dict[int, list[int]]
) -> None:
    raw: dict[int, float] = {}
    for root, idxs in groups.items():
        best: dict[str, int] = {}
        for i in idxs:
            r = recs[i]
            best[r.provider] = min(best.get(r.provider, r.rank), r.rank)
        raw[root] = sum(1.0 / (RRF_K + rank + 1) for rank in best.values())
    top = max(raw.values(), default=0.0)
    for root, rec in records:
        rec.relevance_score = round(raw[root] / top, 4) if top > 0 else None
