"""NLI premis (evidence) → hipotesis (klaim) dengan model lokal (HCV-RAG S5).

Label dibaca dari `config.id2label` model (tidak di-hardcode). Premis panjang dipotong
(`truncation="only_first"`, maks 512 token) — evidence sudah dipecah menjadi potongan pendek.
Agregasi lintas potongan: E = maks entailment, C = maks contradiction, N = netral dari potongan
dengan E tertinggi. Keterbatasan: angka, negasi, kondisi eksperimen; domain shift dari MNLI/FEVER.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel


class NLIScores(BaseModel):
    entail: float
    neutral: float
    contradict: float


class NLIAggregate(BaseModel):
    entail: float
    neutral: float
    contradict: float
    best_entail_index: int
    best_contradict_index: int
    per_chunk: list[NLIScores]


def canonical_label(name: str) -> str | None:
    n = name.lower().replace("_", " ").strip()
    if n.startswith("entail") and "not" not in n:
        return "entail"
    if n.startswith("neutral"):
        return "neutral"
    if n.startswith("contradict"):
        return "contradict"
    return None


def aggregate(scores: list[NLIScores]) -> NLIAggregate:
    if not scores:
        raise ValueError("Tidak ada potongan evidence untuk NLI.")
    be = max(range(len(scores)), key=lambda i: scores[i].entail)
    bc = max(range(len(scores)), key=lambda i: scores[i].contradict)
    return NLIAggregate(
        entail=round(scores[be].entail, 6),
        neutral=round(scores[be].neutral, 6),
        contradict=round(scores[bc].contradict, 6),
        best_entail_index=be,
        best_contradict_index=bc,
        per_chunk=scores,
    )


class NLIModel:
    def __init__(self, path: Path, tag: str, max_length: int = 512) -> None:
        import os

        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        from app.model_management import configure_threads, select_device

        configure_threads()
        self.torch = torch
        self.device = select_device()
        self.tokenizer = AutoTokenizer.from_pretrained(str(path))
        self.model = AutoModelForSequenceClassification.from_pretrained(str(path)).to(self.device).eval()
        id2label: dict[int, str] = {int(k): v for k, v in self.model.config.id2label.items()}
        self.index: dict[str, int] = {}
        for i, name in id2label.items():
            c = canonical_label(name)
            if c:
                self.index[c] = i
        if set(self.index) != {"entail", "neutral", "contradict"}:
            raise ValueError(f"Label model tidak dikenali sebagai NLI 3 kelas: {id2label}")
        self.tag = tag
        self.max_length = max_length

    def predict(self, premises: list[str], hypothesis: str, batch_size: int = 8) -> list[NLIScores]:
        out: list[NLIScores] = []
        torch: Any = self.torch
        with torch.inference_mode():
            for i in range(0, len(premises), batch_size):
                batch = premises[i : i + batch_size]
                enc = self.tokenizer(
                    batch,
                    [hypothesis] * len(batch),
                    truncation="only_first",
                    max_length=self.max_length,
                    padding=True,
                    return_tensors="pt",
                ).to(self.device)
                probs = torch.softmax(self.model(**enc).logits.float(), dim=-1).cpu().tolist()
                for p in probs:
                    out.append(
                        NLIScores(
                            entail=p[self.index["entail"]],
                            neutral=p[self.index["neutral"]],
                            contradict=p[self.index["contradict"]],
                        )
                    )
        return out
