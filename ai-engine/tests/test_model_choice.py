"""Pilihan model aktif, cek RAM, pemetaan skor, dan deteksi bahasa klaim (tanpa paket ML)."""

from __future__ import annotations

import json
from itertools import pairwise
from pathlib import Path

import pytest

from app.core.lang import detect_lang
from app.lab import embed_calibration as ec
from app.model_management import (
    DEFAULTS,
    REGISTRY,
    ActiveModels,
    ModelManager,
    SystemMemory,
    combo_for,
    map_score,
    needed_mb,
)


def _install(mm: ModelManager, mid: str) -> None:
    d = mm.dir(mid)
    d.mkdir(parents=True, exist_ok=True)
    manifest = {
        "id": mid,
        "repo_id": REGISTRY[mid].repo_id,
        "revision": "abc",
        "license": "mit",
        "installed_at": "2026-12-08T00:00:00+00:00",
        "files": [],
    }
    (d / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def _mm(tmp_path: Path, total_gb: int) -> ModelManager:
    mm = ModelManager(tmp_path)
    mm._mem = SystemMemory(total_mb=total_gb * 1024, budget_mb=total_gb * 512)
    return mm


def test_defaults_are_the_two_original_models() -> None:
    assert {m.id for m in REGISTRY.values() if m.default} == set(DEFAULTS.values())
    assert DEFAULTS == {"embedding": "minilm-l6-v2", "nli": "deberta-v3-base-nli"}
    assert ActiveModels() == ActiveModels(embedding="minilm-l6-v2", nli="deberta-v3-base-nli", nli_id=None)


def test_ram_check_per_device(tmp_path: Path) -> None:
    small = _mm(tmp_path / "a", 4)
    big = _mm(tmp_path / "b", 16)
    st_small = {s.spec.id: s for s in small.states()}
    st_big = {s.spec.id: s for s in big.states()}
    assert all(s.ram_ok for s in st_big.values())
    assert not st_small["bge-m3"].ram_ok
    assert not st_small["deberta-v3-large-nli"].ram_ok
    assert st_small["bge-m3"].ram_needed_mb == needed_mb(combo_for("bge-m3", ActiveModels()))


def test_set_active_validates_and_falls_back(tmp_path: Path) -> None:
    mm = _mm(tmp_path, 16)
    for mid in REGISTRY:
        _install(mm, mid)
    with pytest.raises(ValueError):
        mm.set_active(None, "multilingual-e5-base", None)  # embedding bukan NLI
    with pytest.raises(ValueError):
        mm.set_active(None, None, "deberta-v3-large-nli")  # NLI bahasa Indonesia harus multibahasa
    a = mm.set_active("multilingual-e5-base", "deberta-v3-large-nli", "mdeberta-v3-base-nli-multi")
    assert mm.active() == a
    roles = {s.spec.id: s.active_as for s in mm.states()}
    assert roles["multilingual-e5-base"] == "embedding"
    assert roles["mdeberta-v3-base-nli-multi"] == "nli_id"
    assert mm.ready()
    # Model yang dihapus: pilihan kembali ke default.
    mm.delete("deberta-v3-large-nli")
    assert mm.active().nli == DEFAULTS["nli"]
    # Kembali ke default.
    assert mm.set_active(None, None, None) == ActiveModels()


def test_set_active_refuses_when_ram_is_short(tmp_path: Path) -> None:
    mm = _mm(tmp_path, 6)
    for mid in REGISTRY:
        _install(mm, mid)
    with pytest.raises(ValueError, match="RAM"):
        mm.set_active("bge-m3", "deberta-v3-large-nli", None)


def test_map_score_is_monotone_and_clamped() -> None:
    spec = REGISTRY["multilingual-e5-base"].model_copy(
        update={"score_map": [(0.7, 0.0), (0.8, 0.3), (0.9, 0.7)]}
    )
    assert map_score(spec, 0.5) == 0.0
    assert map_score(spec, 0.75) == pytest.approx(0.15)
    assert map_score(spec, 0.95) == 0.7
    assert map_score(REGISTRY["minilm-l6-v2"], 0.42) == 0.42


def test_quantile_map_and_rates() -> None:
    ref = [i / 100 for i in range(100)]
    cand = [0.7 + i / 1000 for i in range(100)]
    pts = ec.fit_map(cand, ref)
    assert pts[0] == (0.7, 0.0) and pts[-1][1] == pytest.approx(0.99)
    assert all(b[0] > a[0] for a, b in pairwise(pts))
    assert ec.auc([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]) == 1.0
    assert ec.rates([0.9, 0.1, 0.2, 0.3], [1, 1, 0, 0], 0.25) == {"fir": 0.5, "det": 0.5}


def test_detect_lang() -> None:
    assert (
        detect_lang("Inspeksi berkala pada menara telekomunikasi memperpanjang umur struktur baja.") == "id"
    )
    assert detect_lang("Regular inspection of the towers extends the life of the steel structure.") == "en"
    assert detect_lang("BTS 5G") == "unknown"
