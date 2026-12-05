"""Perangkat anotasi DS-SUPPORT. Semua teks di sini sintetis."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from pathlib import Path

import pytest

from app.lab import __main__ as lab_cli
from app.lab import load_items, validate_items
from app.lab.annotation import (
    Annotation,
    Candidate,
    adjudicate,
    agreement,
    candidates_from_document,
    cohen_kappa,
    export_csv,
    krippendorff_alpha_nominal,
    read_annotations,
)

from .test_pipeline import verifier

DOC = b"""# Introduction

Layered networks reduced word error rates in speech benchmarks [1]. A later survey reported similar trends [2].

# References

[1] Y. LeCun, Y. Bengio, and G. Hinton, "Deep learning," Nature, vol. 521, 2015, doi: 10.1038/nature14539.
[2] A. Nobody, "An entirely invented survey of nothing in particular," Journal of Nowhere, 2019.
"""


def cand(k: int, group: str = "doc:a") -> Candidate:
    return Candidate(
        item_id=f"i{k}",
        document_id=group.split(":")[1],
        document_name="d.md",
        claim_text=f"Synthetic claim {k}.",
        citation_context=f"Context {k}.",
        reference_raw=f"Ref {k}",
        abstract=f"Synthetic abstract {k}.",
        source_group=group,
    )


def ann(labels: dict[str, str]) -> dict[str, Annotation]:
    return {k: Annotation(item_id=k, label=v) for k, v in labels.items()}


def test_cohen_kappa_known_value() -> None:
    a = ["s", "s", "u", "u", "s"]
    b = ["s", "u", "u", "u", "s"]
    assert cohen_kappa(a, b) == pytest.approx(0.6154, abs=1e-4)
    assert cohen_kappa(["s"] * 3, ["s"] * 3) == 1.0
    assert cohen_kappa([], []) is None


def test_krippendorff_alpha_matches_reference_values() -> None:
    # Nilai pembanding dihitung dengan paket `krippendorff` (PyPI) pada data yang sama.
    letters = "abc"
    d = [[0, 0, 1, 1, 2, 0, None, 1], [0, 1, 1, 1, 2, 0, 2, None], [0, 1, 1, None, 2, 2, 2, 1]]
    units = [[letters[r[u]] for r in d if r[u] is not None] for u in range(8)]  # type: ignore[index]
    assert krippendorff_alpha_nominal(units) == pytest.approx(0.7222, abs=1e-4)
    d2 = [[0, 0, 1, 1, 0], [0, 1, 1, 1, 0]]
    assert krippendorff_alpha_nominal([[letters[r[u]] for r in d2] for u in range(5)]) == pytest.approx(0.64)


def test_export_is_blind_shuffled_per_annotator_and_formula_safe() -> None:
    cs = [cand(k) for k in range(8)]
    cs[0] = cs[0].model_copy(update={"claim_text": "=HYPERLINK('x')"})
    a, b = export_csv(cs, "A"), export_csv(cs, "B")
    rows_a = list(csv.DictReader(io.StringIO(a)))
    assert [r["item_id"] for r in rows_a] != [r["item_id"] for r in csv.DictReader(io.StringIO(b))]
    assert sorted(r["item_id"] for r in rows_a) == sorted(c.item_id for c in cs)
    assert all(r["label"] == "" for r in rows_a)
    assert set(rows_a[0]) == {
        "item_id",
        "claim",
        "context",
        "cited_reference",
        "evidence_abstract",
        "label",
        "confidence",
        "note",
    }  # tidak ada kolom prediksi/gold
    assert any(r["claim"].startswith("'=") for r in rows_a)
    assert export_csv(cs, "A") == a  # deterministik


def test_read_annotations_validates() -> None:
    text = "﻿item_id,label,confidence,note\ni1,Supported,3,ok\ni2,,,\ni3,maybe,,\ni4,skip,5,\ni1,supported,,\n"
    got, errors = read_annotations(text)
    assert got["i1"].label == "supported" and got["i1"].confidence == 3
    assert "i2" not in got  # belum diisi
    assert got["i4"].label == "skip"
    assert (
        any("maybe" in e for e in errors)
        and any("1–3" in e for e in errors)
        and any("ganda" in e for e in errors)
    )


def test_agreement_and_adjudication() -> None:
    cs = [cand(k, "doc:a" if k < 3 else "doc:b") for k in range(6)]
    anns = {
        "A": ann(
            {
                "i0": "supported",
                "i1": "contradictory",
                "i2": "skip",
                "i3": "irrelevant",
                "i4": "supported",
                "i5": "insufficient_evidence",
            }
        ),
        "B": ann(
            {
                "i0": "supported",
                "i1": "unsupported",
                "i2": "supported",
                "i3": "irrelevant",
                "i4": "supported",
                "i5": "insufficient_evidence",
            }
        ),
    }
    rep = agreement(anns)
    pair = rep.pairs[0]
    assert pair.n == 5 and pair.raw_agreement == 0.8  # i2 dikeluarkan karena skip
    assert pair.confusion["contradictory"] == {"unsupported": 1}
    assert {d["item_id"] for d in rep.disagreements} == {"i1", "i2"}
    assert rep.skipped == {"A": 1, "B": 0}

    items, stats = adjudicate(cs, anns, {})
    assert stats["needs_adjudication"] == 2 and len(items) == 4
    items, stats = adjudicate(cs, anns, ann({"i1": "contradictory", "i2": "skip"}))
    assert stats == {"agreed": 4, "adjudicated": 1, "skipped": 1}
    by = {i.citation_id: i for i in items}
    assert (
        by["i1"].ground_truth == "contradictory"
        and (by["i1"].model_extra or {})["agreement_flag"] == "adjudicated"
    )
    assert by["i3"].ground_truth == "irrelevant_citation"
    assert not validate_items(items).group_leakage  # split per dokumen


def test_candidates_from_document_keeps_only_found_refs_with_abstract() -> None:
    cands, rep = asyncio.run(candidates_from_document(DOC, "d.md", verifier(), doc_license="CC BY 4.0"))
    assert rep.pairs == 2 and rep.kept == 1 and rep.skipped == {"reference_not_found": 1}
    c = cands[0]
    assert c.doi == "10.1038/nature14539" and c.abstract and c.license == "CC BY 4.0"
    assert "[1]" not in c.claim_text and c.source_group.startswith("doc:")


def test_cli_export_agreement_adjudicate(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cpath = tmp_path / "cands.jsonl"
    cpath.write_text("\n".join(cand(k).model_dump_json() for k in range(4)), encoding="utf-8")
    for who, labels in {
        "A": ["supported"] * 4,
        "B": ["supported", "supported", "supported", "unsupported"],
    }.items():
        assert (
            lab_cli.main(
                ["annotate-export", str(cpath), "--annotator", who, "--out", str(tmp_path / f"{who}.csv")]
            )
            == 0
        )
        rows = list(csv.DictReader(io.StringIO((tmp_path / f"{who}.csv").read_text(encoding="utf-8-sig"))))
        for r in rows:
            r["label"] = labels[int(r["item_id"][1:])]
        with (tmp_path / f"{who}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    capsys.readouterr()
    adj = tmp_path / "adj.csv"
    assert (
        lab_cli.main(
            [
                "agreement",
                str(tmp_path / "A.csv"),
                str(tmp_path / "B.csv"),
                "--adjudication-template",
                str(adj),
            ]
        )
        == 0
    )
    rep = json.loads(capsys.readouterr().out)
    assert rep["pairs"][0]["n"] == 4 and rep["disagreements"] == [
        {"item_id": "i3", "A": "supported", "B": "unsupported"}
    ]
    out = tmp_path / "ds.jsonl"
    args = [
        "adjudicate",
        str(cpath),
        "--annotations",
        str(tmp_path / "A.csv"),
        str(tmp_path / "B.csv"),
        "--out",
        str(out),
    ]
    assert lab_cli.main(args) == 1  # i3 belum diadjudikasi
    adj.write_text(
        adj.read_text(encoding="utf-8-sig").replace(
            "supported,unsupported,,", "supported,unsupported,unsupported,"
        ),
        encoding="utf-8-sig",
    )
    assert lab_cli.main([*args, "--adjudication", str(adj)]) == 0
    assert len(load_items(out)) == 4
