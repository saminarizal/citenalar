import json
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.lab.calibration import (
    Calibrator,
    binary_calibration,
    calibration_metrics,
    evaluate_calibrators,
    fit_calibrators,
    fit_isotonic,
    fit_platt,
    selective_report,
)


def test_perfectly_calibrated_scores_have_zero_ece():
    scores = [0.05] * 20 + [0.95] * 20
    labels = [i == 0 for i in range(20)] + [i != 0 for i in range(20)]  # 1/20 positif, 19/20 positif
    cal = binary_calibration(scores, labels, "t")
    assert cal.ece == pytest.approx(0.0, abs=1e-9)
    assert cal.n == 40 and cal.positives == 20
    assert sum(b.n for b in cal.bins) == 40


def test_overconfident_scores_have_large_ece_and_brier():
    # skor 0,97 tetapi hanya separuh yang benar-benar positif
    cal = binary_calibration([0.97] * 10, [True, False] * 5, "t")
    assert cal.ece == pytest.approx(0.47, abs=1e-4)
    assert cal.mce == pytest.approx(0.47, abs=1e-4)
    assert cal.brier == pytest.approx((0.03**2 * 5 + 0.97**2 * 5) / 10, abs=1e-4)


def test_score_one_falls_in_last_bin():
    cal = binary_calibration([1.0, 0.0], [True, False], "t")
    assert cal.bins[-1].n == 1 and cal.bins[0].n == 1


def test_selective_report_rewards_confident_correct_items():
    good = selective_report([0.9, 0.8, 0.1, 0.05], [True, True, False, False])
    bad = selective_report([0.1, 0.05, 0.9, 0.8], [True, True, False, False])
    assert good.aurc < bad.aurc
    assert good.risk_at_coverage["0.50"] == 0.0
    assert bad.risk_at_coverage["0.50"] == 1.0
    assert good.full_coverage_risk == bad.full_coverage_risk == 0.5


def test_isotonic_is_monotone_and_fixes_overconfidence():
    rng = random.Random(13)
    # skor mentah terlalu yakin: peluang sebenarnya = skor^3
    xs = [rng.random() for _ in range(2000)]
    ys = [rng.random() < x**3 for x in xs]
    iso = fit_isotonic(xs, ys, "t")
    assert all(a <= b for a, b in zip(iso.ys, iso.ys[1:], strict=False))
    raw = binary_calibration(xs, ys, "t").ece
    fixed = binary_calibration([iso.apply(x) for x in xs], ys, "t").ece
    assert fixed < raw / 3


def test_platt_reduces_ece_on_held_out_data():
    rng = random.Random(42)

    def sample(n: int) -> tuple[list[float], list[bool]]:
        xs = [min(max(rng.random(), 0.01), 0.99) for _ in range(n)]
        return xs, [rng.random() < x**2 for x in xs]

    tr_x, tr_y = sample(1500)
    te_x, te_y = sample(1500)
    platt = fit_platt(tr_x, tr_y, "t")
    assert platt.a is not None and platt.a > 1  # memperbesar kemiringan logit, sesuai p = s^2
    raw = binary_calibration(te_x, te_y, "t").ece
    fixed = binary_calibration([platt.apply(x) for x in te_x], te_y, "t").ece
    assert fixed < raw


def _pred(entail: float | None, gold: str, pred: str, split: str = "val", conf: float | None = None):
    support = None if entail is None else SimpleNamespace(entail=entail, contradict=1 - entail)
    return SimpleNamespace(
        support=support, gold=gold, pred=pred, split=split, decision=SimpleNamespace(confidence=conf)
    )


def test_metrics_and_fit_from_lab_predictions(tmp_path: Path):
    rng = random.Random(7)
    preds = []
    for _ in range(200):
        e = rng.random()
        gold = "supported" if rng.random() < e**2 else "insufficient_evidence"
        preds.append(_pred(e, gold, "supported" if e > 0.5 else "insufficient_evidence", conf=abs(e - 0.5)))
    preds.append(_pred(None, "irrelevant_citation", "irrelevant_citation"))  # tanpa skor NLI: dilewati

    m = calibration_metrics(preds)
    assert m["entail_supported"]["n"] == 200  # type: ignore[index]
    assert "selective" in m and m["selective"]["n"] == 201  # type: ignore[index]

    cals = fit_calibrators(preds)
    assert {(c.kind, c.target) for c in cals} >= {
        ("platt", "entail_supported"),
        ("isotonic", "entail_supported"),
    }
    # kalibrator bisa disimpan dan dimuat ulang
    f = tmp_path / "cal.json"
    f.write_text(json.dumps([c.model_dump() for c in cals]))
    loaded = [Calibrator(**c) for c in json.loads(f.read_text())]
    res = evaluate_calibrators(preds, loaded)
    row = res["entail_supported"]
    assert set(row) == {"raw", "platt", "isotonic"}  # type: ignore[arg-type]


def test_calibrators_refuse_non_val_split():
    with pytest.raises(ValueError, match="val"):
        fit_calibrators([_pred(0.9, "supported", "supported", split="test")])


def test_platt_does_not_diverge_on_saturated_scores():
    # Skor NLI khas: banyak 0,9999999 dan 0,0000001. Versi lama divergen (a ≈ 7,9 juta) dan hanya
    # mengeluarkan 0 atau 1 sehingga ECE = Brier = proporsi salah.
    rng = random.Random(1)
    xs: list[float] = []
    ys: list[bool] = []
    for _ in range(900):
        y = rng.random() < 0.4
        s = (1 - 1e-7) if (y and rng.random() < 0.7) else (1e-7 if rng.random() < 0.6 else rng.random())
        xs.append(s)
        ys.append(y)
    p = fit_platt(xs, ys, "t")
    assert p.a is not None and abs(p.a) < 50
    pred = [p.apply(x) for x in xs]
    assert 0.0 < min(pred) and max(pred) < 1.0
    cal = binary_calibration(pred, ys, "t")
    assert cal.ece < binary_calibration(xs, ys, "t").ece
    assert cal.ece != cal.brier
