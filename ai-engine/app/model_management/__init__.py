"""Registry, unduhan, dan pemuatan model lokal (docs/13 §5, ADR-0004/0011).

- Model diunduh oleh pengguna dari Hugging Face ke `data_dir/models/<id>`; tidak dibundel.
- Setiap instalasi mencatat commit (revision) yang sebenarnya terunduh + sha256 tiap file di
  `manifest.json`, sehingga hasil Lab dapat dilaporkan sebagai `repo@commit`.
- Paket ML (torch/transformers/sentence-transformers) opsional; tanpa paket itu operasi model
  menghasilkan `ModelUnavailable` (→ MODEL_NOT_INSTALLED), bukan hasil palsu.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import UTC, datetime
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
        ),
    ]
}
DEFAULTS: dict[Task, str] = {"embedding": "minilm-l6-v2", "nli": "deberta-v3-base-nli"}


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
        self._loaded: dict[str, Any] = {}
        # Memuat model bisa belasan detik: satu pemuatan pada satu waktu (warm-up dan permintaan bersamaan).
        self._load_lock = threading.Lock()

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

    def state(self, model_id: str) -> ModelState:
        spec = REGISTRY[model_id]
        m = self.manifest(model_id)
        return ModelState(
            spec=spec,
            installed=m is not None,
            manifest=m,
            downloading=model_id in self._downloading,
            error=self._errors.get(model_id),
        )

    def states(self) -> list[ModelState]:
        return [self.state(i) for i in REGISTRY]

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
    def embedder(self, model_id: str | None = None) -> Any:
        mid = model_id or DEFAULTS["embedding"]
        key = f"emb:{mid}"
        if key not in self._loaded:
            with self._load_lock:
                if key not in self._loaded:
                    from app.semantic_verification import Embedder

                    path, _ = self.require(mid)
                    self._loaded[key] = Embedder(path, self.tag(mid))
        return self._loaded[key]

    def nli(self, model_id: str | None = None) -> Any:
        mid = model_id or DEFAULTS["nli"]
        key = f"nli:{mid}"
        if key not in self._loaded:
            with self._load_lock:
                if key not in self._loaded:
                    from app.nli import NLIModel

                    path, _ = self.require(mid)
                    self._loaded[key] = NLIModel(path, self.tag(mid))
        return self._loaded[key]

    def is_loaded(self, kind: Literal["emb", "nli"], model_id: str | None = None) -> bool:
        mid = model_id or DEFAULTS["embedding" if kind == "emb" else "nli"]
        return f"{kind}:{mid}" in self._loaded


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
