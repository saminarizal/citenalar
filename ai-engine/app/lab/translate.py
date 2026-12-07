"""Terjemahan mesin klaim SciFact ke bahasa Indonesia untuk uji lintas bahasa (Lab saja, tidak dikirim ke
pengguna).

Data SciFact berbahasa Inggris, sedangkan model multibahasa ditambahkan untuk klaim berbahasa Indonesia.
Untuk mengukurnya, klaim diterjemahkan dengan model MT terbuka (default Helsinki-NLP/opus-mt-en-id,
lisensi CC-BY 4.0), abstrak tetap bahasa Inggris, label tidak berubah. Hasilnya data "silver": terjemahan
mesin bisa menggeser makna, jadi angka dari set ini dilaporkan terpisah dan dengan catatan itu. Butuh
jaringan dan paket `sentencepiece` (dipasang sementara di CI dengan `uv run --with`).
"""

from __future__ import annotations

from typing import Any

from app.lab import LabItem

DEFAULT_MT = "Helsinki-NLP/opus-mt-en-id"


def translate_claims(
    items: list[LabItem], model_name: str = DEFAULT_MT, batch_size: int = 16
) -> list[LabItem]:
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    tok: Any = AutoTokenizer.from_pretrained(model_name)
    model: Any = AutoModelForSeq2SeqLM.from_pretrained(model_name).eval()
    claims = sorted({i.claim_text for i in items})
    out: dict[str, str] = {}
    import torch

    with torch.inference_mode():
        for k in range(0, len(claims), batch_size):
            batch = claims[k : k + batch_size]
            enc = tok(batch, return_tensors="pt", padding=True, truncation=True, max_length=256)
            gen = model.generate(**enc, max_new_tokens=256, num_beams=4)
            for src, txt in zip(batch, tok.batch_decode(gen, skip_special_tokens=True), strict=True):
                out[src] = txt.strip()
    return [
        i.model_copy(
            update={"claim_text": out[i.claim_text], "claim_text_en": i.claim_text, "claim_lang": "id-mt"}
        )
        for i in items
    ]
