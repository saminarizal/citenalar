"""Uji koneksi 9Router untuk baseline LLM-judge (Lab tesis). Kunci dibaca dari env dan tidak dicetak.

Hanya mengirim pasangan klaim-abstrak SINTETIS (bukan data pengguna). Mencatat model yang benar-benar
menjawab di setiap panggilan, karena model "combo" 9Router bisa berpindah model lewat fallback.
"""

from __future__ import annotations

import json
import os
import sys
import time
from urllib.parse import urlparse

import httpx

BASE = os.environ.get("NINEROUTER_BASE_URL", "").strip().rstrip("/")
KEY = os.environ.get("NINEROUTER_API_KEY", "").strip()
MODELS = [m.strip() for m in os.environ.get("NINEROUTER_MODEL", "AgentCombo").split(",") if m.strip()]
MODEL = MODELS[0]
ALLOW_HTTP = os.environ.get("ALLOW_INSECURE_HTTP", "") == "1"

PROMPT = (
    "You verify whether an abstract supports a scientific claim. Reply with ONE JSON object only: "
    '{"label": "SUPPORT" | "CONTRADICT" | "NOT_ENOUGH_INFO", "rationale": "<one sentence>"}.'
)
CASES = [
    (
        "SUPPORT",
        "Regular aerobic exercise lowers resting blood pressure in adults with hypertension.",
        "In a 12-week randomized trial of 120 adults with stage 1 hypertension, the aerobic training group "
        "showed a mean reduction of 7 mmHg in resting systolic blood pressure versus no change in controls.",
    ),
    (
        "CONTRADICT",
        "Vitamin X supplementation reduces fracture risk in older women.",
        "In a randomized trial of 2,000 women over 70, vitamin X supplementation did not reduce fractures; "
        "the supplemented group had a higher fracture rate (hazard ratio 1.26).",
    ),
    (
        "NOT_ENOUGH_INFO",
        "Drug Y improves memory in patients with Alzheimer's disease.",
        "We describe the synthesis and crystal structure of compound Y and its solubility in water.",
    ),
]


def parse_body(raw: str) -> tuple[dict, str, str]:
    """JSON biasa, atau stream (SSE 'data: ...' / JSON per baris): gabungkan potongan isi."""
    try:
        j = json.loads(raw)
        return j, (j.get("choices") or [{}])[0].get("message", {}).get("content") or "", "json"
    except json.JSONDecodeError:
        pass
    parts, last = [], {}
    for line in raw.splitlines():
        line = line.strip().removeprefix("data:").strip()
        if not line or line == "[DONE]":
            continue
        try:
            chunk = json.loads(line)
        except json.JSONDecodeError:
            continue
        last = chunk | {"usage": chunk.get("usage") or last.get("usage")}
        ch = (chunk.get("choices") or [{}])[0]
        parts.append((ch.get("delta") or {}).get("content") or (ch.get("message") or {}).get("content") or "")
    return last, "".join(parts), "stream"


def main() -> int:
    print("base_url ada:", bool(BASE), "| kunci ada:", bool(KEY), "| model:", MODEL)
    if not BASE or not KEY:
        print("GAGAL: secret NINEROUTER_BASE_URL / NINEROUTER_API_KEY tidak terbaca.")
        return 1
    u = urlparse(BASE)
    print("skema:", u.scheme, "| host:", u.hostname, "| port:", u.port)
    if u.scheme != "https":
        if not ALLOW_HTTP:
            print("DITOLAK: alamat bukan https dan ALLOW_INSECURE_HTTP tidak diset.")
            return 1
        print("PERINGATAN: koneksi TIDAK terenkripsi (http). Kunci dikirim tanpa enkripsi.")
    h = {"Authorization": f"Bearer {KEY}"}
    with httpx.Client(timeout=120) as c:
        t = time.perf_counter()
        try:
            r = c.get(f"{BASE}/models", headers=h)
            ids = [m.get("id") for m in r.json().get("data", [])] if r.status_code == 200 else []
            print(
                f"GET /models -> {r.status_code} ({time.perf_counter() - t:.1f}s), {len(ids)} model;"
                f" '{MODEL}' ada: {MODEL in ids}; mirip: {[i for i in ids if 'citenalar' in str(i).lower()]}"
            )
            print("  contoh model:", ids[:15])
        except Exception as exc:
            print("GET /models GALAT:", type(exc).__name__, str(exc)[:200])
            return 1
        r = c.get(f"{BASE}/models")
        print(f"GET /models TANPA kunci -> {r.status_code} (harus 401/403 bila 'require API key' aktif)")

        for model in MODELS:
            print(f"\n=== model diminta: {model} ===")
            ok = 0
            for rnd in range(2):
                for gold, claim, abstract in CASES:
                    body = {
                        "model": model,
                        "stream": False,
                        "temperature": 0,
                        "max_tokens": 4096,
                        "messages": [
                            {"role": "system", "content": PROMPT},
                            {"role": "user", "content": f"Claim: {claim}\nAbstract: {abstract}"},
                        ],
                    }
                    t = time.perf_counter()
                    try:
                        r = c.post(f"{BASE}/chat/completions", headers=h, json=body)
                    except Exception as exc:
                        print(f"[{rnd}] {gold}: GALAT {type(exc).__name__} {str(exc)[:150]}")
                        continue
                    dt = time.perf_counter() - t
                    if r.status_code != 200:
                        print(f"[{rnd}] {gold}: HTTP {r.status_code} {r.text[:200]}")
                        continue
                    j, txt, fmt = parse_body(r.text)
                    if rnd == 0 and gold == "SUPPORT":
                        print(
                            f"  format jawaban: {fmt}; content-type={r.headers.get('content-type')}; "
                            f"200 char awal: {r.text[:200]!r}"
                        )
                    label = None
                    if "{" in txt and "}" in txt:
                        try:
                            label = json.loads(txt[txt.index("{") : txt.rindex("}") + 1]).get("label")
                        except json.JSONDecodeError:
                            label = None
                    ok += label == gold
                    hdr = {
                        k: v for k, v in r.headers.items() if "model" in k.lower() or "provider" in k.lower()
                    }
                    print(
                        f"[{rnd}] gold={gold} pred={label} | model_dijawab={j.get('model')!r} hdr={hdr} "
                        f"| {dt:.1f}s | usage={j.get('usage')}"
                    )
            print(f"\nBenar {ok}/{2 * len(CASES)} (uji koneksi, BUKAN evaluasi).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
