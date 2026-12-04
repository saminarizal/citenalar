"""Spike VC-004: pastikan ML pack & parser bisa diimpor dan dijalankan di platform ini.

Pemakaian:  uv run python -m app.spike   (setelah `uv sync --extra ml --extra docs`)
Keluaran: JSON ringkas ke stdout; exit code 0 bila semua lolos, 1 bila ada yang gagal.
Tidak mengunduh model apa pun.
"""

from __future__ import annotations

import json
import platform
import sys
import time
from collections.abc import Callable
from typing import Any


def _check(name: str, fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        info = fn()
        return {"name": name, "ok": True, "ms": round((time.perf_counter() - t0) * 1000, 1), **info}
    except Exception as exc:
        return {"name": name, "ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _torch() -> dict[str, Any]:
    import torch

    a = torch.ones(256, 256)
    s = float((a @ a).sum())
    mps = getattr(torch.backends, "mps", None)
    return {
        "version": torch.__version__,
        "matmul_sum_ok": s == 256.0**3,
        "cuda": torch.cuda.is_available(),
        "mps": bool(mps and mps.is_available()),
        "threads": torch.get_num_threads(),
    }


def _faiss() -> dict[str, Any]:
    import faiss
    import numpy as np

    rng = np.random.default_rng(0)
    xb = rng.random((1000, 64), dtype=np.float32)
    index = faiss.IndexFlatIP(64)
    index.add(xb)
    _, ids = index.search(xb[:5], 1)
    return {"version": faiss.__version__, "self_match_ok": bool((ids[:, 0] == np.arange(5)).all())}


def _transformers() -> dict[str, Any]:
    import transformers

    return {"version": transformers.__version__}


def _sentence_transformers() -> dict[str, Any]:
    import sentence_transformers

    return {"version": sentence_transformers.__version__}


def _pdf() -> dict[str, Any]:
    import pdfminer
    import pypdfium2

    return {
        "pypdfium2": pypdfium2.version.PYPDFIUM_INFO.api_tag if hasattr(pypdfium2, "version") else "?",
        "pdfminer": getattr(pdfminer, "__version__", "?"),
    }


def _docx() -> dict[str, Any]:
    import docx

    d = docx.Document()
    d.add_paragraph("CiteNalar")
    return {"ok_paragraphs": len(d.paragraphs)}


CHECKS: list[tuple[str, Callable[[], dict[str, Any]]]] = [
    ("torch", _torch),
    ("faiss", _faiss),
    ("transformers", _transformers),
    ("sentence_transformers", _sentence_transformers),
    ("pdf", _pdf),
    ("python_docx", _docx),
]


def main() -> int:
    results = [_check(n, f) for n, f in CHECKS]
    report = {
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "python": sys.version.split()[0],
        "checks": results,
        "all_ok": all(r["ok"] for r in results),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
