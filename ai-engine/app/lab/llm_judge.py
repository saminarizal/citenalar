"""Baseline LLM (docs/16 §2): M4 "LLM only" dan M5 "RAG only" lewat endpoint kompatibel OpenAI.

Khusus eksperimen (keputusan D7): hanya dipakai pada dataset publik di Lab, tidak pernah di aplikasi.
- M4: klaim + entri referensi (judul), tanpa abstrak/bukti.
- M5: klaim + bukti dataset (abstrak), tanpa NLI dan tanpa decision engine.

Prompt tetap dan dipublikasikan (PROMPTS). Setiap item mencatat model yang benar-benar menjawab, karena
router seperti 9Router dapat berpindah model lewat fallback. Kunci API dibaca dari env dan tidak dicatat.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel

from app.decision_engine import Decision, DecisionThresholds
from app.lab import LabItem, Prediction, provided_metadata

LlmMethod = Literal["M4", "M5"]
PROMPT_VERSION = "llm-judge-v1"

SYSTEM = (
    "You are a careful scientific fact-checker. Decide whether the cited publication supports the claim. "
    "Use only the information given. If it does not let you decide, answer NOT_ENOUGH_INFO. "
    'Reply with ONE JSON object only: {"label": "SUPPORT" | "CONTRADICT" | "NOT_ENOUGH_INFO", '
    '"rationale": "<one sentence>"}.'
)
PROMPTS: dict[str, str] = {
    "M4": "Claim: {claim}\nCited publication title: {title}",
    "M5": "Claim: {claim}\nCited publication title: {title}\nAbstract: {abstract}",
}
LABEL_MAP = {
    "SUPPORT": "supported",
    "CONTRADICT": "contradictory",
    "NOT_ENOUGH_INFO": "insufficient_evidence",
}
BACKOFF = 1.0  # faktor jeda antar-percobaan (tes memakai 0)
PARSE_FAILED = "unverified"  # tidak terbaca/galat setelah semua percobaan → dihitung sebagai abstain


def prompt_sha256() -> str:
    blob = json.dumps({"system": SYSTEM, "prompts": PROMPTS, "labels": LABEL_MAP}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


class Trace(BaseModel):
    citation_id: str
    model_requested: str
    model_answered: str | None = None
    label_raw: str | None = None
    rationale: str | None = None
    parse_ok: bool = False
    attempts: int = 0
    latency_ms: int = 0
    finish_reason: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None
    error: str | None = None
    skipped: bool = False  # tidak terkirim karena 9Router/endpoint terputus; diulang lewat --resume


@dataclass(frozen=True)
class Endpoint:
    base_url: str
    api_key: str
    model: str
    allow_http: bool = False

    def check(self) -> None:
        u = urlparse(self.base_url)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError("base_url tidak valid")
        if u.scheme == "http" and not self.allow_http:
            raise ValueError("base_url memakai http; set allow_http untuk eksperimen ini secara eksplisit")


OFFLINE_SKIP = "dilewati: endpoint LLM terputus (server mati atau tidak terjangkau)"
CONNECTION_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError)
StatusState = Literal["connected", "offline", "unauthorized", "model_unavailable", "error"]
STATUS_TEXT: dict[str, str] = {
    "connected": "Terhubung: endpoint aktif dan model menjawab.",
    "offline": "Tidak terhubung: server mati atau tidak terjangkau. Nyalakan 9Router lalu cek lagi.",
    "unauthorized": "Ditolak: kunci API salah atau sudah dicabut.",
    "model_unavailable": "Server aktif, tetapi model sedang tidak tersedia (kuota/penyedia). Coba lagi.",
    "error": "Galat lain; lihat detail.",
}


class LinkStatus(BaseModel):
    state: StatusState
    message: str
    detail: str | None = None
    latency_ms: int | None = None
    models_listed: int | None = None
    model_listed: bool | None = None
    answered_by: str | None = None


class Link:
    """Pemutus sirkuit: setelah `limit` galat koneksi berturut-turut, endpoint dianggap mati dan sisa item
    tidak dikirim (ditandai skipped) agar tidak tercatat sebagai jawaban model."""

    def __init__(self, limit: int = 4) -> None:
        self.limit, self.streak, self.offline = limit, 0, False

    def failed(self) -> None:
        self.streak += 1
        if self.streak >= self.limit:
            self.offline = True

    def ok(self) -> None:
        self.streak = 0


async def check_status(ep: Endpoint, transport: httpx.AsyncBaseTransport | None = None) -> LinkStatus:
    """Cek status sebelum dipakai: GET /models (dengan kunci), lalu satu panggilan kecil ke model."""
    ep.check()
    base = ep.base_url.rstrip("/")
    h = {"Authorization": f"Bearer {ep.api_key}"}

    def st(state: StatusState, **kw: Any) -> LinkStatus:
        return LinkStatus(state=state, message=STATUS_TEXT[state], **kw)

    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10), transport=transport) as c:
        try:
            r = await c.get(f"{base}/models", headers=h)
        except (*CONNECTION_ERRORS, httpx.ReadTimeout) as exc:
            return st("offline", detail=type(exc).__name__)
        except httpx.HTTPError as exc:
            return st("error", detail=type(exc).__name__)
        if r.status_code in (401, 403):
            return st("unauthorized", detail=f"HTTP {r.status_code}")
        if r.status_code != 200:
            return st("error", detail=f"GET /models HTTP {r.status_code}: {r.text[:160]}")
        try:
            ids = [m.get("id") for m in r.json().get("data", [])]
        except (json.JSONDecodeError, AttributeError):
            ids = []
        body = {
            "model": ep.model,
            "stream": False,
            "temperature": 0,
            "max_tokens": 512,
            "messages": [{"role": "user", "content": "Reply with the single word OK."}],
        }
        try:
            r2 = await c.post(f"{base}/chat/completions", headers=h, json=body)
        except (*CONNECTION_ERRORS, httpx.ReadTimeout) as exc:
            return st("offline", detail=f"chat: {type(exc).__name__}", models_listed=len(ids))
        except httpx.HTTPError as exc:
            return st("error", detail=f"chat: {type(exc).__name__}", models_listed=len(ids))
    ms = int((time.perf_counter() - t0) * 1000)
    common = {"latency_ms": ms, "models_listed": len(ids), "model_listed": ep.model in ids}
    if r2.status_code == 200:
        try:
            who = r2.json().get("model")
        except json.JSONDecodeError:
            who = None
        return st("connected", answered_by=who, **common)
    if r2.status_code in (401, 403):
        return st("unauthorized", detail=f"chat HTTP {r2.status_code}", **common)
    if transient(r2.status_code, r2.text):
        return st("model_unavailable", detail=f"chat HTTP {r2.status_code}: {r2.text[:160]}", **common)
    return st("error", detail=f"chat HTTP {r2.status_code}: {r2.text[:160]}", **common)


def parse_content(text: str) -> tuple[str | None, str | None]:
    """Ambil label & alasan dari jawaban; toleran terhadap teks di sekitar JSON."""
    if "{" in text and "}" in text:
        try:
            obj = json.loads(text[text.index("{") : text.rindex("}") + 1])
            label = str(obj.get("label", "")).strip().upper().replace(" ", "_")
            if label in LABEL_MAP:
                return label, (str(obj.get("rationale")) if obj.get("rationale") else None)
        except (json.JSONDecodeError, AttributeError):
            pass
    up = text.upper()
    hits = [lab for lab in LABEL_MAP if lab in up]
    return (hits[0], None) if len(hits) == 1 else (None, None)


TRANSIENT_HINTS = ("unavailable", "rate limit", "rate_limit", "quota", "overloaded", "capacity", "try again")


def transient(status: int, text: str) -> bool:
    """Galat yang bisa pulih: 408/429/5xx, atau 400 dari router yang membungkus galat upstream sementara
    (mis. 9Router: 'Upstream request failed: Model is unavailable')."""
    if status in (408, 409, 425, 429) or status >= 500:
        return True
    low = text.lower()
    return any(h in low for h in TRANSIENT_HINTS)


def user_message(method: LlmMethod, item: LabItem) -> str:
    return PROMPTS[method].format(
        claim=item.claim_text, title=item.reference_title or "(no title)", abstract=item.abstract or ""
    )


def _usage(j: dict[str, Any]) -> tuple[int | None, int | None, int | None]:
    u = j.get("usage") or {}
    det = u.get("completion_tokens_details") or {}
    return u.get("prompt_tokens"), u.get("completion_tokens"), det.get("reasoning_tokens")


async def judge_one(
    client: httpx.AsyncClient,
    ep: Endpoint,
    method: LlmMethod,
    item: LabItem,
    max_tokens: int,
    retries: int,
    link: Link | None = None,
) -> Trace:
    tr = Trace(citation_id=item.citation_id, model_requested=ep.model)
    body = {
        "model": ep.model,
        "stream": False,
        "temperature": 0,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user_message(method, item)},
        ],
    }
    url = ep.base_url.rstrip("/") + "/chat/completions"
    t0 = time.perf_counter()
    for attempt in range(1, retries + 2):
        if link is not None and link.offline:
            tr.error, tr.skipped = OFFLINE_SKIP, True
            break
        tr.attempts = attempt
        try:
            r = await client.post(url, json=body, headers={"Authorization": f"Bearer {ep.api_key}"})
        except httpx.HTTPError as exc:
            tr.error = f"{type(exc).__name__}"
            if link is not None and isinstance(exc, CONNECTION_ERRORS):
                link.failed()
            await asyncio.sleep(min(30, 2**attempt) * BACKOFF)
            continue
        if link is not None:
            link.ok()
        if r.status_code != 200:
            tr.error = f"HTTP {r.status_code}: {r.text[:240]}"
            if r.status_code in (400, 401, 403, 404, 410) and not transient(r.status_code, r.text):
                break  # tidak akan pulih dengan mengulang
            await asyncio.sleep(min(120, 5 * 2**attempt) * BACKOFF)
            continue
        try:
            j = r.json()
        except json.JSONDecodeError:
            tr.error = "jawaban bukan JSON"
            continue
        ch = (j.get("choices") or [{}])[0]
        tr.model_answered = j.get("model")
        tr.finish_reason = ch.get("finish_reason")
        tr.prompt_tokens, tr.completion_tokens, tr.reasoning_tokens = _usage(j)
        label, rationale = parse_content((ch.get("message") or {}).get("content") or "")
        if label:
            tr.label_raw, tr.rationale, tr.parse_ok, tr.error = label, rationale, True, None
            break
        tr.error = f"label tidak terbaca (finish_reason={tr.finish_reason})"
    tr.latency_ms = int((time.perf_counter() - t0) * 1000)
    return tr


def to_prediction(item: LabItem, tr: Trace, method: LlmMethod) -> Prediction:
    pred = LABEL_MAP[tr.label_raw] if tr.parse_ok and tr.label_raw else PARSE_FAILED
    decision = Decision(
        final_status=pred,  # type: ignore[arg-type]
        rules_fired=[f"{method}_llm_{PROMPT_VERSION}" + ("" if tr.parse_ok else "_unparsed")],
        thresholds=DecisionThresholds(),
    )
    return Prediction(
        citation_id=item.citation_id,
        split=item.split,
        error_origin=item.error_origin,
        gold=item.ground_truth,
        pred=pred,
        decision=decision,
        metadata=provided_metadata(item),
        timings_ms={"total": tr.latency_ms},
    )


async def judge_items(
    items: list[LabItem],
    ep: Endpoint,
    method: LlmMethod,
    concurrency: int = 3,
    max_tokens: int = 4096,
    retries: int = 3,
    progress_every: int = 25,
    transport: httpx.AsyncBaseTransport | None = None,
    reuse: dict[str, tuple[Prediction, Trace]] | None = None,
) -> list[tuple[Prediction, Trace]]:
    """reuse: item yang sudah terbaca dari run sebelumnya (model & prompt sama) tidak dikirim ulang."""
    ep.check()
    todo = [i for i in items if not reuse or i.citation_id not in reuse]
    sem = asyncio.Semaphore(concurrency)
    link = Link()
    done = 0

    async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=20), transport=transport) as client:

        async def one(it: LabItem) -> tuple[Prediction, Trace]:
            nonlocal done
            async with sem:
                tr = await judge_one(client, ep, method, it, max_tokens, retries, link)
            done += 1
            if progress_every and done % progress_every == 0:
                print(f"  {method}: {done}/{len(todo)}", flush=True)
            return to_prediction(it, tr, method), tr

        rows = list(await asyncio.gather(*(one(i) for i in todo)))
    by_id = {p.citation_id: (p, t) for p, t in rows} | (reuse or {})
    return [by_id[i.citation_id] for i in items]


def load_reusable(run_dir: Path, model: str, method: LlmMethod) -> dict[str, tuple[Prediction, Trace]]:
    """Ambil item yang berhasil dari run sebelumnya; tolak bila model, metode, atau prompt berbeda."""
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    llm = cfg.get("llm") or {}
    if (
        cfg.get("method") != method
        or llm.get("model_requested") != model
        or llm.get("prompt_sha256") != prompt_sha256()
    ):
        raise ValueError("run sebelumnya memakai metode/model/prompt lain; tidak bisa dilanjutkan")
    preds = {
        p.citation_id: p
        for p in (
            Prediction.model_validate_json(x)
            for x in (run_dir / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
            if x.strip()
        )
    }
    out: dict[str, tuple[Prediction, Trace]] = {}
    for line in (run_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            t = Trace.model_validate_json(line)
            if t.parse_ok and t.citation_id in preds:
                out[t.citation_id] = (preds[t.citation_id], t)
    return out


def summarize(traces: list[Trace]) -> dict[str, Any]:
    from collections import Counter

    lat = sorted(t.latency_ms for t in traces)
    pt = [t.prompt_tokens for t in traces if t.prompt_tokens is not None]
    ct = [t.completion_tokens for t in traces if t.completion_tokens is not None]
    return {
        "n": len(traces),
        "parse_ok": sum(t.parse_ok for t in traces),
        "failed": sum(not t.parse_ok and not t.skipped for t in traces),
        "skipped_offline": sum(t.skipped for t in traces),
        "errors": dict(Counter((t.error or "")[:60] for t in traces if t.error).most_common(8)),
        "models_answered": dict(Counter(t.model_answered or "(tidak ada)" for t in traces)),
        "latency_ms_median": lat[len(lat) // 2] if lat else None,
        "latency_ms_p90": lat[int(len(lat) * 0.9)] if lat else None,
        "prompt_tokens_mean": round(sum(pt) / len(pt), 1) if pt else None,
        "completion_tokens_mean": round(sum(ct) / len(ct), 1) if ct else None,
        "finish_reasons": dict(Counter(t.finish_reason or "-" for t in traces)),
    }
