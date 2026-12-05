"""Model asli (unduh dari Hugging Face). Dijalankan di CI: `pytest -m ml -o addopts=""`.

Uji ini memeriksa kewarasan (urutan relatif skor) dan integrasi, BUKAN performa riset.
Performa diukur di Lab pada dataset beranotasi (docs/16).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.metadata_verification import MetadataThresholds, MetadataVerifier, ReferenceInput
from app.model_management import REGISTRY, ModelManager
from app.pipeline import CitationInput, PipelineConfig, verify_citation

from ..test_pipeline import IDS, PUB, Fake, Reg

pytestmark = pytest.mark.ml


@pytest.fixture(scope="session")
def models() -> ModelManager:
    root = Path(os.environ.get("CITENALAR_TEST_MODELS_DIR") or Path.home() / ".cache" / "citenalar-test")
    mm = ModelManager(root)
    for mid in REGISTRY:
        if not mm.state(mid).installed:
            mm.download(mid)
    return mm


def test_manifest_records_commit_and_hashes(models: ModelManager) -> None:
    for mid, spec in REGISTRY.items():
        m = models.manifest(mid)
        assert m is not None and len(m.revision) == 40 and m.files
        assert m.license == spec.license
        assert models.verify(mid) == []
        print(f"MODEL {mid} {spec.repo_id}@{m.revision} files={len(m.files)}")  # dicatat untuk pinning


def test_nli_relative_order(models: ModelManager) -> None:
    nli = models.nli()
    premise = ["A man is playing a guitar on a stage in front of an audience."]
    ent = nli.predict(premise, "A man is playing an instrument.")[0]
    con = nli.predict(premise, "Nobody is playing any music.")[0]
    assert ent.entail > ent.contradict and ent.entail > ent.neutral
    assert con.contradict > con.entail
    assert abs(ent.entail + ent.neutral + ent.contradict - 1.0) < 1e-4


def test_embedding_relative_order(models: ModelManager) -> None:
    emb = models.embedder()
    a = "Neural networks improved speech recognition accuracy."
    assert emb.similarity(a, "Deep models reduced errors in recognizing spoken words.") > emb.similarity(
        a, "The recipe needs two cups of flour and an egg."
    )
    assert emb.encode(["x"]).shape == (1, 384)


async def test_m7_pipeline_with_real_models(models: ModelManager) -> None:
    verifier = MetadataVerifier(
        Reg(*(Fake(p, by_doi={"10.1038/nature14539": PUB}) for p in IDS)), MetadataThresholds(timeout_s=5)
    )  # type: ignore[arg-type]
    ref = ReferenceInput(doi="10.1038/nature14539", title="Deep learning", year=2015)
    sup = await verify_citation(
        CitationInput(
            claim="Convolutional networks improved object recognition in photographs.", reference=ref
        ),
        PipelineConfig(method="M7", providers=IDS),
        verifier,
        models,
    )
    assert sup.decision.final_status == "supported", (sup.nli, sup.decision.rules_fired)
    assert sup.evidence and sup.models["nli"].startswith("MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli@")
    neg = await verify_citation(
        CitationInput(
            claim="Convolutional networks made object recognition in photographs worse.", reference=ref
        ),
        PipelineConfig(method="M7", providers=IDS),
        verifier,
        models,
    )
    assert neg.decision.final_status != "supported", (neg.nli, neg.decision.rules_fired)
    print("TIMINGS M7", sup.timings_ms, neg.timings_ms)
