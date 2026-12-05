"""Lab runner. Dataset di sini SINTETIS untuk menguji mekanika, bukan untuk melaporkan hasil."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.decision_engine import DecisionThresholds, SupportSignals
from app.lab import (
    LabItem,
    Prediction,
    compute_metrics,
    holm,
    m1_label,
    mcnemar_exact,
    paired_bootstrap_diff,
    provided_metadata,
    run_items,
    tune,
    validate_items,
)
from app.lab import __main__ as lab_cli
from app.lab.scifact import convert
from app.pipeline import PipelineConfig

from .test_pipeline import ABSTRACT, FakeModels, verifier


def item(
    cid: str,
    gold: str,
    split: str = "val",
    group: str | None = None,
    claim: str = "Layered neural networks reduced word error rates in speech recognition benchmarks.",
    **kw: Any,
) -> LabItem:
    return LabItem(
        citation_id=cid,
        claim_text=claim,
        reference_title="Deep learning",
        abstract=ABSTRACT,
        evidence_source_type="abstract",
        ground_truth=gold,
        split=split,  # type: ignore[arg-type]
        source_group=group or f"g-{cid}",
        error_origin="synthetic",
        **kw,
    )


def test_validate_reports_duplicates_unknown_labels_and_leakage() -> None:
    rep = validate_items(
        [item("a", "supported"), item("a", "nope"), item("b", "supported", "test", group="g-a")]
    )
    assert any("duplikat" in e for e in rep.errors) and any("nope" in e for e in rep.errors)
    assert rep.group_leakage == {"g-a": ["test", "val"]}
    assert any("sintetis" in w for w in rep.warnings)


def test_metrics_known_values() -> None:
    gold = ["supported", "supported", "unsupported", "unsupported"]
    pred = ["supported", "unsupported", "unsupported", "insufficient_evidence"]
    m = compute_metrics(gold, pred, n_boot=200)
    # supported: P=1 R=.5 F=.667; unsupported: P=.5 R=.5 F=.5; insufficient: F=0 → macro .3889
    assert m.per_class["supported"].f1 == pytest.approx(0.6667, abs=1e-4)
    assert m.macro_f1 == pytest.approx(0.3889, abs=1e-4)
    assert (
        m.accuracy == 0.5
        and m.abstention_rate == 0.25
        and m.selective_accuracy == pytest.approx(2 / 3, abs=1e-4)
    )
    assert m.confusion["unsupported"]["insufficient_evidence"] == 1
    assert m.macro_f1_ci95 is not None and m.macro_f1_ci95[0] <= m.macro_f1 <= m.macro_f1_ci95[1] + 1e-9
    assert compute_metrics(gold, pred, n_boot=200) == m  # deterministik (seed)


def test_mcnemar_holm_bootstrap() -> None:
    assert mcnemar_exact([True] * 5, [True] * 5) == (0, 0, 1.0)
    b01, b10, p = mcnemar_exact([False] * 10, [True] * 10)
    assert (b01, b10) == (10, 0) and p == pytest.approx(2 / 1024)
    assert holm({"a": 0.01, "b": 0.04, "c": 0.03}) == {"a": 0.03, "c": 0.06, "b": 0.06}
    diff, (lo, hi) = paired_bootstrap_diff(["x", "y"] * 10, ["x", "x"] * 10, ["x", "y"] * 10, n_boot=200)
    assert diff > 0 and lo <= diff <= hi


async def test_run_items_provided_metadata_and_tune_m7() -> None:
    items = [
        item(
            "s1",
            "supported",
            claim="Convolutional variants improved object recognition in photographs and video.",
        ),
        item(
            "s2",
            "supported",
            claim="Recurrent variants were effective for sequential inputs such as sentences.",
        ),
        item(
            "i1", "insufficient_evidence", claim="Quantum annealing reduced protein folding error in yeast."
        ),
    ]
    preds = await run_items(items, PipelineConfig(method="M7"), verifier(), FakeModels(), None, "provided")  # type: ignore[arg-type]
    assert [p.pred for p in preds][:2] == ["supported", "supported"]
    assert all(p.metadata.match_method == "provided" for p in preds)
    res = tune(preds, "M7", DecisionThresholds())
    assert res.best_score == 1.0 and set(res.best) == {"tau_entail", "tau_contra", "tau_abstain"}
    with pytest.raises(ValueError):
        tune([preds[0].model_copy(update={"split": "test"})], "M7", DecisionThresholds())


def test_m1_mapping_is_explicit() -> None:
    from app.decision_engine import decide

    meta = provided_metadata(item("x", "supported"))
    d = decide(meta, None)
    assert d.final_status == "insufficient_evidence" and m1_label(d, meta) == "supported"


def test_tune_similarity_finds_separating_threshold() -> None:
    meta = provided_metadata(item("x", "supported"))
    from app.decision_engine import decide

    base = decide(meta, None)

    def pred(sim: float, gold: str) -> Prediction:
        return Prediction(
            citation_id=str(sim),
            split="val",
            error_origin="synthetic",
            gold=gold,
            pred="?",
            decision=base,
            metadata=meta,
            similarity=sim,
            support=SupportSignals(evidence_scope="abstract", evidence_count=1),
        )

    preds = [
        pred(0.9, "supported"),
        pred(0.8, "supported"),
        pred(0.3, "unsupported"),
        pred(0.2, "unsupported"),
    ]
    res = tune(preds, "M3", DecisionThresholds())
    assert res.best_score == 1.0 and 0.3 < res.best["similarity_threshold"] <= 0.8


def test_scifact_adapter(tmp_path: Path) -> None:
    (tmp_path / "corpus.jsonl").write_text(
        "\n".join(
            json.dumps(d)
            for d in [
                {"doc_id": 11, "title": "Doc eleven", "abstract": ["S one.", "S two."], "structured": False},
                {"doc_id": 22, "title": "Doc twenty-two", "abstract": ["T one."], "structured": False},
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "claims_train.jsonl").write_text(
        json.dumps(
            {
                "id": 1,
                "claim": "C one",
                "evidence": {"11": [{"sentences": [0], "label": "SUPPORT"}]},
                "cited_doc_ids": [11, 22, 11],  # duplikat di data asli → satu item saja
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "claims_dev.jsonl").write_text(
        json.dumps(
            {
                "id": 2,
                "claim": "C two",
                "evidence": {"22": [{"sentences": [0], "label": "CONTRADICT"}]},
                "cited_doc_ids": [22],
            }
        ),
        encoding="utf-8",
    )
    items = convert(tmp_path)
    got = [(i.citation_id, i.split, i.ground_truth, i.source_group) for i in items]
    assert got == [
        ("scifact-1-11", "val", "supported", "s2orc-11"),
        ("scifact-1-22", "val", "insufficient_evidence", "s2orc-22"),
        ("scifact-2-22", "test", "contradictory", "s2orc-22"),
    ]
    assert items[0].abstract == "S one. S two." and items[0].doi is None


def test_cli_end_to_end_m2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ds = tmp_path / "ds.jsonl"
    rows = [
        item("v1", "supported"),
        item("v2", "unsupported", claim="Soil nitrogen chemistry was measured in wheat fields."),
        item("t1", "supported", split="test"),
        item("t2", "unsupported", split="test", claim="Volcanic ash changed ocean salinity."),
    ]
    ds.write_text("\n".join(r.model_dump_json() for r in rows), encoding="utf-8")
    assert lab_cli.main(["validate", str(ds)]) == 0
    runs = tmp_path / "runs"
    common = [
        "--dataset",
        str(ds),
        "--method",
        "M2",
        "--metadata-source",
        "provided",
        "--out-dir",
        str(runs),
        "--models-dir",
        str(tmp_path),
    ]
    assert lab_cli.main(["run", *common, "--split", "val"]) == 0
    val_run = next(runs.iterdir())
    cfg = json.loads((val_run / "config.json").read_text())
    assert cfg["dataset"]["sha256"] and cfg["seed"] == 13 and cfg["metadata_source"] == "provided"
    assert cfg["pipeline_config"]["thresholds"]["provisional"] is True and "libraries" in cfg["environment"]
    tuned = tmp_path / "tuned.json"
    assert lab_cli.main(["tune", str(val_run), "--out", str(tuned)]) == 0
    assert lab_cli.main(["run", *common, "--split", "test", "--thresholds", str(tuned)]) == 0
    test_run = max(runs.iterdir(), key=lambda p: p.stat().st_mtime_ns)
    tcfg = json.loads((test_run / "config.json").read_text())
    assert tcfg["pipeline_config"]["thresholds"]["provisional"] is False
    assert tcfg["pipeline_config"]["thresholds"]["profile"].startswith("tuned:")
    metrics = json.loads((test_run / "metrics.json").read_text())
    assert metrics["all"]["n"] == 2 and "synthetic" in metrics
    assert lab_cli.main(["compare", str(test_run), str(test_run)]) == 0
    out = capsys.readouterr().out
    assert '"p_holm": 1.0' in out
