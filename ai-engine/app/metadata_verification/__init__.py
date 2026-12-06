"""Verifikasi keberadaan & metadata referensi lintas sumber (HCV-RAG S2, docs/14 §3 & §6).

Alur:
1. DOI dikutip → lookup paralel di provider yang dipilih. DOI yang ditemukan tapi judulnya jauh
   berbeda dari judul yang dikutip → indikator I2 (DOI milik karya lain), lalu cari judulnya.
2. Tanpa DOI / DOI tak ditemukan → pencarian judul paralel; kandidat dinilai dari kemiripan judul,
   tumpang tindih nama belakang penulis, dan selisih tahun.
3. Hanya teks mentah → Crossref `query.bibliographic` (dirancang untuk string sitasi mentah).

"Tidak ditemukan" hanya berarti tidak ditemukan di sumber yang menjawab. Bila tidak ada sumber yang
menjawab (offline/semua gagal), keberadaan = `unknown`, bukan `not_found`.
Semua ambang di `MetadataThresholds` adalah placeholder sampai ditetapkan dari validation set.
"""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from app.academic_retrieval.deduplication import UnifiedRecord, deduplicate, first_author_key
from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import (
    Author,
    ProviderSearchResult,
    Publication,
    SearchQuery,
    normalize_doi,
)
from app.academic_retrieval.notices import attach_notices
from app.academic_retrieval.providers.base_provider import BaseAcademicProvider, ProviderStatus
from app.academic_retrieval.registry import ProviderRegistry
from app.citation_extraction import ReferenceEntry, fold

DEFAULT_PROVIDERS = ("crossref", "openalex", "s2", "pubmed")
Severity = Literal["none", "minor", "major", "critical"]
_SEV_ORDER = {"none": 0, "minor": 1, "major": 2, "critical": 3}


class MetadataThresholds(BaseModel):
    """Profil ambang. `provisional=True` sampai dikalibrasi pada validation set (docs/16)."""

    profile: str = "default-v0"
    provisional: bool = True
    doi_title_min: float = 0.60  # DOI ditemukan tapi judul < ini → I2
    title_accept: float = 0.90  # kandidat judul diterima langsung
    title_accept_with_support: float = 0.80  # diterima bila penulis pertama/tahun cocok
    title_match: float = 0.95
    title_minor: float = 0.85
    venue_match: float = 0.85
    venue_minor: float = 0.60
    min_answering_for_absence: int = 2  # sumber yang menjawab sebelum "tidak ditemukan" jadi indikator
    timeout_s: float = 30.0


class ReferenceInput(BaseModel):
    raw: str | None = None
    doi: str | None = None
    title: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: str | int | None = None
    venue: str | None = None

    @classmethod
    def from_entry(cls, e: ReferenceEntry) -> ReferenceInput:
        return cls(raw=e.raw, doi=e.doi, title=e.title, authors=e.authors, year=e.year, venue=e.venue)

    def year_int(self) -> int | None:
        m = re.match(r"\d{4}", str(self.year or ""))
        return int(m.group(0)) if m else None


class FieldCheck(BaseModel):
    field: str
    cited: Any = None
    found: Any = None
    score: float | None = None
    status: Literal["match", "minor", "mismatch", "missing_cited", "missing_found"]


class Indicator(BaseModel):
    code: Literal["I1", "I2", "I3", "I4", "I5", "I6"]
    detail: str


class ProviderAttempt(BaseModel):
    provider: str
    operation: Literal["doi", "title_search", "raw_search"]
    outcome: Literal["found", "not_found", "error", "skipped"]
    detail: str | None = None
    error_code: str | None = None
    provider_status: str | None = None


class CandidateBrief(BaseModel):
    cluster_id: str
    title: str | None
    year: int | None
    first_author: str | None
    sources: list[str]
    score: float
    title_sim: float


class MetadataVerification(BaseModel):
    existence: Literal["found", "not_found", "unknown"]
    coverage: Literal["full", "partial", "none"]
    # "provided": metadata dari dataset Lab (mode support-only), bukan hasil lookup — selalu dilabeli
    match_method: Literal["doi", "title", "raw", "provided"] | None = None
    match_score: float | None = None
    matched: UnifiedRecord | None = None
    doi_resolves_to: UnifiedRecord | None = None  # bila I2: karya pemilik DOI yang dikutip
    fields: list[FieldCheck] = Field(default_factory=list)
    severity: Severity = "none"
    indicators: list[Indicator] = Field(default_factory=list)
    attempts: list[ProviderAttempt] = Field(default_factory=list)
    candidates: list[CandidateBrief] = Field(default_factory=list)
    checks_not_implemented: list[str] = Field(
        default_factory=lambda: ["I4 konsistensi penulis–venue–tahun", "I5 registry venue/ISSN"]
    )
    thresholds: MetadataThresholds = Field(default_factory=MetadataThresholds)
    verified_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


# ----------------------------------------------------------------------- scoring
def title_similarity(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    fa, fb = fold(a), fold(b)
    if not fa or not fb:
        return 0.0
    # token_sort: tak peka urutan tapi peka panjang (judul pendek generik tidak menang atas judul panjang)
    return round(fuzz.token_sort_ratio(fa, fb) / 100.0, 4)


def _surname_keys(names: list[str]) -> list[str]:
    out = []
    for n in names:
        k = first_author_key([Author(name=n)]) if n else None
        if k:
            out.append(k)
    return out


def author_overlap(cited: list[str], found: list[Author]) -> tuple[float | None, bool | None]:
    """(proporsi nama belakang yang dikutip yang ditemukan, apakah penulis pertama cocok)."""
    c = _surname_keys(cited)
    f = [k for k in (first_author_key([a]) for a in found) if k]
    if not c or not f:
        return None, None
    fs = set(f)
    return round(sum(1 for x in c if x in fs) / len(c), 4), c[0] == f[0]


def _candidate_score(
    ref: ReferenceInput, rec: UnifiedRecord
) -> tuple[float, float, float | None, int | None]:
    ts = title_similarity(ref.title, rec.title)
    ov, first_ok = author_overlap(ref.authors, rec.authors)
    y, fy = ref.year_int(), rec.year
    dy = abs(y - fy) if (y and fy) else None
    a_score = (0.5 * (ov or 0.0) + 0.5 * (1.0 if first_ok else 0.0)) if ov is not None else 0.5
    y_score = 0.5 if dy is None else (1.0 if dy == 0 else 0.7 if dy == 1 else 0.0)
    return round(0.6 * ts + 0.25 * a_score + 0.15 * y_score, 4), ts, ov, dy


def _accept(ts: float, ov: float | None, dy: int | None, th: MetadataThresholds) -> bool:
    if ts >= th.title_accept:
        return True
    support = (ov is not None and ov >= 0.5) or (dy is not None and dy <= 1)
    return ts >= th.title_accept_with_support and support


# --------------------------------------------------------------------- verifier
class MetadataVerifier:
    def __init__(self, registry: ProviderRegistry, thresholds: MetadataThresholds | None = None) -> None:
        self.registry = registry
        self.th = thresholds or MetadataThresholds()

    def _providers(self, ids: list[str] | None) -> list[BaseAcademicProvider]:
        out = []
        for pid in ids or list(DEFAULT_PROVIDERS):
            p = self.registry.get(pid)
            if p is not None and p.info.access_mode == "api":
                out.append(p)
        return out

    async def verify(self, ref: ReferenceInput, providers: list[str] | None = None) -> MetadataVerification:
        provs = self._providers(providers)
        attempts: list[ProviderAttempt] = []
        indicators: list[Indicator] = []
        result = MetadataVerification(existence="unknown", coverage="none", thresholds=self.th)
        doi = normalize_doi(ref.doi)

        matched: UnifiedRecord | None = None
        method: Literal["doi", "title", "raw"] | None = None

        if doi:
            pubs, doi_answered = await self._doi_lookup(provs, doi, attempts)
            if pubs:
                cluster = deduplicate([ProviderSearchResult(provider=p.provider, items=[p]) for p in pubs])[
                    0
                ][0]
                ts = title_similarity(ref.title, cluster.title) if ref.title else None
                if ts is not None and ts < self.th.doi_title_min:
                    result.doi_resolves_to = cluster
                    indicators.append(
                        Indicator(
                            code="I2",
                            detail=f"DOI {doi} terdaftar untuk karya lain: “{cluster.title}” "
                            f"(kemiripan judul {ts:.2f}).",
                        )
                    )
                else:
                    matched, method = cluster, "doi"
            elif doi_answered >= self.th.min_answering_for_absence:
                answered = sorted(
                    {a.provider for a in attempts if a.operation == "doi" and a.outcome == "not_found"}
                )
                indicators.append(
                    Indicator(code="I1", detail=f"DOI {doi} tidak ditemukan di {', '.join(answered)}.")
                )

        if matched is None and ref.title:
            cand, ans, briefs = await self._title_search(provs, ref, attempts)
            result.candidates = briefs
            if cand is not None:
                matched, method = cand, "title"
            elif ans >= self.th.min_answering_for_absence:
                answered = sorted(
                    {a.provider for a in attempts if a.operation == "title_search" and a.outcome != "error"}
                )
                indicators.append(
                    Indicator(
                        code="I3", detail=f"Judul tidak ditemukan di {', '.join(answered)} (pencarian fuzzy)."
                    )
                )
        elif matched is None and not ref.title and ref.raw and not doi:
            cand, briefs = await self._raw_search(provs, ref, attempts)
            result.candidates = briefs
            if cand is not None:
                matched, method = cand, "raw"

        indicators.extend(_heuristic_indicators(ref))
        answered_any = any(a.outcome in ("found", "not_found") for a in attempts)
        errored = any(a.outcome == "error" for a in attempts)
        result.coverage = "none" if not answered_any else ("partial" if errored else "full")
        result.attempts = attempts
        result.indicators = indicators
        if matched is not None:
            await attach_notices([matched], self.registry, self.th.timeout_s)
            result.existence = "found"
            result.matched, result.match_method = matched, method
            result.fields = _field_checks(ref, matched, self.th)
            result.match_score = _candidate_score(ref, matched)[0] if ref.title else None
        else:
            result.existence = "not_found" if answered_any else "unknown"
        result.severity = _severity(result)
        return result

    # ------------------------------------------------------------------ calls
    async def _call(self, coro: Any) -> Any:
        return await asyncio.wait_for(coro, self.th.timeout_s)

    async def _doi_lookup(
        self, provs: list[BaseAcademicProvider], doi: str, attempts: list[ProviderAttempt]
    ) -> tuple[list[Publication], int]:
        async def one(p: BaseAcademicProvider) -> Publication | None:
            if p.last_status == ProviderStatus.NOT_CONFIGURED:
                attempts.append(
                    ProviderAttempt(
                        provider=p.id, operation="doi", outcome="skipped", detail="belum dikonfigurasi"
                    )
                )
                return None
            try:
                found = await self._call(p.get_by_doi([doi]))
            except ProviderError as err:
                attempts.append(_err_attempt(p.id, "doi", err))
                return None
            except TimeoutError:
                attempts.append(
                    ProviderAttempt(provider=p.id, operation="doi", outcome="error", detail="timeout")
                )
                return None
            pub: Publication | None = found.get(doi)
            attempts.append(
                ProviderAttempt(provider=p.id, operation="doi", outcome="found" if pub else "not_found")
            )
            return pub

        res = await asyncio.gather(*(one(p) for p in provs))
        answered = sum(1 for a in attempts if a.operation == "doi" and a.outcome in ("found", "not_found"))
        return [r for r in res if r is not None], answered

    async def _title_search(
        self, provs: list[BaseAcademicProvider], ref: ReferenceInput, attempts: list[ProviderAttempt]
    ) -> tuple[UnifiedRecord | None, int, list[CandidateBrief]]:
        q = SearchQuery(title=ref.title, max_results=5)
        results = await self._search_all(provs, q, "title_search", attempts)
        cand, briefs = self._pick(ref, results)
        answered = sum(
            1 for a in attempts if a.operation == "title_search" and a.outcome in ("found", "not_found")
        )
        return cand, answered, briefs

    async def _raw_search(
        self, provs: list[BaseAcademicProvider], ref: ReferenceInput, attempts: list[ProviderAttempt]
    ) -> tuple[UnifiedRecord | None, list[CandidateBrief]]:
        cr = [p for p in provs if p.id == "crossref"]
        assert ref.raw is not None
        q = SearchQuery(title=ref.raw[:400], max_results=5)  # Crossref: judul → query.bibliographic
        results = await self._search_all(cr, q, "raw_search", attempts)
        # tanpa judul terstruktur: terima hanya bila judul kandidat muncul utuh di teks mentah
        clusters, _ = deduplicate(results)
        raw_f = f" {fold(ref.raw)} "
        for c in clusters:
            if c.title and len(fold(c.title)) >= 15 and f" {fold(c.title)} " in raw_f:
                return c, [_brief(c, 1.0, 1.0)]
        return None, [_brief(c, 0.0, 0.0) for c in clusters[:3]]

    async def _search_all(
        self,
        provs: list[BaseAcademicProvider],
        q: SearchQuery,
        op: Literal["title_search", "raw_search"],
        attempts: list[ProviderAttempt],
    ) -> list[ProviderSearchResult]:
        async def one(p: BaseAcademicProvider) -> ProviderSearchResult | None:
            if p.last_status == ProviderStatus.NOT_CONFIGURED:
                attempts.append(
                    ProviderAttempt(
                        provider=p.id, operation=op, outcome="skipped", detail="belum dikonfigurasi"
                    )
                )
                return None
            try:
                r: ProviderSearchResult = await self._call(p.search(q))
            except ProviderError as err:
                attempts.append(_err_attempt(p.id, op, err))
                return None
            except TimeoutError:
                attempts.append(
                    ProviderAttempt(provider=p.id, operation=op, outcome="error", detail="timeout")
                )
                return None
            attempts.append(
                ProviderAttempt(provider=p.id, operation=op, outcome="found" if r.items else "not_found")
            )
            return r

        res = await asyncio.gather(*(one(p) for p in provs))
        return [r for r in res if r is not None]

    def _pick(
        self, ref: ReferenceInput, results: list[ProviderSearchResult]
    ) -> tuple[UnifiedRecord | None, list[CandidateBrief]]:
        clusters, _ = deduplicate(results)
        scored = []
        for c in clusters:
            score, ts, ov, dy = _candidate_score(ref, c)
            scored.append((score, ts, ov, dy, c))
        scored.sort(key=lambda x: -x[0])
        briefs = [_brief(c, sc, ts) for sc, ts, _, _, c in scored[:3]]
        for _score, ts, ov, dy, c in scored:
            if _accept(ts, ov, dy, self.th):
                return c, briefs
        return None, briefs


def _brief(c: UnifiedRecord, score: float, ts: float) -> CandidateBrief:
    return CandidateBrief(
        cluster_id=c.cluster_id,
        title=c.title,
        year=c.year,
        first_author=c.authors[0].name if c.authors else None,
        sources=c.sources,
        score=score,
        title_sim=ts,
    )


def _err_attempt(
    pid: str, op: Literal["doi", "title_search", "raw_search"], err: ProviderError
) -> ProviderAttempt:
    return ProviderAttempt(
        provider=pid,
        operation=op,
        outcome="error",
        detail=err.message[:200],
        error_code=err.code.value,
        provider_status=err.status.value,
    )


# ------------------------------------------------------------------ field checks
def _field_checks(ref: ReferenceInput, rec: UnifiedRecord, th: MetadataThresholds) -> list[FieldCheck]:
    out: list[FieldCheck] = []
    cited_doi, found_doi = normalize_doi(ref.doi), rec.identifiers.doi
    if cited_doi and found_doi:
        out.append(
            FieldCheck(
                field="doi",
                cited=cited_doi,
                found=found_doi,
                status="match" if cited_doi == found_doi else "mismatch",
            )
        )
    elif cited_doi or found_doi:
        out.append(
            FieldCheck(
                field="doi",
                cited=cited_doi,
                found=found_doi,
                status="missing_cited" if not cited_doi else "missing_found",
            )
        )
    if ref.title:
        ts = title_similarity(ref.title, rec.title)
        st: Literal["match", "minor", "mismatch"] = (
            "match" if ts >= th.title_match else "minor" if ts >= th.title_minor else "mismatch"
        )
        out.append(FieldCheck(field="title", cited=ref.title, found=rec.title, score=ts, status=st))
    else:
        out.append(FieldCheck(field="title", found=rec.title, status="missing_cited"))
    ov, first_ok = author_overlap(ref.authors, rec.authors)
    if ov is None:
        out.append(
            FieldCheck(
                field="authors",
                cited=ref.authors or None,
                found=[a.name for a in rec.authors[:10]] or None,
                status="missing_cited" if not ref.authors else "missing_found",
            )
        )
    else:
        st2: Literal["match", "minor", "mismatch"] = (
            "match" if first_ok and ov >= 0.8 else "minor" if first_ok else "mismatch"
        )
        out.append(
            FieldCheck(
                field="authors",
                cited=ref.authors,
                found=[a.name for a in rec.authors[:10]],
                score=ov,
                status=st2,
            )
        )
    y = ref.year_int()
    if y and rec.year:
        dy = abs(y - rec.year)
        out.append(
            FieldCheck(
                field="year",
                cited=y,
                found=rec.year,
                score=float(dy),
                status="match" if dy == 0 else "minor" if dy == 1 else "mismatch",
            )
        )
    else:
        out.append(
            FieldCheck(
                field="year", cited=y, found=rec.year, status="missing_cited" if not y else "missing_found"
            )
        )
    if ref.venue and rec.venue:
        vs = round(fuzz.token_set_ratio(fold(ref.venue), fold(rec.venue)) / 100.0, 4)
        st3: Literal["match", "minor", "mismatch"] = (
            "match" if vs >= th.venue_match else "minor" if vs >= th.venue_minor else "mismatch"
        )
        out.append(FieldCheck(field="venue", cited=ref.venue, found=rec.venue, score=vs, status=st3))
    return out


def _severity(r: MetadataVerification) -> Severity:
    """critical: DOI milik karya lain (I2) ATAU judul tidak cocok ATAU (tahun DAN penulis pertama salah).
    major: satu dari DOI/tahun/penulis pertama salah. minor: selisih kecil / venue berbeda."""
    if any(i.code == "I2" for i in r.indicators) and r.existence == "found":
        return "critical"
    st = {f.field: f.status for f in r.fields}
    if st.get("title") == "mismatch":
        return "critical"
    majors = [k for k in ("doi", "year", "authors") if st.get(k) == "mismatch"]
    if len(majors) >= 2:
        return "critical"
    if majors:
        return "major"
    if any(v in ("minor", "mismatch") for v in st.values()):
        return "minor"
    return "none"


def _heuristic_indicators(ref: ReferenceInput) -> list[Indicator]:
    """I6 (bobot rendah): pola yang mustahil secara bibliografis."""
    out: list[Indicator] = []
    y = ref.year_int()
    now = datetime.now(UTC).year
    if y is not None and (y > now + 1 or y < 1600):
        out.append(Indicator(code="I6", detail=f"Tahun {y} tidak mungkin."))
    if ref.raw:
        m = re.search(r"\bpp?\.?\s*(\d{1,6})\s*[-–]\s*(\d{1,6})\b", ref.raw)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if len(m.group(1)) == len(m.group(2)) and b < a:
                out.append(Indicator(code="I6", detail=f"Rentang halaman terbalik ({a}–{b})."))
    return out


def severity_at_least(s: Severity, minimum: Severity) -> bool:
    return _SEV_ORDER[s] >= _SEV_ORDER[minimum]
