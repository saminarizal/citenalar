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
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.academic_retrieval.deduplication import UnifiedRecord, deduplicate
from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import ProviderSearchResult, SearchQuery
from app.academic_retrieval.notices import attach_notices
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


Stage = Literal["searching", "loading_models", "assessing", "done"]
ProgressFn = Callable[[Stage, int, int, "RecommendResult | None"], None]
ASSESS_BATCH = 5  # kandidat per batch NLI: hasil bertahap tetap muncul, forward pass tetap penuh


def _sort(cands: list[Candidate]) -> list[Candidate]:
    # Karya yang ditarik selalu di bawah: tidak layak direkomendasikan sebagai pendukung, apa pun skornya.
    def key(c: Candidate) -> tuple[float, ...]:
        pulled = 1.0 if c.record.retracted else 0.0
        if c.assessed:
            lead = c.contradict if c.status == "contradictory" else c.entail
            return (pulled, _ORDER[c.status], -(lead or 0.0), c.search_rank)
        return (pulled, _ORDER["not_assessed"], -(c.lexical_similarity or 0.0), c.search_rank)

    return sorted(cands, key=key)


def _load_models(models: Any, claim: str = "") -> tuple[Any, Any]:
    nli_for = getattr(models, "nli_for", None)
    return models.embedder(), (nli_for(claim) if nli_for else models.nli())


def _assess_batch(
    claim: str,
    batch: list[tuple[int, UnifiedRecord]],
    emb: Any,
    nli: Any,
    top_k: int,
    th: DecisionThresholds,
    used: dict[str, str],
    lexical: TfidfModel,
) -> list[Candidate]:
    """Satu batch kandidat: relevansi dengan satu panggilan encode, NLI semua kalimat bukti dalam satu
    panggilan. Hipotesis (klaim) sama untuk semua kandidat, jadi premis lintas kandidat bisa digabung
    tanpa mengubah hasil."""
    out: list[Candidate] = []
    texts = [_text(r) for _, r in batch]
    enc = getattr(emb, "encode_query_passages", None)
    vecs = enc(claim, texts) if enc else emb.encode([claim, *texts])
    cal = getattr(emb, "calibrate", None)
    rel = [float((vecs[0] * vecs[i + 1]).sum()) for i in range(len(batch))]
    rel = [cal(x) for x in rel] if cal else rel
    plans: list[tuple[int, UnifiedRecord, list[Any], list[Any], float, float | None]] = []
    premises: list[str] = []
    for (rank, rec), r in zip(batch, rel, strict=True):
        lex = round(lexical.similarity(claim, _text(rec)), 6) if _text(rec) else None
        chunks = chunks_from_record(rec)
        hits = retrieve(claim, chunks, emb, top_k, "hybrid") if chunks else []
        plans.append((rank, rec, chunks, hits, r, lex))
        premises.extend(h.chunk.text for h in hits)
    scores = nli.predict(premises, claim, batch_size=16) if premises else []
    pos = 0
    for rank, rec, chunks, hits, r, lex in plans:
        if not hits:
            out.append(
                Candidate(
                    record=rec,
                    search_rank=rank,
                    status="not_assessed",
                    assessed=False,
                    lexical_similarity=lex,
                    rules_fired=["no_abstract"],
                )
            )
            continue
        mine = scores[pos : pos + len(hits)]
        pos += len(hits)
        agg = aggregate(mine)
        signals = SupportSignals(
            evidence_scope=evidence_scope(chunks),
            evidence_count=len(hits),
            relevance=round(r, 6),
            max_retrieval_score=max_retrieval_score(hits),
            entail=agg.entail,
            neutral=agg.neutral,
            contradict=agg.contradict,
            models=used,
        )
        d = decide_support(signals, th)
        out.append(
            Candidate(
                record=rec,
                search_rank=rank,
                status=d.final_status,
                assessed=True,
                entail=agg.entail,
                contradict=agg.contradict,
                neutral=agg.neutral,
                relevance=round(r, 6),
                lexical_similarity=lex,
                evidence=[
                    EvidenceSentence(
                        chunk_id=h.chunk.id,
                        text=h.chunk.text,
                        entail=round(sc.entail, 6),
                        contradict=round(sc.contradict, 6),
                    )
                    for h, sc in zip(hits, mine, strict=True)
                ],
                rules_fired=d.rules_fired,
            )
        )
    return out


async def recommend(
    req: RecommendRequest,
    reg: Any,
    models: Any,
    th: DecisionThresholds | None = None,
    progress: ProgressFn | None = None,
) -> RecommendResult:
    th = th or DecisionThresholds()
    t0 = time.perf_counter()
    timings: dict[str, int] = {}
    claim = strip_citations(req.claim)
    query = (req.query or "").strip() or claim_query(claim) or claim[:300]
    notes: list[str] = []

    def report(stage: Stage, done: int, total: int, partial: RecommendResult | None = None) -> None:
        if progress is not None:
            progress(stage, done, total, partial)

    report("searching", 0, 0)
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
    extra = [] if req.require_abstract else no_abs[: max(0, req.max_candidates - len(pool))]
    await attach_notices([r for _, r in pool + extra], reg)

    model_status: Literal["ready", "not_installed"] = "ready"
    model_message: str | None = None
    used: dict[str, str] = {}
    emb = nli = None
    t1 = time.perf_counter()
    if pool:
        report("loading_models", 0, len(pool))
        try:
            emb, nli = await asyncio.to_thread(_load_models, models, claim)
            used = {"embedding": emb.tag, "nli": nli.tag}
        except ModelUnavailable as exc:
            model_status, model_message = "not_installed", str(exc)
    timings["models"] = int((time.perf_counter() - t1) * 1000)

    lexical = TfidfModel().fit([_text(r) for _, r in pool + extra] or [claim])

    def snapshot(cands: list[Candidate]) -> RecommendResult:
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
            candidates=_sort(cands),
            errors=issues,
            notes=list(notes),
            thresholds=th,
            timings_ms=dict(timings),
        )

    t2 = time.perf_counter()
    cands: list[Candidate] = []
    if emb is not None and nli is not None:
        report("assessing", 0, len(pool), snapshot(cands))
        for start in range(0, len(pool), ASSESS_BATCH):
            batch = pool[start : start + ASSESS_BATCH]
            cands += await asyncio.to_thread(
                _assess_batch, claim, batch, emb, nli, req.top_k, th, used, lexical
            )
            timings["assess"] = int((time.perf_counter() - t2) * 1000)
            report("assessing", len(cands), len(pool), snapshot(cands))
    else:
        for rank, rec in pool:
            cands.append(
                Candidate(
                    record=rec,
                    search_rank=rank,
                    status="not_assessed",
                    assessed=False,
                    lexical_similarity=round(lexical.similarity(claim, _text(rec)), 6),
                    rules_fired=["model_not_installed"],
                )
            )
    for rank, rec in extra:
        cands.append(
            Candidate(
                record=rec,
                search_rank=rank,
                status="not_assessed",
                assessed=False,
                lexical_similarity=round(lexical.similarity(claim, _text(rec)), 6) if _text(rec) else None,
                rules_fired=["no_abstract"],
            )
        )
    timings["assess"] = int((time.perf_counter() - t2) * 1000)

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
    final = snapshot(cands)
    report("done", final.assessed, len(pool), final)
    return final


# --------------------------------------------------------------------------- jobs
JobState = Literal["running", "completed", "failed", "cancelled"]


class RecommendJobStatus(BaseModel):
    job_id: str
    state: JobState
    stage: Stage
    assessed: int = 0
    to_assess: int = 0
    started_at: str
    error: str | None = None
    result: RecommendResult | None = None


class _Job:
    def __init__(self, job_id: str) -> None:
        self.status = RecommendJobStatus(
            job_id=job_id,
            state="running",
            stage="searching",
            started_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        self.task: asyncio.Task[None] | None = None


class RecommendationManager:
    """Job rekomendasi di memori: hasil bertahap bisa diambil selama penilaian berjalan. Maks. `keep` job."""

    def __init__(self, models: Any, registry: Callable[[], Any], keep: int = 20) -> None:
        self._models = models
        self._registry = registry
        self._jobs: dict[str, _Job] = {}
        self._keep = keep

    def start(self, req: RecommendRequest) -> RecommendJobStatus:
        job = _Job(uuid.uuid4().hex)
        self._jobs[job.status.job_id] = job
        while len(self._jobs) > self._keep:
            oldest = next(iter(self._jobs))
            old = self._jobs.pop(oldest)
            if old.task is not None and not old.task.done():
                old.task.cancel()

        def progress(stage: Stage, done: int, total: int, partial: RecommendResult | None) -> None:
            job.status.stage = stage
            job.status.assessed = done
            job.status.to_assess = total
            if partial is not None:
                job.status.result = partial

        async def run() -> None:
            try:
                await recommend(req, self._registry(), self._models, progress=progress)
                job.status.state = "completed"
            except asyncio.CancelledError:
                job.status.state = "cancelled"
            except Exception as exc:
                job.status.state = "failed"
                job.status.error = f"{exc.__class__.__name__}: {exc}"

        job.task = asyncio.create_task(run())
        return job.status

    def get(self, job_id: str) -> RecommendJobStatus | None:
        job = self._jobs.get(job_id)
        return job.status if job else None

    async def cancel(self, job_id: str) -> RecommendJobStatus | None:
        job = self._jobs.get(job_id)
        if job is None:
            return None
        if job.task is not None and not job.task.done():
            job.task.cancel()
            try:
                await job.task
            except asyncio.CancelledError:
                job.status.state = "cancelled"
        return job.status

    async def aclose(self) -> None:
        for job in self._jobs.values():
            if job.task is not None and not job.task.done():
                job.task.cancel()
        await asyncio.gather(*(j.task for j in self._jobs.values() if j.task), return_exceptions=True)
