"""Kalibrasi skor dan prediksi selektif untuk Lab (docs/16 §5: ECE, Brier, AURC).

Pertanyaan yang dijawab:
- Apakah skor entailment NLI dapat dibaca sebagai peluang? Diukur sebagai kalibrasi biner
  "skor entail" → "gold = supported" (dan "skor contradict" → "gold = contradictory").
- Apakah kalibrator yang di-fit di split val (Platt atau isotonik) memperbaiki kalibrasi di test?
- Seberapa baik confidence keputusan mengurutkan benar/salah (kurva risiko–cakupan, AURC)?

Murni Python (tanpa numpy/sklearn) supaya bisa dites tanpa paket ML. Kalibrator hanya di-fit pada split val.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, Field

EPS = 1e-6


# ------------------------------------------------------------------ metrik
class ReliabilityBin(BaseModel):
    lo: float
    hi: float
    n: int
    mean_score: float | None
    frac_positive: float | None


class BinaryCalibration(BaseModel):
    target: str
    n: int
    positives: int
    ece: float
    mce: float
    brier: float
    bins: list[ReliabilityBin]
    note: str = "ECE/MCE: 10 bin selebar sama, ECE dibobot jumlah item per bin."


def binary_calibration(
    scores: Sequence[float], labels: Sequence[bool], target: str, n_bins: int = 10
) -> BinaryCalibration:
    if len(scores) != len(labels):
        raise ValueError("scores dan labels harus sama panjang")
    n = len(scores)
    bins: list[ReliabilityBin] = []
    ece = mce = 0.0
    for b in range(n_bins):
        lo, hi = b / n_bins, (b + 1) / n_bins
        idx = [i for i, s in enumerate(scores) if (lo <= s < hi) or (b == n_bins - 1 and s == 1.0)]
        if idx:
            ms = sum(scores[i] for i in idx) / len(idx)
            fp = sum(labels[i] for i in idx) / len(idx)
            gap = abs(ms - fp)
            ece += gap * len(idx) / n
            mce = max(mce, gap)
            bins.append(
                ReliabilityBin(lo=lo, hi=hi, n=len(idx), mean_score=round(ms, 4), frac_positive=round(fp, 4))
            )
        else:
            bins.append(ReliabilityBin(lo=lo, hi=hi, n=0, mean_score=None, frac_positive=None))
    brier = sum((s - float(y)) ** 2 for s, y in zip(scores, labels, strict=True)) / n if n else 0.0
    return BinaryCalibration(
        target=target,
        n=n,
        positives=sum(labels),
        ece=round(ece, 4),
        mce=round(mce, 4),
        brier=round(brier, 4),
        bins=bins,
    )


class SelectiveReport(BaseModel):
    n: int
    aurc: float
    risk_at_coverage: dict[str, float | None]
    full_coverage_risk: float
    note: str = (
        "Item diurutkan menurut confidence keputusan (tinggi → rendah; tanpa confidence = 0). "
        "Risiko = proporsi salah di antara k item teratas; AURC = rata-rata risiko untuk k = 1..n."
    )


def selective_report(confidence: Sequence[float | None], correct: Sequence[bool]) -> SelectiveReport:
    n = len(correct)
    if n == 0:
        return SelectiveReport(n=0, aurc=0.0, risk_at_coverage={}, full_coverage_risk=0.0)
    conf = [c if c is not None else 0.0 for c in confidence]
    order = sorted(range(n), key=lambda i: -conf[i])
    errors = 0
    risks: list[float] = []
    for k, i in enumerate(order, start=1):
        errors += not correct[i]
        risks.append(errors / k)
    at: dict[str, float | None] = {}
    for cov in (0.25, 0.5, 0.75, 1.0):
        k = max(1, round(cov * n))
        at[f"{cov:.2f}"] = round(risks[k - 1], 4)
    return SelectiveReport(
        n=n, aurc=round(sum(risks) / n, 4), risk_at_coverage=at, full_coverage_risk=round(risks[-1], 4)
    )


# ------------------------------------------------------------- kalibrator
def _logit(p: float) -> float:
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


class Calibrator(BaseModel):
    kind: Literal["platt", "isotonic"]
    target: str
    fitted_on: str = "val"
    n: int
    # platt: p = sigmoid(a * logit(s) + b)
    a: float | None = None
    b: float | None = None
    # isotonik: fungsi tangga, nilai ys[i] untuk skor >= xs[i]
    xs: list[float] = Field(default_factory=list)
    ys: list[float] = Field(default_factory=list)

    def apply(self, s: float) -> float:
        if self.kind == "platt":
            assert self.a is not None and self.b is not None
            return _sigmoid(self.a * _logit(min(max(s, PLATT_EPS), 1 - PLATT_EPS)) + self.b)
        if not self.xs:
            return s
        i = bisect_right(self.xs, s) - 1
        return self.ys[max(i, 0)]


PLATT_EPS = 1e-4  # skor NLI sering jenuh (0,9999999); logit dibatasi ±9,2 agar fit tidak meledak


def _platt_loss(xs: Sequence[float], ys: Sequence[float], a: float, b: float, l2: float) -> float:
    loss = 0.0
    for x, y in zip(xs, ys, strict=True):
        z = a * x + b
        # log(1 + e^z) - y*z, stabil secara numerik
        loss += (z if z > 0 else 0.0) + math.log1p(math.exp(-abs(z))) - y * z
    return loss + 0.5 * l2 * (a * a + b * b)


def fit_platt(scores: Sequence[float], labels: Sequence[bool], target: str, l2: float = 1e-2) -> Calibrator:
    """Regresi logistik 1-D pada logit(skor): Newton–Raphson teredam (backtracking) dengan regularisasi L2.

    Skor dipotong ke [PLATT_EPS, 1 − PLATT_EPS] sebelum logit. Tanpa itu, data yang hampir terpisah sempurna
    pada skor jenuh membuat Newton divergen dan kalibrator hanya mengeluarkan 0 atau 1.
    """
    xs = [_logit(min(max(s, PLATT_EPS), 1 - PLATT_EPS)) for s in scores]
    ys = [1.0 if y else 0.0 for y in labels]
    a, b = 1.0, 0.0
    loss = _platt_loss(xs, ys, a, b, l2)
    for _ in range(100):
        ga = gb = haa = hab = hbb = 0.0
        for x, y in zip(xs, ys, strict=True):
            p = _sigmoid(a * x + b)
            r = p - y
            w = p * (1 - p)
            ga += r * x
            gb += r
            haa += w * x * x
            hab += w * x
            hbb += w
        ga += l2 * a
        gb += l2 * b
        haa += l2
        hbb += l2
        det = haa * hbb - hab * hab
        if abs(det) < 1e-12:
            break
        da = (hbb * ga - hab * gb) / det
        db = (haa * gb - hab * ga) / det
        step = 1.0
        while step > 1e-6:
            na, nb = a - step * da, b - step * db
            nl = _platt_loss(xs, ys, na, nb, l2)
            if nl <= loss:
                break
            step /= 2
        else:
            break
        converged = abs(loss - nl) < 1e-10
        a, b, loss = na, nb, nl
        if converged:
            break
    return Calibrator(kind="platt", target=target, n=len(xs), a=round(a, 6), b=round(b, 6))


def fit_isotonic(scores: Sequence[float], labels: Sequence[bool], target: str) -> Calibrator:
    """Regresi isotonik (pool-adjacent-violators), menghasilkan fungsi tangga tidak menurun."""
    pairs = sorted(zip(scores, labels, strict=True), key=lambda t: t[0])
    blocks: list[list[float]] = []  # [min_x, sum_y, count]
    for x, y in pairs:
        blocks.append([x, float(y), 1.0])
        while len(blocks) > 1 and blocks[-2][1] / blocks[-2][2] > blocks[-1][1] / blocks[-1][2]:
            _, s2, c2 = blocks.pop()
            blocks[-1][1] += s2
            blocks[-1][2] += c2
    return Calibrator(
        kind="isotonic",
        target=target,
        n=len(pairs),
        xs=[round(bl[0], 6) for bl in blocks],
        ys=[round(bl[1] / bl[2], 6) for bl in blocks],
    )


# -------------------------------------------------------- dari prediksi lab
TARGETS: dict[str, tuple[str, str]] = {
    # nama target → (atribut skor di SupportSignals, label gold yang dianggap positif)
    "entail_supported": ("entail", "supported"),
    "contradict_contradictory": ("contradict", "contradictory"),
}


def scored(preds: Sequence[object], target: str) -> tuple[list[float], list[bool]]:
    attr, positive = TARGETS[target]
    xs: list[float] = []
    ys: list[bool] = []
    for p in preds:
        sup = getattr(p, "support", None)
        s = getattr(sup, attr, None) if sup is not None else None
        if s is None:
            continue
        xs.append(float(s))
        ys.append(getattr(p, "gold", None) == positive)
    return xs, ys


def calibration_metrics(preds: Sequence[object]) -> dict[str, object]:
    """Kalibrasi skor mentah + laporan selektif, untuk metrics.json."""
    out: dict[str, object] = {}
    for t in TARGETS:
        xs, ys = scored(preds, t)
        if xs:
            out[t] = binary_calibration(xs, ys, t).model_dump()
    conf = [getattr(getattr(p, "decision", None), "confidence", None) for p in preds]
    correct = [getattr(p, "gold", None) == getattr(p, "pred", None) for p in preds]
    out["selective"] = selective_report(conf, correct).model_dump()
    return out


def fit_calibrators(val_preds: Sequence[object]) -> list[Calibrator]:
    if any(getattr(p, "split", "val") != "val" for p in val_preds):
        raise ValueError("Kalibrator hanya boleh di-fit pada split 'val'.")
    cals: list[Calibrator] = []
    for t in TARGETS:
        xs, ys = scored(val_preds, t)
        if len(xs) >= 10 and 0 < sum(ys) < len(ys):
            cals += [fit_platt(xs, ys, t), fit_isotonic(xs, ys, t)]
    return cals


def evaluate_calibrators(test_preds: Sequence[object], cals: Sequence[Calibrator]) -> dict[str, object]:
    """Bandingkan kalibrasi skor mentah dengan skor hasil kalibrator di split lain (biasanya test)."""
    out: dict[str, object] = {}
    for t in TARGETS:
        xs, ys = scored(test_preds, t)
        if not xs:
            continue
        row: dict[str, object] = {"raw": binary_calibration(xs, ys, t).model_dump()}
        for c in cals:
            if c.target == t:
                row[c.kind] = binary_calibration([c.apply(x) for x in xs], ys, t).model_dump()
        out[t] = row
    return out
