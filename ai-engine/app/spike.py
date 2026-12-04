"""Spike CN-004: pastikan ML pack & parser bisa diimpor dan dijalankan di platform ini.

Pemakaian:  uv run python -m app.spike   (setelah `uv sync --extra ml --extra docs`)

Setiap pemeriksaan berjalan di subprocess terpisah, sehingga crash native (mis. konflik
OpenMP) tercatat sebagai kegagalan pemeriksaan itu, bukan mematikan seluruh laporan.
Keluaran: JSON ke stdout; exit 0 bila semua cek wajib lolos (kegagalan yang terdokumentasi di KNOWN_ISSUES
tetap dilaporkan, tidak disembunyikan), 1 bila ada cek wajib yang gagal.
Tidak mengunduh model apa pun.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import time
from typing import Any

CHECKS: dict[str, str] = {
    "torch": """
import torch
a = torch.ones(256, 256)
mps = getattr(torch.backends, "mps", None)
print({"version": torch.__version__, "matmul_ok": float((a @ a).sum()) == 256.0**3,
       "cuda": torch.cuda.is_available(), "mps": bool(mps and mps.is_available()),
       "threads": torch.get_num_threads()})
""",
    "faiss": """
import faiss, numpy as np
xb = np.random.default_rng(0).random((1000, 64), dtype=np.float32)
index = faiss.IndexFlatIP(64); index.add(xb)
_, ids = index.search(xb[:5], 1)
print({"version": faiss.__version__, "self_match_ok": bool((ids[:, 0] == np.arange(5)).all())})
""",
    # Pipeline HCV-RAG memakai keduanya dalam satu proses engine (embedding + FAISS).
    "torch_and_faiss_same_process": """
import torch, faiss, numpy as np
x = torch.nn.functional.normalize(torch.randn(500, 64), dim=1).numpy().astype("float32")
index = faiss.IndexFlatIP(64); index.add(x)
_, ids = index.search(x[:5], 1)
print({"self_match_ok": bool((ids[:, 0] == np.arange(5)).all())})
""",
    "transformers": """
import transformers
print({"version": transformers.__version__})
""",
    "sentence_transformers": """
import sentence_transformers
print({"version": sentence_transformers.__version__})
""",
    "pdf": """
import pypdfium2, pdfminer
print({"pypdfium2": getattr(pypdfium2, "V_PYPDFIUM2", "ok"),
       "pdfminer": getattr(pdfminer, "__version__", "ok")})
""",
    "python_docx": """
import docx
d = docx.Document(); d.add_paragraph("CiteNalar")
print({"paragraphs": len(d.paragraphs)})
""",
}


# Kegagalan yang sudah diketahui & didokumentasikan; tetap dijalankan dan dilaporkan apa adanya.
KNOWN_ISSUES: dict[tuple[str, str], str] = {
    ("Darwin", "torch_and_faiss_same_process"): (
        "ADR-0011: torch dan faiss-cpu membawa libomp ganda di macOS arm64 (OMP Error #15); "
        "produk memakai ExactVectorIndex, FAISS hanya untuk Lab di Windows/Linux"
    ),
}


def run_check(name: str, code: str, timeout_s: float = 600) -> dict[str, Any]:
    t0 = time.perf_counter()
    env = {k: v for k, v in os.environ.items() if k != "KMP_DUPLICATE_LIB_OK"}  # jangan sembunyikan konflik
    proc = subprocess.run(  # noqa: S603 — interpreter yang sama, kode statis milik modul ini
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=timeout_s, env=env, check=False
    )
    ms = round((time.perf_counter() - t0) * 1000, 1)
    if proc.returncode == 0:
        out = proc.stdout.strip()
        return {"name": name, "ok": True, "ms": ms, "result": out.splitlines()[-1] if out else ""}
    err_lines = [ln for ln in (proc.stderr or "").splitlines() if ln.strip()]
    return {
        "name": name,
        "ok": False,
        "ms": ms,
        "exit_code": proc.returncode,
        "error": " | ".join(err_lines[-4:]),
    }


def main() -> int:
    results = [run_check(n, c) for n, c in CHECKS.items()]
    system = platform.system()
    for r in results:
        note = KNOWN_ISSUES.get((system, r["name"]))
        if note is not None:
            r["known_issue"] = note
            if r["ok"]:
                r["known_issue_resolved"] = True  # perlu ditinjau ulang: ADR mungkin bisa direvisi
    report = {
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "python": sys.version.split()[0],
        "checks": results,
        "all_ok": all(r["ok"] for r in results),
        "required_ok": all(r["ok"] for r in results if "known_issue" not in r),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["required_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
