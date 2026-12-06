"""Parafrase berjejak (eksperimen): LLM lokal menulis paragraf dari kalimat sumber bernomor, lalu SETIAP
kalimat hasil diperiksa ulang tanpa mempercayai LLM.

Pemeriksaan per kalimat (deterministik, model yang sama dengan verifikasi sitasi):
1. Sumber: kalimat wajib menyebut id kalimat sumber yang ada (S1, S2, ...).
2. Dukungan: NLI(kalimat sumber yang disebut → kalimat hasil). Tidak entail → `not_supported`.
   Bila lebih dari satu sumber disebut dan TIDAK ADA satu kalimat sumber yang mendukung sendirian, padahal
   gabungannya mendukung → `synthesis`: kesimpulan atau gabungan buatan LLM yang harus diputuskan penulis.
3. Terlalu mirip: proporsi 4-gram kata kalimat hasil yang sama persis dengan sumber → `too_close` (tulis ulang
   atau kutip langsung).
4. Keselarasan: kalimat sumber yang paling mirip menurut embedding dicatat; bila bukan yang disebut LLM,
   diberi catatan.
5. Sitasi: penanda seperti "(Dai & Wang, 2023)" dibuat dari metadata sumber, bukan dari teks LLM.
   Sitasi atau id yang ditulis LLM di dalam kalimat dibuang.

Hanya kalimat `supported` yang masuk paragraf akhir. Ambang provisional (belum dikalibrasi).
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.generation import OllamaClient, OllamaStats

TAU_ENTAIL = 0.5  # provisional
TAU_COPY = 0.6  # proporsi 4-gram yang disalin
ALIGN_MARGIN = 0.15
DEFAULT_MODEL = "qwen2.5:3b"

Status = Literal["supported", "synthesis", "too_close", "not_supported", "unknown_source", "no_source"]

_WORD = re.compile(r"\w+", re.UNICODE)
# "us" tanpa IGNORECASE agar "US" (Amerika Serikat) tidak ikut ditandai
_FIRST_PERSON = re.compile(r"\b(?:[Ww]e|[Oo]urs?|us|[Kk]ami)\b")
_LLM_CITES = re.compile(
    r"\s*\[(?:S?\d+(?:\s*[,;–-]\s*S?\d+)*)\]"  # [1], [S2, S3]
    r"|\s*\((?:S\d+(?:\s*[,;]\s*S\d+)*)\)"  # (S1, S2)
    r"|\s*\([^()]*\b(?:19|20)\d{2}[a-z]?\)",  # (Penulis, 2023)
    re.IGNORECASE,
)


class SourceIn(BaseModel):
    source_id: str = Field(min_length=1, max_length=64)
    citation: str = Field(min_length=1, max_length=200)  # mis. "Dai & Wang, 2023"
    sentences: list[str] = Field(min_length=1, max_length=20)


class ParaphraseRequest(BaseModel):
    sources: list[SourceIn] = Field(min_length=1, max_length=5)
    topic: str | None = Field(default=None, max_length=500)
    lang: Literal["en", "id"] = "en"
    model: str = Field(default=DEFAULT_MODEL, min_length=1, max_length=100)
    max_sentences: int = Field(default=4, ge=1, le=8)

    @model_validator(mode="after")
    def _limits(self) -> ParaphraseRequest:
        if sum(len(s.sentences) for s in self.sources) > 40:
            raise ValueError("Paling banyak 40 kalimat sumber.")
        return self


class Evidence(BaseModel):
    id: str
    source_id: str
    citation: str
    text: str


class SentenceCheck(BaseModel):
    index: int
    text: str  # kalimat LLM tanpa sitasi/id buatan LLM
    cited_text: str  # dengan sitasi dari metadata
    claimed: list[str]
    status: Status
    entail: float | None = None
    contradict: float | None = None
    single_entail: float | None = None  # dukungan terbaik dari SATU kalimat sumber (hanya bila > 1 disebut)
    copy_overlap: float | None = None
    best_match: str | None = None
    best_match_score: float | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ParaphraseResult(BaseModel):
    model: str
    lang: str
    paragraph: str  # hanya kalimat yang lolos (supported)
    sentences: list[SentenceCheck]
    accepted: int
    rejected: int
    attempts: int = 1
    llm: OllamaStats
    tokens_per_s: float | None
    checks: dict[str, str]  # model pemeriksa
    thresholds: dict[str, float]
    timings_ms: dict[str, int]
    notes: list[str]


# ------------------------------------------------------------------------ prompt
def schema(max_sentences: int) -> dict[str, Any]:
    """JSON schema untuk keluaran terstruktur Ollama.

    minItems wajib: tanpa itu model kecil (qwen2.5:3b di T470, 6 Des 2026) menjawab daftar kosong
    `{"sentences": []}` yang sah menurut schema.
    """
    return {
        "type": "object",
        "properties": {
            "sentences": {
                "type": "array",
                "minItems": min(2, max_sentences),
                "maxItems": max_sentences,
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "minLength": 20},
                        "sources": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                    },
                    "required": ["text", "sources"],
                },
            }
        },
        "required": ["sentences"],
    }


SCHEMA = schema(4)
MAX_ATTEMPTS = 2

SYSTEM = " ".join(
    [
        "You paraphrase scientific evidence for an academic paragraph.",
        "Use ONLY the numbered source sentences you are given.",
        "Do not add facts, numbers, causes, comparisons or generalisations that the sources do not state.",
        "Keep hedging (may, suggests) as in the source.",
        "Write in your own words: do not copy any run of more than three words.",
        "For every sentence you write, list the ids of the source sentences it paraphrases.",
        "Never put citations, author names, years or ids inside the sentence text.",
        "Write about the studies in the third person (for example 'One study analysed ...');"
        " never use 'we', 'our' or 'us', because the reader did not do these studies.",
    ]
)


def number_sources(sources: list[SourceIn]) -> list[Evidence]:
    out: list[Evidence] = []
    for s in sources:
        for t in s.sentences:
            t = " ".join(t.split())
            if t:
                out.append(
                    Evidence(id=f"S{len(out) + 1}", source_id=s.source_id, citation=s.citation, text=t)
                )
    return out


def user_prompt(req: ParaphraseRequest, ev: list[Evidence]) -> str:
    lang = "English" if req.lang == "en" else "Indonesian (Bahasa Indonesia, formal academic register)"
    lines = [f"{e.id} [{e.citation}]: {e.text}" for e in ev]
    topic = f"Topic of the paragraph: {req.topic}\n" if req.topic else ""
    lo = min(2, req.max_sentences)
    return (
        f"{topic}Write one paragraph of {lo} to {req.max_sentences} sentences in {lang}.\n"
        "Source sentences:\n" + "\n".join(lines) + "\n\n"
        'Answer only with JSON in this shape: {"sentences": [{"text": "<one sentence in your own words>", '
        '"sources": ["S1"]}]}. '
        f"The sentences list must contain {lo} to {req.max_sentences} items, and every item must list "
        "at least one source id."
    )


RETRY_NOTE = (
    "\n\nYour previous answer contained no usable sentences. Write the paragraph now: "
    "at least one sentence, each with the ids of the source sentences it paraphrases."
)


def _usable(raw: dict[str, Any]) -> list[Any]:
    got = raw.get("sentences")
    if not isinstance(got, list):
        return []
    return [x for x in got if isinstance(x, dict) and str(x.get("text") or "").strip()]


def _add(a: OllamaStats, b: OllamaStats) -> OllamaStats:
    return OllamaStats(**{k: getattr(a, k) + getattr(b, k) for k in OllamaStats.model_fields})


# ------------------------------------------------------------------------ checks
def strip_llm_citations(text: str) -> str:
    t = _LLM_CITES.sub("", text)
    return " ".join(t.split()).strip()


def _ngrams(text: str, n: int = 4) -> set[tuple[str, ...]]:
    w = [x.lower() for x in _WORD.findall(text)]
    return {tuple(w[i : i + n]) for i in range(len(w) - n + 1)}


def copy_overlap(sentence: str, sources: list[str], n: int = 4) -> float:
    """Proporsi n-gram kata kalimat yang muncul persis di sumber (0 = tulisan sendiri, 1 = salinan)."""
    mine = _ngrams(sentence, n)
    if not mine:
        return 0.0
    theirs: set[tuple[str, ...]] = set()
    for s in sources:
        theirs |= _ngrams(s, n)
    return round(len(mine & theirs) / len(mine), 4)


def cite(text: str, citations: list[str]) -> str:
    uniq = list(dict.fromkeys(citations))
    if not uniq:
        return text
    body = text.rstrip()
    end = ""
    if body and body[-1] in ".!?":
        body, end = body[:-1], body[-1]
    return f"{body} ({'; '.join(uniq)}){end or '.'}"


def check_sentences(
    raw: list[dict[str, Any]], ev: list[Evidence], embedder: Any, nli: Any
) -> list[SentenceCheck]:
    by_id = {e.id: e for e in ev}
    items: list[tuple[str, list[str]]] = []
    for r in raw:
        text = strip_llm_citations(str(r.get("text") or ""))
        ids = [str(x).strip().upper() for x in (r.get("sources") or []) if str(x).strip()]
        if text:
            items.append((text, list(dict.fromkeys(ids))))
    if not items:
        return []
    # Keselarasan: satu panggilan embedding untuk semua kalimat hasil + semua kalimat sumber.
    vecs = embedder.encode([t for t, _ in items] + [e.text for e in ev])
    out_vecs, src_vecs = vecs[: len(items)], vecs[len(items) :]
    checks: list[SentenceCheck] = []
    for i, (text, ids) in enumerate(items):
        sims = [float((out_vecs[i] * src_vecs[j]).sum()) for j in range(len(ev))]
        best = max(range(len(ev)), key=lambda j: sims[j])
        known = [x for x in ids if x in by_id]
        c = SentenceCheck(
            index=i,
            text=text,
            cited_text=text,
            claimed=ids,
            status="no_source",
            best_match=ev[best].id,
            best_match_score=round(sims[best], 4),
            evidence=[by_id[x] for x in known],
        )
        if not ids:
            c.notes.append("LLM tidak menyebut kalimat sumber untuk kalimat ini.")
            checks.append(c)
            continue
        if len(known) != len(ids):
            c.status = "unknown_source"
            c.notes.append(f"Id sumber tidak dikenal: {', '.join(x for x in ids if x not in by_id)}.")
            checks.append(c)
            continue
        premise = " ".join(by_id[x].text for x in known)
        # Satu panggilan NLI: gabungan sumber yang disebut, lalu (bila > 1) tiap kalimat sumber sendiri.
        singles = [by_id[x].text for x in known] if len(known) > 1 else []
        scores = nli.predict([premise, *singles], text)
        s = scores[0]
        c.entail, c.contradict = round(float(s.entail), 4), round(float(s.contradict), 4)
        if singles:
            c.single_entail = round(max(float(x.entail) for x in scores[1:]), 4)
        c.copy_overlap = copy_overlap(text, [by_id[x].text for x in known])
        claimed_best = max(sims[ev.index(by_id[x])] for x in known)
        if ev[best].id not in known and sims[best] - claimed_best > ALIGN_MARGIN:
            c.notes.append(f"Kalimat sumber yang paling mirip adalah {ev[best].id}, bukan yang disebut LLM.")
        if _FIRST_PERSON.search(text):
            c.notes.append(
                "Memakai sudut pandang penulis sumber ('we/our/kami'): ubah ke orang ketiga, "
                "mis. 'Sebuah studi menganalisis …', agar tidak terbaca sebagai penelitian Anda."
            )
        if c.entail < TAU_ENTAIL:
            c.status = "not_supported"
            c.notes.append(
                "Sumber yang disebut tidak mendukung kalimat ini"
                + (" (cenderung bertentangan)." if c.contradict >= TAU_ENTAIL else ".")
            )
        elif c.single_entail is not None and c.single_entail < TAU_ENTAIL:
            c.status = "synthesis"
            c.notes.append(
                "Tidak ada satu kalimat sumber yang menyatakan ini sendirian; kalimat ini menggabungkan atau "
                "menyimpulkan dari beberapa sumber. Pakai hanya bila Anda setuju; bila ini kesimpulan, tulis "
                "sebagai argumen Anda sendiri, bukan sebagai temuan sumber."
            )
        elif c.copy_overlap >= TAU_COPY:
            c.status = "too_close"
            c.notes.append(
                "Terlalu mirip dengan sumber: tulis ulang dengan kata sendiri atau jadikan kutipan langsung."
            )
        else:
            c.status = "supported"
        c.cited_text = cite(text, [by_id[x].citation for x in known])
        checks.append(c)
    return checks


# ------------------------------------------------------------------------ run
async def paraphrase(req: ParaphraseRequest, models: Any, client: OllamaClient) -> ParaphraseResult:
    t0 = time.perf_counter()
    ev = number_sources(req.sources)
    options = {"temperature": 0, "seed": 13, "num_ctx": 4096, "num_predict": 600}
    prompt = user_prompt(req, ev)
    stats: OllamaStats | None = None
    sents: list[Any] = []
    attempts = 0
    while attempts < MAX_ATTEMPTS and not sents:
        attempts += 1
        retry = attempts > 1
        raw, st = await client.chat_json(
            req.model,
            SYSTEM,
            prompt + (RETRY_NOTE if retry else ""),
            schema(req.max_sentences),
            {**options, "seed": 13 + attempts - 1},
        )
        stats = st if stats is None else _add(stats, st)
        sents = _usable(raw)
    assert stats is not None
    t1 = time.perf_counter()
    emb, nli = await asyncio.to_thread(lambda: (models.embedder(), models.nli()))
    checks = await asyncio.to_thread(check_sentences, sents[: req.max_sentences + 2], ev, emb, nli)
    t2 = time.perf_counter()
    ok = [c for c in checks if c.status == "supported"]
    notes = [
        "Eksperimen. Hanya kalimat berstatus didukung yang masuk paragraf; ambang belum dikalibrasi.",
        "Paragraf ini draf buatan AI: sunting dengan kata Anda sendiri dan ungkapkan penggunaan AI "
        "sesuai aturan kampus atau jurnal.",
    ]
    if req.lang == "id":
        notes.append(
            "Model pemeriksa (NLI) berbahasa Inggris; pemeriksaan kalimat bahasa Indonesia kurang andal."
        )
    if attempts > 1 and checks:
        notes.append("Percobaan pertama tidak menghasilkan kalimat; hasil ini dari percobaan kedua.")
    if not checks:
        notes.append(
            f"Model tidak menghasilkan kalimat apa pun setelah {attempts} percobaan. "
            "Coba model yang lebih besar, mis. `ollama pull qwen2.5:7b`."
        )
    return ParaphraseResult(
        model=req.model,
        lang=req.lang,
        paragraph=" ".join(c.cited_text for c in ok),
        sentences=checks,
        accepted=len(ok),
        rejected=len(checks) - len(ok),
        attempts=attempts,
        llm=stats,
        tokens_per_s=stats.tokens_per_s,
        checks={"embedding": getattr(emb, "tag", "?"), "nli": getattr(nli, "tag", "?")},
        thresholds={"entail": TAU_ENTAIL, "copy_overlap": TAU_COPY},
        timings_ms={
            "llm": int((t1 - t0) * 1000),
            "checks": int((t2 - t1) * 1000),
            "total": int((t2 - t0) * 1000),
        },
        notes=notes,
    )


# Contoh uji kecepatan & kualitas. Teks SINTETIS (karangan sendiri), bukan kutipan publikasi.
BENCHMARK = ParaphraseRequest(
    topic="How emotional intensity in online videos relates to audience attention",
    sources=[
        SourceIn(
            source_id="demo-a",
            citation="Contoh A, 2023",
            sentences=[
                "We analysed 1,200 short news videos using regression models of viewing time.",
                "Videos with strongly positive or strongly negative emotional tone kept viewers "
                "watching longer than neutral videos.",
                "Sensational headlines increased initial clicks but did not increase viewing time.",
            ],
        ),
        SourceIn(
            source_id="demo-b",
            citation="Contoh B, 2021",
            sentences=[
                "Survey respondents reported that storytelling made complex topics easier to follow.",
                "The effect of storytelling on recall was small and limited to younger respondents.",
            ],
        ),
    ],
    max_sentences=3,
)
