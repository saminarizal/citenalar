"""Rekomendasi sitasi: publikasi nyata yang abstraknya mendukung sebuah klaim.

Alur: klaim → kueri kata kunci (atau kueri pengguna) → pencarian paralel ke sumber yang dipilih →
deduplikasi → abstrak tiap kandidat dinilai dengan tahap dukungan HCV-RAG (retrieval hibrida + NLI,
aturan R4–R8 decision engine). Prinsip:
- Kandidat hanya dari hasil sumber akademik; tidak ada referensi yang dibuat.
- Tidak menemukan bukti ≠ klaim salah. Kandidat yang bertentangan tetap ditampilkan.
- Tanpa model, kandidat tidak dinilai ("not_assessed") dan tidak pernah diberi label "supported".
- Tidak menyisipkan apa pun ke naskah; pengguna memilih sendiri.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.academic_retrieval.deduplication import UnifiedRecord, deduplicate
from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import ProviderSearchResult, SearchQuery
from app.decision_engine import DecisionThresholds, Status, SupportSignals, decide_support
from app.evidence_retrieval import chunks_from_record, evidence_scope
from app.hybrid_retrieval import max_retrieval_score, retrieve
from app.model_management import ModelUnavailable
from app.nli import aggregate
from app.semantic_verification import TfidfModel

DEFAULT_PROVIDERS = ["openalex", "s2", "crossref"]

# Kata umum (EN + ID) yang dibuang saat membentuk kueri dari klaim.
STOPWORDS = frozenset(
    """
    a about above after again against all also although am an and any are as at be because been before being
    below between both but by can could did do does doing during each few for from further had has have having
    here how however i if in into is it its itself just less may might more most much must no nor not of off
    often on once only or other our out over own per same several should since so some such than that
    the their
    them then there these they this those through thus to too under until up upon very was we were what when
    where whereas which while who whom why will with within without would yet using used use based via shown
    show shows showed study studies paper results result found finds approach method methods
    yang dan di ke dari dalam untuk pada dengan adalah ini itu atau juga karena oleh sebagai akan telah sudah
    dapat bisa lebih masih tidak bukan serta tetapi namun sehingga agar bahwa para hal secara antara terhadap
    sekitar hingga sampai setiap semua beberapa banyak suatu sebuah seperti yaitu yakni merupakan menjadi
    memiliki mempunyai tersebut kami kita mereka ia dia saat ketika jika maka pula lagi hanya sangat paling
    penelitian studi hasil menunjukkan ditunjukkan berdasarkan menggunakan digunakan metode
    """.split()
)
ID_MARKERS = frozenset(
    "yang dan di ke dari dalam untuk pada dengan adalah ini itu atau juga karena oleh sebagai akan telah "
    "dapat tidak bahwa terhadap sekitar hingga menunjukkan menggunakan".split()
)
_CITE_BRACKET = re.compile(r"\[[^\]]{1,40}\]")
_CITE_PAREN = re.compile(r"\([^()]{0,80}\d{4}[a-z]?[^()]{0,40}\)")
_WORD = re.compile(r"[^\W\d_][\w\-]*", re.UNICODE)


def strip_citations(text: str) -> str:
    return re.sub(r"\s+", " ", _CITE_PAREN.sub(" ", _CITE_BRACKET.sub(" ", text))).strip()


def claim_query(claim: str, max_terms: int = 8) -> str:
    """Kata kunci dari klaim, urut kemunculan. Kata terpanjang dipilih bila lebih dari `max_terms`."""
    seen: dict[str, int] = {}
    for i, m in enumerate(_WORD.finditer(strip_citations(claim))):
        w = m.group(0).strip("-").lower()
        if len(w) < 3 or w in STOPWORDS or w in seen:
            continue
        seen[w] = i
    words = list(seen)
    if len(words) > max_terms:
        keep = set(sorted(words, key=lambda w: (-len(w), seen[w]))[:max_terms])
        words = [w for w in words if w in keep]
    return " ".join(words)


def looks_indonesian(text: str) -> bool:
    toks = [m.group(0).lower() for m in _WORD.finditer(text)]
    return bool(toks) and sum(t in ID_MARKERS for t in toks) / len(toks) >= 0.08


class RecommendRequest(BaseModel):
    claim: str = Field(min_length=10, max_length=2000)
    query: str | None = Field(default=None, max_length=500)
    providers: list[str] = Field(default_factory=lambda: list(DEFAULT_PROVIDERS), min_length=1, max_length=6)
    year_from: int | None = Field(default=None, ge=1500, le=2100)
    year_to: int | None = Field(default=None, ge=1500, le=2100)
    per_provider: int = Field(default=15, ge=1, le=50)
    max_candidates: int = Field(default=20, ge=1, le=50)
    require_abstract: bool = True
    top_k: int = Field(default=3, ge=1, le=10)


class EvidenceSentence(BaseModel):
    chunk_id: str
    text: str
    entail: float | None = None
    contradict: float | None = None


CandidateStatus = Status | Literal["not_assessed"]


class Candidate(BaseModel):
    record: UnifiedRecord
    search_rank: int
    status: CandidateStatus
    assessed: bool
    entail: float | None = None
    contradict: float | None = None
    neutral: float | None = None
    relevance: float | None = None
    lexical_similarity: float | None = None
    evidence: list[EvidenceSentence] = Field(default_factory=list)
    rules_fired: list[str] = Field(default_factory=list)


class ProviderIssue(BaseModel):
    provider: str
    code: str
    message: str


class RecommendResult(BaseModel):
    claim: str
    query: str
    query_generated: bool
    providers_searched: list[str]
    total_found: int
    assessed: int
    without_abstract: int
    model_status: Literal["ready", "not_installed"]
    model_message: str | None = None
    models: dict[str, str] = Field(default_factory=dict)
    candidates: list[Candidate]
    errors: list[ProviderIssue] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    thresholds: DecisionThresholds
    timings_ms: dict[str, int] = Field(default_factory=dict)


# Urutan tampil: yang mendukung dulu, lalu yang bertentangan (supaya terlihat), lalu sisanya.
_ORDER: dict[str, int] = {
    "supported": 0,
    "contradictory": 1,
    "insufficient_evidence": 2,
    "unsupported": 3,
    "irrelevant_citation": 4,
    "not_assessed": 5,
}


def _text(rec: UnifiedRecord) -> str:
    return " ".join(p for p in (rec.title, rec.abstract) if p)


async def _search(
    reg: Any, pids: list[str], q: SearchQuery
) -> tuple[list[ProviderSearchResult], list[ProviderIssue], list[str]]:
    issues: list[ProviderIssue] = []
    searched: list[str] = []

    async def one(pid: str) -> ProviderSearchResult | None:
        prov = reg.get(pid)
        if prov is None:
            issues.append(
                ProviderIssue(provider=pid, code="UNKNOWN_PROVIDER", message="Sumber tidak dikenal.")
            )
            return None
        searched.append(pid)
        try:
            res: ProviderSearchResult = await prov.search(q)
            return res
        except ProviderError as err:
            issues.append(ProviderIssue(provider=pid, code=str(err.code), message=err.message))
            return None

    got = await asyncio.gather(*(one(p) for p in pids))
    order = {p: i for i, p in enumerate(pids)}
    results = sorted((r for r in got if r is not None), key=lambda r: order.get(r.provider, 99))
    return results, issues, sorted(searched, key=lambda p: order[p])


async def recommend(
    req: RecommendRequest, reg: Any, models: Any, th: DecisionThresholds | None = None
) -> RecommendResult:
    th = th or DecisionThresholds()
    t0 = time.perf_counter()
    timings: dict[str, int] = {}
    claim = strip_citations(req.claim)
    query = (req.query or "").strip() or claim_query(claim)
    notes: list[str] = []
    if not query:
        query = claim[:300]
    pids = list(dict.fromkeys(req.providers))
    sq = SearchQuery(
        keywords=query, year_from=req.year_from, year_to=req.year_to, max_results=req.per_provider
    )
    results, issues, searched = await _search(reg, pids, sq)
    timings["search"] = int((time.perf_counter() - t0) * 1000)
    records, _ = deduplicate(results)
    total = len(records)
    with_abs = [(i + 1, r) for i, r in enumerate(records) if r.abstract]
    no_abs = [(i + 1, r) for i, r in enumerate(records) if not r.abstract]
    pool = with_abs[: req.max_candidates]
    if not req.require_abstract:
        pool += no_abs[: max(0, req.max_candidates - len(pool))]

    model_status: Literal["ready", "not_installed"] = "ready"
    model_message: str | None = None
    used: dict[str, str] = {}
    emb = nli = None
    try:
        emb = models.embedder()
        nli = models.nli()
        used = {"embedding": emb.tag, "nli": nli.tag}
    except ModelUnavailable as exc:
        model_status, model_message = "not_installed", str(exc)

    t1 = time.perf_counter()
    cands: list[Candidate] = []
    lexical = TfidfModel().fit([_text(r) for _, r in pool] or [claim])
    for rank, rec in pool:
        lex = round(lexical.similarity(claim, _text(rec)), 6) if _text(rec) else None
        chunks = chunks_from_record(rec)
        if emb is None or nli is None or not chunks:
            cands.append(
                Candidate(
                    record=rec,
                    search_rank=rank,
                    status="not_assessed",
                    assessed=False,
                    lexical_similarity=lex,
                    rules_fired=["no_abstract"] if not chunks else ["model_not_installed"],
                )
            )
            continue
        relevance = await asyncio.to_thread(emb.similarity, claim, _text(rec))
        hits = await asyncio.to_thread(retrieve, claim, chunks, emb, req.top_k, "hybrid")
        premises = [h.chunk.text for h in hits]
        scores = await asyncio.to_thread(nli.predict, premises, claim)
        agg = aggregate(scores)
        signals = SupportSignals(
            evidence_scope=evidence_scope(chunks),
            evidence_count=len(premises),
            relevance=round(relevance, 6),
            max_retrieval_score=max_retrieval_score(hits),
            entail=agg.entail,
            neutral=agg.neutral,
            contradict=agg.contradict,
            models=used,
        )
        d = decide_support(signals, th)
        cands.append(
            Candidate(
                record=rec,
                search_rank=rank,
                status=d.final_status,
                assessed=True,
                entail=agg.entail,
                contradict=agg.contradict,
                neutral=agg.neutral,
                relevance=round(relevance, 6),
                lexical_similarity=lex,
                evidence=[
                    EvidenceSentence(
                        chunk_id=h.chunk.id,
                        text=h.chunk.text,
                        entail=round(s.entail, 6),
                        contradict=round(s.contradict, 6),
                    )
                    for h, s in zip(hits, scores, strict=True)
                ],
                rules_fired=d.rules_fired,
            )
        )
    timings["assess"] = int((time.perf_counter() - t1) * 1000)

    def key(c: Candidate) -> tuple[float, ...]:
        if c.assessed:
            lead = c.contradict if c.status == "contradictory" else c.entail
            return (_ORDER[c.status], -(lead or 0.0), c.search_rank)
        return (_ORDER["not_assessed"], -(c.lexical_similarity or 0.0), c.search_rank)

    cands.sort(key=key)

    if looks_indonesian(claim):
        notes.append(
            "Klaim tampaknya berbahasa Indonesia. Model NLI bawaan berbahasa Inggris dan sebagian besar "
            "publikasi di sumber ini berbahasa Inggris, jadi penilaian kurang andal. Ubah kueri ke istilah "
            "bahasa Inggris untuk hasil pencarian yang lebih baik."
        )
    if no_abs and req.require_abstract:
        notes.append(f"{len(no_abs)} hasil tanpa abstrak tidak dinilai.")
    if model_status == "not_installed":
        notes.append(
            "Model belum terpasang: kandidat diurutkan menurut kemiripan kata dan tidak diberi "
            "status dukungan."
        )
    notes.append(
        "Skor belum dikalibrasi. Baca sumbernya sebelum mengutip: abstrak belum tentu mewakili isi lengkap."
    )
    timings["total"] = int((time.perf_counter() - t0) * 1000)
    return RecommendResult(
        claim=claim,
        query=query,
        query_generated=not (req.query or "").strip(),
        providers_searched=searched,
        total_found=total,
        assessed=sum(c.assessed for c in cands),
        without_abstract=len(no_abs),
        model_status=model_status,
        model_message=model_message,
        models=used,
        candidates=cands,
        errors=issues,
        notes=notes,
        thresholds=th,
        timings_ms=timings,
    )
