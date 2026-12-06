"""Pipeline HCV-RAG & baseline dengan model palsu (deterministik, tanpa torch)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from app.academic_retrieval.metadata_normalizer import Author, Identifiers, Publication
from app.evidence_retrieval import EvidenceChunk, UserEvidence, chunks_from_user, windows
from app.hybrid_retrieval import BM25, ExactVectorIndex, max_retrieval_score, retrieve
from app.metadata_verification import MetadataThresholds, MetadataVerifier, ReferenceInput
from app.model_management import REGISTRY, ModelManager, ModelUnavailable
from app.nli import NLIScores, aggregate, canonical_label
from app.pipeline import CitationInput, PipelineConfig, verify_citation
from app.semantic_verification import TfidfModel, tokenize

from .test_verification import IDS, Fake, Reg

T = "2026-12-05T00:00:00+00:00"
# Teks sintetis (ditulis untuk test, bukan kutipan publikasi mana pun).
ABSTRACT = (
    "Layered neural networks learn useful features directly from raw data. "
    "In our evaluation they reduced word error rates in speech recognition benchmarks. "
    "Convolutional variants improved object recognition in photographs and video. "
    "Recurrent variants were effective for sequential inputs such as sentences."
)
PUB = Publication(
    provider="x",
    title="Deep learning",
    year=2015,
    abstract=ABSTRACT,
    authors=[Author(name="Yann LeCun")],
    identifiers=Identifiers(doi="10.1038/nature14539"),
    retrieved_at=T,
)


# --------------------------------------------------------------- fakes
class FakeEmbedder:
    """Bag-of-words hashing embedder: deterministik, cosine ≈ tumpang-tindih kata."""

    tag = "fake-embedder@0"

    def encode(self, texts: list[str]) -> Any:
        out = np.zeros((len(texts), 64), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in tokenize(t):
                out[i, sum(map(ord, w)) % 64] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return out / norms

    def similarity(self, a: str, b: str) -> float:
        v = self.encode([a, b])
        return float((v[0] * v[1]).sum())


class FakeNLI:
    """Entail bila semua kata klaim ada di premis; contradict bila premis memuat 'not' + kata klaim."""

    tag = "fake-nli@0"

    def predict(self, premises: list[str], hypothesis: str, batch_size: int = 8) -> list[NLIScores]:
        h = set(tokenize(hypothesis))
        out = []
        for p in premises:
            words = set(tokenize(p))
            if " not " in f" {p.lower()} " and h & words:
                out.append(NLIScores(entail=0.05, neutral=0.15, contradict=0.80))
            elif h <= words:
                out.append(NLIScores(entail=0.90, neutral=0.08, contradict=0.02))
            else:
                out.append(NLIScores(entail=0.10, neutral=0.85, contradict=0.05))
        return out


class FakeModels:
    def embedder(self, _: str | None = None) -> FakeEmbedder:
        return FakeEmbedder()

    def nli(self, _: str | None = None) -> FakeNLI:
        return FakeNLI()


def verifier(pub: Publication | None = PUB) -> MetadataVerifier:
    by = {"10.1038/nature14539": pub} if pub else {}
    return MetadataVerifier(Reg(*(Fake(p, by_doi=by) for p in IDS)), MetadataThresholds(timeout_s=5))  # type: ignore[arg-type]


REF = ReferenceInput(doi="10.1038/nature14539", title="Deep learning", year=2015)


# --------------------------------------------------------------- units
def test_windows_and_user_chunks() -> None:
    assert windows(["a.", "b.", "c.", "d.", "e."], 3, 2) == ["a. b. c.", "c. d. e."]
    assert windows(["a."], 3, 2) == ["a."]
    ch = chunks_from_user([UserEvidence(text="One. Two. Three.\n\nFour. Five.", label="pdf")], "10.1/x")
    assert [c.text for c in ch] == ["One. Two. Three.", "Four. Five."] and ch[
        0
    ].source_type == "user_document"


def test_bm25_prefers_matching_terms() -> None:
    s = BM25(["cats purr loudly", "dogs bark", "cats and dogs"]).scores("cats purr")
    assert s[0] > s[2] > s[1] == 0.0


def test_exact_index_and_retrieve_modes() -> None:
    idx = ExactVectorIndex(np.eye(3, dtype=np.float32))
    assert idx.search(np.array([0, 1, 0], dtype=np.float32), 2)[0] == (1, 1.0)
    chunks = [
        EvidenceChunk(id=str(i), text=t, source_type="abstract")
        for i, t in enumerate(["speech recognition improved", "images and video", "sequential text data"])
    ]
    hy = retrieve("speech recognition", chunks, FakeEmbedder(), k=2, mode="hybrid")
    assert hy[0].chunk.id == "0" and hy[0].dense is not None and max_retrieval_score(hy) is not None
    bm = retrieve("speech recognition", chunks, None, k=3, mode="bm25")
    assert bm[0].chunk.id == "0" and bm[0].dense is None and max_retrieval_score(bm) is None
    with pytest.raises(ValueError):
        retrieve("x", chunks, None, mode="dense")


def test_tfidf_similarity() -> None:
    m = TfidfModel().fit(["deep learning vision", "soil chemistry nitrogen", "speech recognition deep"])
    assert m.similarity("deep learning", "deep learning vision") > m.similarity(
        "deep learning", "soil chemistry"
    )
    assert m.similarity("", "x") == 0.0


def test_nli_label_mapping_and_aggregate() -> None:
    assert [canonical_label(x) for x in ["ENTAILMENT", "neutral", "contradiction", "not_entailment"]] == [
        "entail",
        "neutral",
        "contradict",
        None,
    ]
    a = aggregate(
        [
            NLIScores(entail=0.1, neutral=0.8, contradict=0.1),
            NLIScores(entail=0.7, neutral=0.2, contradict=0.1),
        ]
    )
    assert (a.entail, a.neutral, a.contradict, a.best_entail_index) == (0.7, 0.2, 0.1, 1)
    with pytest.raises(ValueError):
        aggregate([])


def test_model_manager_reports_not_installed(tmp_path: Path) -> None:
    mm = ModelManager(tmp_path)
    assert {s.spec.id for s in mm.states()} == set(REGISTRY) and not any(s.installed for s in mm.states())
    with pytest.raises(ModelUnavailable):
        mm.require("deberta-v3-base-nli")
    assert (
        REGISTRY["deberta-v3-base-nli"].license == "mit" and REGISTRY["minilm-l6-v2"].license == "apache-2.0"
    )


# ------------------------------------------------------------ pipeline
async def test_m7_supported_from_abstract() -> None:
    claim = "Convolutional variants improved object recognition in photographs and video."
    r = await verify_citation(
        CitationInput(claim=claim, reference=REF),
        PipelineConfig(method="M7", providers=IDS),
        verifier(),
        FakeModels(),
    )  # type: ignore[arg-type]
    assert r.metadata.existence == "found"
    assert r.decision.final_status == "supported", r.decision.rules_fired
    assert (
        r.support is not None
        and r.support.evidence_scope == "abstract"
        and r.support.evidence_count == len(r.evidence)
    )
    assert r.evidence[0].chunk.source_type == "abstract" and r.evidence[0].chunk.doi == "10.1038/nature14539"
    assert r.models == {"embedding": "fake-embedder@0", "nli": "fake-nli@0"}
    assert "nli" in r.timings_ms and "retrieval" in r.timings_ms


async def test_m7_abstract_only_not_entailed_is_insufficient_not_unsupported() -> None:
    claim = "Quantum annealing reduced protein folding error in yeast."
    r = await verify_citation(
        CitationInput(claim=claim, reference=REF),
        PipelineConfig(method="M7", providers=IDS),
        verifier(),
        FakeModels(),
    )  # type: ignore[arg-type]
    assert r.decision.final_status in ("insufficient_evidence", "irrelevant_citation")


async def test_m7_user_document_contradiction() -> None:
    doc = UserEvidence(
        text="Our experiments show that layered neural networks did not reduce word error rates in speech recognition."
    )
    no_abstract = PUB.model_copy(update={"abstract": None})
    r = await verify_citation(
        CitationInput(
            claim="Layered neural networks reduced word error rates in speech recognition.",
            reference=REF,
            evidence_texts=[doc],
        ),
        PipelineConfig(method="M7", providers=IDS),
        verifier(no_abstract),
        FakeModels(),  # type: ignore[arg-type]
    )
    assert r.support is not None and r.support.evidence_scope == "user_document"
    assert r.decision.final_status == "contradictory"


async def test_m7_conflicting_sources_are_flagged() -> None:
    doc = UserEvidence(
        text="Our experiments show that layered neural networks did not reduce word error rates in speech recognition."
    )
    r = await verify_citation(
        CitationInput(
            claim="Layered neural networks reduced word error rates in speech recognition.",
            reference=REF,
            evidence_texts=[doc],
        ),
        PipelineConfig(method="M7", providers=IDS),
        verifier(),
        FakeModels(),  # type: ignore[arg-type]
    )
    # entailment maks (abstrak) > contradiction maks (dokumen) → supported, tetapi konflik dilaporkan
    assert r.decision.final_status == "supported"
    assert any(f.type == "conflicting_evidence" for f in r.decision.findings)


async def test_m6_uses_whole_abstract_without_retrieval() -> None:
    r = await verify_citation(
        CitationInput(
            claim="Recurrent variants were effective for sequential inputs such as sentences.", reference=REF
        ),
        PipelineConfig(method="M6", providers=IDS),
        verifier(),
        FakeModels(),
    )  # type: ignore[arg-type]
    assert r.evidence == [] and r.support is not None and r.support.evidence_count == 1
    assert r.decision.final_status == "supported"


async def test_m1_m2_m3_baselines() -> None:
    inp = CitationInput(
        claim="Layered neural networks reduced word error rates in speech recognition benchmarks.",
        reference=REF,
    )
    m1 = await verify_citation(inp, PipelineConfig(method="M1", providers=IDS), verifier(), FakeModels())  # type: ignore[arg-type]
    assert m1.decision.final_status == "insufficient_evidence" and m1.support is None
    m2 = await verify_citation(
        inp, PipelineConfig(method="M2", providers=IDS, similarity_threshold=0.1), verifier(), FakeModels()
    )  # type: ignore[arg-type]
    assert (
        m2.similarity is not None
        and m2.decision.final_status == "supported"
        and any(r.startswith("B1:tfidf") for r in m2.decision.rules_fired)
    )
    m3 = await verify_citation(
        inp, PipelineConfig(method="M3", providers=IDS, similarity_threshold=0.99), verifier(), FakeModels()
    )  # type: ignore[arg-type]
    assert m3.decision.final_status == "unsupported" and m3.models["embedding"] == "fake-embedder@0"


async def test_not_found_never_reaches_nli() -> None:
    r = await verify_citation(
        CitationInput(
            claim="x claim text",
            reference=ReferenceInput(doi="10.9999/zzz", title="Nothing here at all title"),
        ),
        PipelineConfig(method="M7", providers=IDS),
        verifier(None),
        FakeModels(),
    )  # type: ignore[arg-type]
    assert r.decision.final_status == "suspected_fabricated" and r.nli is None and r.evidence == []
