"""Registry, unduhan, dan pemuatan model lokal (docs/13 §5, ADR-0004/0011).

- Model diunduh oleh pengguna dari Hugging Face ke `data_dir/models/<id>`; tidak dibundel.
- Setiap instalasi mencatat commit (revision) yang sebenarnya terunduh + sha256 tiap file di
  `manifest.json`, sehingga hasil Lab dapat dilaporkan sebagai `repo@commit`.
- Paket ML (torch/transformers/sentence-transformers) opsional; tanpa paket itu operasi model
  menghasilkan `ModelUnavailable` (→ MODEL_NOT_INSTALLED), bukan hasil palsu.
"""

from __future__ import annotations

import gc
import hashlib
import json
import os
import threading
from collections import OrderedDict
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

Task = Literal["embedding", "nli"]


class ModelSpec(BaseModel):
    id: str  # id internal CiteNalar
    repo_id: str
    task: Task
    license: str
    revision: str | None = None  # commit dipin; None = 'main' pada saat unduh (dicatat di manifest)
    approx_size_mb: int
    notes: str
    allow_patterns: list[str]
    # Model default dipakai bila pengguna belum memilih; model lain opsional (menu Model AI).
    default: bool = False
    lang: Literal["en", "multi"] = "en"
    # Memori kerja setelah dimuat (MB): kenaikan RSS terukur di Lab (`lab footprint`, CPU, termasuk impor
    # PyTorch, jadi sengaja konservatif), dibulatkan ke atas. Dipakai untuk cek RAM perangkat.
    ram_mb: int = 1000
    speed: Literal["fast", "medium", "slow"] = "medium"
    # Embedding: awalan input yang diminta model (mis. e5: "query: " / "passage: ") dan panjang maksimal.
    query_prefix: str = ""
    passage_prefix: str = ""
    max_seq_length: int | None = None
    # Embedding: pemetaan skor kosinus model ini ke skala all-MiniLM-L6-v2 (pasangan
    # [skor_model, skor_minilm], naik), supaya ambang relevansi dan keselarasan yang disetel pada MiniLM
    # tetap bermakna. Dipelajari di Lab (quantile matching pada pasangan SciFact). Kosong = tanpa pemetaan.
    score_map: list[tuple[float, float]] = Field(default_factory=list)


REGISTRY: dict[str, ModelSpec] = {
    m.id: m
    for m in [
        ModelSpec(
            id="minilm-l6-v2",
            repo_id="sentence-transformers/all-MiniLM-L6-v2",
            task="embedding",
            license="apache-2.0",
            revision="1110a243fdf4706b3f48f1d95db1a4f5529b4d41",  # diverifikasi CI 2026-12-05
            approx_size_mb=91,
            notes="384 dimensi; teks > 256 word piece dipotong. Bahasa Inggris.",
            allow_patterns=["*.json", "*.txt", "model.safetensors", "1_Pooling/*", "*.model"],
            default=True,
            ram_mb=500,
            speed="fast",
        ),
        ModelSpec(
            id="deberta-v3-base-nli",
            repo_id="MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli",
            task="nli",
            license="mit",
            revision="6f5cf0a2b59cabb106aca4c287eed12e357e90eb",  # diverifikasi CI 2026-12-05
            approx_size_mb=740,
            notes="NLI (MultiNLI, Fever-NLI, ANLI). Label dibaca dari config id2label. Bahasa Inggris.",
            allow_patterns=["*.json", "*.model", "*.txt", "model.safetensors", "pytorch_model.bin"],
            default=True,
            ram_mb=800,
            speed="medium",
        ),
        # ---------------------------------------------------------------- opsional
        ModelSpec(
            id="deberta-v3-large-nli",
            repo_id="MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli",
            task="nli",
            license="mit",
            revision="b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7",
            approx_size_mb=880,
            notes="NLI versi large (MultiNLI, Fever-NLI, ANLI, LingNLI, WANLI). Lebih akurat untuk "
            "bahasa Inggris, "
            "sekitar 2-3 kali lebih lambat di CPU. Bahasa Inggris.",
            allow_patterns=["*.json", "*.model", "model.safetensors"],
            ram_mb=1300,
            speed="slow",
        ),
        ModelSpec(
            id="mdeberta-v3-base-nli-multi",
            repo_id="MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7",
            task="nli",
            license="mit",
            revision="b5113eb38ab63efdd7f280f8c144ea8b13f978ce",
            approx_size_mb=580,
            notes="NLI multibahasa (100 bahasa, termasuk bahasa Indonesia). Dipakai untuk klaim "
            "berbahasa Indonesia; "
            "untuk klaim berbahasa Inggris biasanya sedikit di bawah model khusus bahasa Inggris.",
            allow_patterns=["*.json", "*.model", "model.safetensors"],
            lang="multi",
            ram_mb=1000,
            speed="medium",
        ),
        ModelSpec(
            id="multilingual-e5-base",
            repo_id="intfloat/multilingual-e5-base",
            task="embedding",
            license="mit",
            revision="d128750597153bb5987e10b1c3493a34e5a4502a",
            approx_size_mb=1140,
            notes="Embedding multibahasa (768 dimensi, maks. 512 token). Klaim berbahasa Indonesia "
            "dan abstrak "
            "berbahasa Inggris bisa dibandingkan langsung.",
            allow_patterns=["*.json", "1_Pooling/*", "model.safetensors", "sentencepiece.bpe.model"],
            lang="multi",
            ram_mb=1300,
            speed="medium",
            query_prefix="query: ",
            passage_prefix="passage: ",
            max_seq_length=512,
            # Lab embed-calibrate, SciFact val (bahasa Inggris), run 47896266955, 2026-12-07
            score_map=[
                (0.6871, -0.1964),
                (0.7403, -0.0378),
                (0.7513, 0.0058),
                (0.7595, 0.0402),
                (0.7654, 0.0717),
                (0.7716, 0.1043),
                (0.7768, 0.1335),
                (0.7814, 0.1644),
                (0.7874, 0.2007),
                (0.7936, 0.2482),
                (0.8021, 0.3093),
                (0.813, 0.3813),
                (0.8232, 0.4381),
                (0.8322, 0.5008),
                (0.8415, 0.5425),
                (0.8487, 0.5789),
                (0.8573, 0.6132),
                (0.8649, 0.6475),
                (0.8735, 0.6977),
                (0.8835, 0.754),
                (0.9225, 0.8648),
            ],
        ),
        ModelSpec(
            id="bge-m3",
            repo_id="BAAI/bge-m3",
            task="embedding",
            license="mit",
            revision="5617a9f61b028005a4858fdac845db406aefb181",
            approx_size_mb=2290,
            notes="Embedding multibahasa besar (1024 dimensi). Dibatasi 512 token di CiteNalar agar "
            "memori dan waktu "
            "tetap wajar. Paling berat di antara model embedding.",
            allow_patterns=[
                "config.json",
                "config_sentence_transformers.json",
                "modules.json",
                "sentence_bert_config.json",
                "1_Pooling/*",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "sentencepiece.bpe.model",
                "pytorch_model.bin",
            ],
            lang="multi",
            ram_mb=2200,
            speed="slow",
            max_seq_length=512,
            # Lab embed-calibrate, SciFact val (bahasa Inggris), run 47896266955, 2026-12-07
            score_map=[
                (0.222, -0.1964),
                (0.3119, -0.0378),
                (0.3355, 0.0058),
                (0.3536, 0.0402),
                (0.3696, 0.0717),
                (0.386, 0.1043),
                (0.4009, 0.1335),
                (0.4158, 0.1644),
                (0.4329, 0.2007),
                (0.4529, 0.2482),
                (0.4795, 0.3093),
                (0.5199, 0.3813),
                (0.5539, 0.4381),
                (0.5821, 0.5008),
                (0.6044, 0.5425),
                (0.6307, 0.5789),
                (0.6524, 0.6132),
                (0.6765, 0.6475),
                (0.7006, 0.6977),
                (0.7348, 0.754),
                (0.8713, 0.8648),
            ],
        ),
    ]
}
DEFAULTS: dict[Task, str] = {"embedding": "minilm-l6-v2", "nli": "deberta-v3-base-nli"}

# Cek RAM: CiteNalar (engine + PyTorch + model aktif) boleh memakai paling banyak separuh RAM perangkat,
# supaya sistem operasi, peramban, dan pengolah kata tetap lega. Angka model = memori kerja (ram_mb).
# ENGINE_BASE_MB = engine tanpa PyTorch (±400 MB) ditambah satu kali impor PyTorch (±400 MB). ram_mb tiap
# model sudah memuat impor PyTorch juga, jadi jumlahnya tetap melebihi pemakaian nyata (konservatif).
RAM_SHARE = 0.5
ENGINE_BASE_MB = 800


class ActiveModels(BaseModel):
    """Model yang dipakai engine. `nli_id`: NLI khusus klaim berbahasa Indonesia (None = pakai `nli`)."""

    embedding: str = DEFAULTS["embedding"]
    nli: str = DEFAULTS["nli"]
    nli_id: str | None = None


class SystemMemory(BaseModel):
    total_mb: int
    budget_mb: int
    base_mb: int = ENGINE_BASE_MB


def system_memory() -> SystemMemory:
    import psutil

    total = int(psutil.virtual_memory().total / (1 << 20))
    return SystemMemory(total_mb=total, budget_mb=int(total * RAM_SHARE))


def needed_mb(ids: list[str]) -> int:
    return ENGINE_BASE_MB + sum(REGISTRY[i].ram_mb for i in dict.fromkeys(ids) if i in REGISTRY)


def combo_for(model_id: str, active: ActiveModels) -> list[str]:
    """Kombinasi model yang akan termuat bila model ini dipakai bersama pilihan aktif lainnya."""
    spec = REGISTRY[model_id]
    if spec.task == "embedding":
        return [model_id, active.nli, *([active.nli_id] if active.nli_id else [])]
    if spec.lang == "multi" and model_id != active.nli:
        return [active.embedding, active.nli, model_id]  # dipakai sebagai NLI klaim berbahasa Indonesia
    return [active.embedding, model_id, *([active.nli_id] if active.nli_id else [])]


def map_score(spec: ModelSpec, s: float) -> float:
    """Petakan skor kosinus ke skala MiniLM (interpolasi linear sepotong-sepotong; di luar rentang
    dijepit)."""
    pts = spec.score_map
    if not pts:
        return s
    if s <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in pairwise(pts):
        if s <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (s - x0) / (x1 - x0)
    return pts[-1][1]


class ModelUnavailable(RuntimeError):  # dipetakan ke MODEL_NOT_INSTALLED
    pass


class InstalledFile(BaseModel):
    path: str
    size: int
    sha256: str


class Manifest(BaseModel):
    id: str
    repo_id: str
    revision: str  # commit sha yang benar-benar terunduh
    license: str
    installed_at: str
    files: list[InstalledFile] = Field(default_factory=list)


class ModelState(BaseModel):
    spec: ModelSpec
    installed: bool
    manifest: Manifest | None = None
    downloading: bool = False
    error: str | None = None
    # Peran saat ini: "embedding", "nli", "nli_id" (klaim berbahasa Indonesia), atau None.
    active_as: str | None = None
    # RAM yang dibutuhkan bila model ini dipakai bersama model aktif lain, dan apakah perangkat cukup.
    ram_needed_mb: int = 0
    ram_ok: bool = True


def ml_available() -> bool:
    import importlib.util

    return all(
        importlib.util.find_spec(m) is not None for m in ("torch", "transformers", "sentence_transformers")
    )


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class ModelManager:
    def __init__(self, data_dir: Path) -> None:
        self.root = data_dir / "models"
        self._lock = threading.Lock()
        self._downloading: set[str] = set()
        self._errors: dict[str, str] = {}
        self._loaded: OrderedDict[str, Any] = OrderedDict()
        # Memuat model bisa belasan detik: satu pemuatan pada satu waktu (warm-up dan permintaan bersamaan).
        self._load_lock = threading.Lock()
        self._mem: SystemMemory | None = None

    def dir(self, model_id: str) -> Path:
        return self.root / model_id

    def manifest(self, model_id: str) -> Manifest | None:
        p = self.dir(model_id) / "manifest.json"
        if not p.is_file():
            return None
        try:
            return Manifest.model_validate_json(p.read_text(encoding="utf-8"))
        except ValueError:
            return None

    def memory(self) -> SystemMemory | None:
        if self._mem is None:
            try:
                self._mem = system_memory()
            except Exception:
                return None
        return self._mem

    # ------------------------------------------------------------ active models
    def _active_path(self) -> Path:
        return self.root / "active.json"

    def active(self) -> ActiveModels:
        """Pilihan pengguna; model yang tidak terpasang (dihapus) kembali ke default."""
        p = self._active_path()
        a = ActiveModels()
        if p.is_file():
            try:
                a = ActiveModels.model_validate_json(p.read_text(encoding="utf-8"))
            except ValueError:
                a = ActiveModels()
        emb = a.embedding if a.embedding in REGISTRY and self.manifest(a.embedding) else DEFAULTS["embedding"]
        nli = a.nli if a.nli in REGISTRY and self.manifest(a.nli) else DEFAULTS["nli"]
        nli_id = a.nli_id if a.nli_id in REGISTRY and self.manifest(a.nli_id) else None
        return ActiveModels(embedding=emb, nli=nli, nli_id=nli_id if nli_id != nli else None)

    def set_active(self, embedding: str | None, nli: str | None, nli_id: str | None) -> ActiveModels:
        """Validasi lalu simpan. `None` = default (embedding/nli) atau tidak ada (nli_id)."""
        a = ActiveModels(
            embedding=embedding or DEFAULTS["embedding"], nli=nli or DEFAULTS["nli"], nli_id=nli_id or None
        )
        roles = [("embedding", a.embedding, "embedding"), ("nli", a.nli, "nli"), ("nli_id", a.nli_id, "nli")]
        for role, mid, task in roles:
            spec = REGISTRY.get(mid) if mid else None
            if mid is not None and (spec is None or spec.task != task):
                raise ValueError(f"Model '{mid}' tidak bisa dipakai sebagai {role}.")
        if a.nli_id is not None and REGISTRY[a.nli_id].lang != "multi":
            raise ValueError("NLI untuk klaim berbahasa Indonesia harus model multibahasa.")
        for _, mid, _ in roles:
            if mid is not None and self.manifest(mid) is None:
                raise ModelUnavailable(f"Model '{mid}' belum terpasang.")
        if a.nli_id == a.nli:
            a.nli_id = None
        mem = self.memory()
        ids = [a.embedding, a.nli, *([a.nli_id] if a.nli_id else [])]
        if mem is not None and needed_mb(ids) > mem.budget_mb:
            raise ValueError(
                f"RAM perangkat tidak cukup untuk kombinasi ini (butuh ±{needed_mb(ids) / 1024:.1f} GB, "
                f"batas CiteNalar {mem.budget_mb / 1024:.1f} GB dari {mem.total_mb / 1024:.0f} GB)."
            )
        self.root.mkdir(parents=True, exist_ok=True)
        self._active_path().write_text(a.model_dump_json(indent=2), encoding="utf-8")
        self.release_unused(a)
        return a

    def release_unused(self, active: ActiveModels | None = None) -> list[str]:
        """Lepaskan dari memori model yang tidak termasuk pilihan aktif."""
        a = active or self.active()
        keep = {f"emb:{a.embedding}", f"nli:{a.nli}", *([f"nli:{a.nli_id}"] if a.nli_id else [])}
        gone = [k for k in list(self._loaded) if k not in keep]
        for k in gone:
            self._loaded.pop(k, None)
        if gone:
            _free_memory()
        return gone

    def state(self, model_id: str, active: ActiveModels | None = None) -> ModelState:
        spec = REGISTRY[model_id]
        m = self.manifest(model_id)
        a = active or self.active()
        role = (
            "embedding"
            if model_id == a.embedding
            else "nli"
            if model_id == a.nli
            else "nli_id"
            if model_id == a.nli_id
            else None
        )
        need = needed_mb(combo_for(model_id, a))
        mem = self.memory()
        return ModelState(
            spec=spec,
            installed=m is not None,
            manifest=m,
            downloading=model_id in self._downloading,
            error=self._errors.get(model_id),
            active_as=role,
            ram_needed_mb=need,
            ram_ok=mem is None or need <= mem.budget_mb,
        )

    def states(self) -> list[ModelState]:
        a = self.active()
        return [self.state(i, a) for i in REGISTRY]

    def ready(self) -> bool:
        """Model aktif untuk embedding dan NLI terpasang (cukup untuk M7)."""
        a = self.active()
        return self.manifest(a.embedding) is not None and self.manifest(a.nli) is not None

    def download(self, model_id: str) -> Manifest:
        """Sinkron (jalankan di thread). Mengunduh hanya pola file yang diperlukan."""
        spec = REGISTRY.get(model_id)
        if spec is None:
            raise KeyError(model_id)
        if not ml_available():
            raise ModelUnavailable("Paket ML belum terpasang (torch, transformers, sentence-transformers).")
        from huggingface_hub import HfApi, snapshot_download

        with self._lock:
            if model_id in self._downloading:
                raise RuntimeError("Unduhan sedang berjalan.")
            self._downloading.add(model_id)
            self._errors.pop(model_id, None)
        try:
            info = HfApi().model_info(spec.repo_id, revision=spec.revision or "main")
            sha = info.sha or (spec.revision or "main")
            target = self.dir(model_id)
            target.mkdir(parents=True, exist_ok=True)
            snapshot_download(
                repo_id=spec.repo_id,
                revision=sha,
                local_dir=str(target),
                allow_patterns=spec.allow_patterns,
            )
            files = [
                InstalledFile(path=str(p.relative_to(target)), size=p.stat().st_size, sha256=_sha256(p))
                for p in sorted(target.rglob("*"))
                if p.is_file() and p.name != "manifest.json" and ".cache" not in p.parts
            ]
            manifest = Manifest(
                id=model_id,
                repo_id=spec.repo_id,
                revision=sha,
                license=spec.license,
                installed_at=datetime.now(UTC).isoformat(timespec="seconds"),
                files=files,
            )
            (target / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
            return manifest
        except Exception as exc:
            self._errors[model_id] = f"{exc.__class__.__name__}: {exc}"
            raise
        finally:
            with self._lock:
                self._downloading.discard(model_id)

    def verify(self, model_id: str) -> list[str]:
        """Bandingkan sha256 file terpasang dengan manifest; kembalikan daftar file yang berbeda."""
        m = self.manifest(model_id)
        if m is None:
            raise ModelUnavailable(f"Model '{model_id}' belum terpasang.")
        bad = []
        for f in m.files:
            p = self.dir(model_id) / f.path
            if not p.is_file() or p.stat().st_size != f.size or _sha256(p) != f.sha256:
                bad.append(f.path)
        return bad

    def delete(self, model_id: str) -> bool:
        if model_id not in REGISTRY:
            raise KeyError(model_id)
        if model_id in self._downloading:
            raise RuntimeError("Model sedang diunduh.")
        for key in [k for k in self._loaded if k.endswith(f":{model_id}")]:
            del self._loaded[key]
        target = self.dir(model_id)
        if not target.exists():
            return False
        import shutil

        shutil.rmtree(target)
        return True

    def require(self, model_id: str) -> tuple[Path, Manifest]:
        m = self.manifest(model_id)
        if m is None:
            raise ModelUnavailable(f"Model '{model_id}' belum terpasang. Unduh di Pengaturan > Model.")
        if not ml_available():
            raise ModelUnavailable("Paket ML belum terpasang (torch, transformers, sentence-transformers).")
        return self.dir(model_id), m

    def tag(self, model_id: str) -> str:
        m = self.manifest(model_id)
        return f"{REGISTRY[model_id].repo_id}@{m.revision[:12] if m else 'not-installed'}"

    # -------------------------------------------------------------- loaded models
    # Paling banyak 1 embedding dan 2 NLI (bahasa Inggris + klaim berbahasa Indonesia) di memori; yang
    # paling lama tidak dipakai dilepas. Pemakai yang sedang berjalan tetap memegang referensinya.
    _CAP: dict[str, int] = {"emb": 1, "nli": 2}  # noqa: RUF012

    def _get(self, kind: Literal["emb", "nli"], mid: str) -> Any:
        key = f"{kind}:{mid}"
        if key in self._loaded:
            self._loaded.move_to_end(key)
            return self._loaded[key]
        with self._load_lock:
            if key not in self._loaded:
                path, _ = self.require(mid)
                if kind == "emb":
                    from app.semantic_verification import Embedder

                    obj: Any = Embedder(path, self.tag(mid), REGISTRY[mid])
                else:
                    from app.nli import NLIModel

                    obj = NLIModel(path, self.tag(mid))
                self._loaded[key] = obj
                same = [k for k in self._loaded if k.startswith(f"{kind}:")]
                drop = same[: max(0, len(same) - self._CAP[kind])]
                for k in drop:
                    self._loaded.pop(k, None)
                if drop:
                    _free_memory()
            return self._loaded[key]

    def embedder(self, model_id: str | None = None) -> Any:
        return self._get("emb", model_id or self.active().embedding)

    def nli(self, model_id: str | None = None) -> Any:
        return self._get("nli", model_id or self.active().nli)

    def nli_for(self, claim: str, model_id: str | None = None) -> Any:
        """NLI untuk klaim ini: pilihan eksplisit, atau NLI multibahasa bila klaim berbahasa Indonesia dan
        pengguna mengaktifkannya, atau NLI aktif."""
        if model_id:
            return self._get("nli", model_id)
        a = self.active()
        if a.nli_id:
            from app.core.lang import detect_lang

            if detect_lang(claim) == "id":
                return self._get("nli", a.nli_id)
        return self._get("nli", a.nli)

    def is_loaded(self, kind: Literal["emb", "nli"], model_id: str | None = None) -> bool:
        a = self.active()
        mid = model_id or (a.embedding if kind == "emb" else a.nli)
        return f"{kind}:{mid}" in self._loaded


def _free_memory() -> None:
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # noqa: S110
        pass


def select_device() -> str:
    """CUDA (Windows/Linux) → MPS (Apple Silicon) → CPU."""
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def configure_threads() -> int:
    import torch

    n = max(1, (os.cpu_count() or 2) - 1)
    torch.set_num_threads(n)
    return n


def manifest_json(m: Manifest) -> str:
    return json.dumps(m.model_dump(), indent=2)
