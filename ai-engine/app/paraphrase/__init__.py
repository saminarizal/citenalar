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

Perbaikan dan bahasa (v0.1.7):
- Klaim penulis hanya konteks: LLM diminta menulis yang dinyatakan sumber walaupun tidak persis cocok
  dengan klaim.
- Putaran perbaikan: kalimat yang ditolak dikirim balik bersama alasannya dan ditulis ulang, satu kalimat per
  kalimat sumber; hasilnya diperiksa lagi dengan ambang yang SAMA (ambang tidak pernah diturunkan).
- Paragraf bahasa Indonesia: LLM menulis dan kalimat diperiksa dalam bahasa Inggris (model NLI berbahasa
  Inggris), lalu kalimat yang lolos diterjemahkan. Terjemahan tidak diperiksa ulang dan diberi label begitu.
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
    text: str  # kalimat LLM tanpa sitasi/id buatan LLM (bahasa yang diperiksa)
    cited_text: str  # dengan sitasi dari metadata
    translation: str | None = None  # terjemahan setelah diperiksa (lang="id"); tidak diperiksa ulang
    cited_translation: str | None = None
    repaired: bool = False  # hasil putaran perbaikan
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
    checked_lang: str = "en"  # bahasa kalimat yang diperiksa NLI
    paragraph: str  # hanya kalimat yang lolos (supported), dalam bahasa `lang`
    sentences: list[SentenceCheck]
    accepted: int
    rejected: int
    attempts: int = 1
    rejected_first_round: int = 0  # kalimat yang ditolak sebelum putaran perbaikan
    repaired: int = 0  # kalimat hasil perbaikan yang lolos
    translated: bool = False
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


def _lines(ev: list[Evidence]) -> list[str]:
    return [f"{e.id} [{e.citation}]: {e.text}" for e in ev]


def user_prompt(req: ParaphraseRequest, ev: list[Evidence]) -> str:
    # Selalu bahasa Inggris (pemeriksa NLI berbahasa Inggris); bahasa Indonesia diterjemahkan sesudahnya.
    lines = _lines(ev)
    # Klaim hanya konteks. Uji T470 (6 Des 2026): dengan "Topic of the paragraph" model kecil menulis ulang
    # klaim penulis alih-alih isi sumber, sehingga semua kalimat ditolak.
    topic = (
        f"Context (the author's own claim; use it only to decide which source sentences matter most. "
        f"Do NOT state it unless a source sentence states it): {req.topic}\n"
        if req.topic
        else ""
    )
    lo = min(2, req.max_sentences)
    return (
        f"{topic}Write one paragraph of {lo} to {req.max_sentences} sentences in English that reports what "
        "the sources say, even where that differs from the author's claim.\n"
        "Source sentences:\n" + "\n".join(lines) + "\n\n"
        'Answer only with JSON in this shape: {"sentences": [{"text": "<one sentence in your own words>", '
        '"sources": ["S1"]}]}. '
        f"The sentences list must contain {lo} to {req.max_sentences} items, and every item must list "
        "at least one source id."
    )


REPAIR_SYSTEM = " ".join(
    [
        "You fix sentences in an academic paragraph that a checker found unsupported by their sources.",
        "Rewrite each one so that it states ONLY what ONE numbered source sentence says, in your own words.",
        "Prefer the narrower, more literal statement; drop any conclusion, comparison or generalisation.",
        "Keep hedging (may, suggests) as in the source. Do not copy any run of more than three words.",
        "Never put citations, author names, years or ids inside the sentence text.",
        "Write in the third person; never use 'we', 'our' or 'us'.",
    ]
)

REASONS = {
    "not_supported": "the cited source sentences do not state this",
    "no_source": "it cites no source sentence",
    "unknown_source": "it cites a source id that does not exist",
    "too_close": "it copies the source wording too closely",
}
REPAIRABLE = set(REASONS)


def repair_prompt(bad: list[SentenceCheck], ev: list[Evidence]) -> str:
    rows = [
        f'R{i + 1}: "{c.text}" (cited {", ".join(c.claimed) or "nothing"}; rejected because '
        f"{REASONS.get(c.status, 'it is not supported')})"
        for i, c in enumerate(bad)
    ]
    return (
        "Source sentences:\n" + "\n".join(_lines(ev)) + "\n\nRejected sentences:\n" + "\n".join(rows) + "\n\n"
        "For each rejected sentence, in the same order, write one replacement sentence in English that "
        "paraphrases exactly one source sentence, and give that one source id. "
        'Answer only with JSON: {"sentences": [{"text": "<replacement>", "sources": ["S2"]}]}.'
    )


def repair_schema(n: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "sentences": {
                "type": "array",
                "minItems": 1,
                "maxItems": n,
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "minLength": 20},
                        "sources": {
                            "type": "array",
                            "minItems": 1,
                            "maxItems": 1,
                            "items": {"type": "string"},
                        },
                    },
                    "required": ["text", "sources"],
                },
            }
        },
        "required": ["sentences"],
    }


TRANSLATE_SYSTEM = " ".join(
    [
        "You translate sentences from an English academic paragraph into formal Indonesian"
        " (Bahasa Indonesia ragam ilmiah).",
        "Translate faithfully: do not add, remove or strengthen any meaning; keep hedging, numbers and"
        " technical terms (keep an English term in brackets when there is no common Indonesian term).",
        "Write in the third person. Never add citations.",
    ]
)


def translate_prompt(texts: list[str]) -> str:
    rows = [f"T{i + 1}: {t}" for i, t in enumerate(texts)]
    return (
        "Sentences:\n" + "\n".join(rows) + "\n\n"
        f"Translate all {len(texts)} sentences, in order. "
        'Answer only with JSON: {"translations": [{"id": "T1", "text": "<Indonesian sentence>"}]}.'
    )


def translate_schema(n: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "translations": {
                "type": "array",
                "minItems": n,
                "maxItems": n,
                "items": {
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "text": {"type": "string", "minLength": 10}},
                    "required": ["id", "text"],
                },
            }
        },
        "required": ["translations"],
    }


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
    eq = getattr(embedder, "encode_queries", None)
    if eq is not None:
        out_vecs, src_vecs = eq([t for t, _ in items]), embedder.encode([e.text for e in ev])
    else:
        vecs = embedder.encode([t for t, _ in items] + [e.text for e in ev])
        out_vecs, src_vecs = vecs[: len(items)], vecs[len(items) :]
    cal = getattr(embedder, "calibrate", lambda x: x)
    checks: list[SentenceCheck] = []
    for i, (text, ids) in enumerate(items):
        sims = [cal(float((out_vecs[i] * src_vecs[j]).sum())) for j in range(len(ev))]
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
OPTIONS = {"temperature": 0, "seed": 13, "num_ctx": 4096, "num_predict": 600}


def merge_repairs(
    checks: list[SentenceCheck], bad: list[SentenceCheck], fixed: list[SentenceCheck]
) -> list[SentenceCheck]:
    """Ganti kalimat yang ditolak dengan perbaikannya.

    Jumlah sama: perbaikan ke-i menggantikan kalimat ditolak ke-i di posisinya. Jumlah berbeda: kalimat yang
    ditolak dibuang dan perbaikan ditaruh di akhir. Tanpa perbaikan: tidak ada yang berubah.
    """
    if not fixed:
        return checks
    for f in fixed:
        f.repaired = True
    if len(fixed) == len(bad):
        swap = {id(b): f for b, f in zip(bad, fixed, strict=True)}
        out = [swap.get(id(c), c) for c in checks]
    else:
        drop = {id(b) for b in bad}
        out = [c for c in checks if id(c) not in drop] + fixed
    for i, c in enumerate(out):
        c.index = i
    return out


async def _translate(
    client: OllamaClient, model: str, items: list[SentenceCheck], ev: list[Evidence]
) -> tuple[bool, OllamaStats | None]:
    """Terjemahkan kalimat yang ditampilkan (lolos atau sintesis). Gagal → tetap bahasa Inggris."""
    if not items:
        return False, None
    try:
        raw, st = await client.chat_json(
            model,
            TRANSLATE_SYSTEM,
            translate_prompt([c.text for c in items]),
            translate_schema(len(items)),
            OPTIONS,
        )
    except Exception:
        return False, None
    got = raw.get("translations")
    if not isinstance(got, list) or len(got) != len(items):
        return False, st
    by_id = {e.id: e for e in ev}
    texts = [
        strip_llm_citations(str((x or {}).get("text") or "")) if isinstance(x, dict) else "" for x in got
    ]
    if any(len(t) < 10 for t in texts):
        return False, st
    for c, t in zip(items, texts, strict=True):
        c.translation = t
        c.cited_translation = cite(t, [by_id[x].citation for x in c.claimed if x in by_id])
    return True, st


async def paraphrase(req: ParaphraseRequest, models: Any, client: OllamaClient) -> ParaphraseResult:
    t0 = time.perf_counter()
    ev = number_sources(req.sources)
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
            {**OPTIONS, "seed": 13 + attempts - 1},
        )
        stats = st if stats is None else _add(stats, st)
        sents = _usable(raw)
    assert stats is not None
    t1 = time.perf_counter()
    emb, nli = await asyncio.to_thread(lambda: (models.embedder(), models.nli()))
    checks = await asyncio.to_thread(check_sentences, sents[: req.max_sentences + 2], ev, emb, nli)
    t2 = time.perf_counter()

    # Putaran perbaikan: satu kali, hanya untuk kalimat yang ditolak; ambang tetap sama.
    bad = [c for c in checks if c.status in REPAIRABLE]
    rejected_first = len(bad)
    repaired_ok = 0
    if bad:
        try:
            raw, st = await client.chat_json(
                req.model,
                REPAIR_SYSTEM,
                repair_prompt(bad, ev),
                repair_schema(len(bad)),
                {**OPTIONS, "seed": 29},
            )
            stats = _add(stats, st)
            fixed = await asyncio.to_thread(check_sentences, _usable(raw)[: len(bad)], ev, emb, nli)
        except Exception:
            fixed = []
        repaired_ok = sum(1 for f in fixed if f.status == "supported")
        checks = merge_repairs(checks, bad, fixed)
    t3 = time.perf_counter()

    translated = False
    if req.lang == "id":
        shown = [c for c in checks if c.status in ("supported", "synthesis")]
        translated, st2 = await _translate(client, req.model, shown, ev)
        if st2 is not None:
            stats = _add(stats, st2)
    t4 = time.perf_counter()

    ok = [c for c in checks if c.status == "supported"]
    notes = [
        "Eksperimen. Hanya kalimat berstatus didukung yang masuk paragraf; ambang belum dikalibrasi.",
        "Paragraf ini draf buatan AI: sunting dengan kata Anda sendiri dan ungkapkan penggunaan AI "
        "sesuai aturan kampus atau jurnal.",
    ]
    if req.lang == "id":
        notes.append(
            "Kalimat ditulis dan diperiksa dalam bahasa Inggris (model pemeriksa berbahasa Inggris), lalu "
            "diterjemahkan. Terjemahan tidak diperiksa ulang: cocokkan maknanya dengan kalimat "
            "bahasa Inggrisnya."
            if translated
            else "Terjemahan ke bahasa Indonesia gagal; paragraf ditampilkan dalam bahasa Inggris "
            "yang sudah diperiksa."
        )
    if attempts > 1 and checks:
        notes.append("Percobaan pertama tidak menghasilkan kalimat; hasil ini dari percobaan kedua.")
    if rejected_first:
        notes.append(
            f"{rejected_first} kalimat ditolak di putaran pertama dan ditulis ulang satu kali; "
            f"{repaired_ok} hasil tulis ulang lolos pemeriksaan dengan ambang yang sama."
        )
    if not checks:
        notes.append(
            f"Model tidak menghasilkan kalimat apa pun setelah {attempts} percobaan. "
            "Coba model yang lebih besar, mis. `ollama pull qwen2.5:7b`."
        )

    def para(c: SentenceCheck) -> str:
        return c.cited_translation if translated and c.cited_translation else c.cited_text

    return ParaphraseResult(
        model=req.model,
        lang=req.lang if translated or req.lang == "en" else "en",
        checked_lang="en",
        paragraph=" ".join(para(c) for c in ok),
        sentences=checks,
        accepted=len(ok),
        rejected=len(checks) - len(ok),
        attempts=attempts,
        rejected_first_round=rejected_first,
        repaired=repaired_ok,
        translated=translated,
        llm=stats,
        tokens_per_s=stats.tokens_per_s,
        checks={"embedding": getattr(emb, "tag", "?"), "nli": getattr(nli, "tag", "?")},
        thresholds={"entail": TAU_ENTAIL, "copy_overlap": TAU_COPY},
        timings_ms={
            "llm": int((t1 - t0) * 1000),
            "checks": int((t2 - t1) * 1000),
            "repair": int((t3 - t2) * 1000),
            "translate": int((t4 - t3) * 1000),
            "total": int((t4 - t0) * 1000),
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
