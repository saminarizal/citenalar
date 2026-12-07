"""Uji asap runtime engine terbundel: jalankan seperti Desktop menjalankannya, lalu cek handshake,
health, dan (opsional) ketersediaan ML pack. Hanya stdlib.

  python scripts/engine/smoke_engine.py <folder engine> [--ml-site <dir>] [--expect-ml]
Keluar 0 bila semua pemeriksaan lulus.
"""

from __future__ import annotations

import argparse
import json
import queue
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path


def get(port: int, token: str, path: str, method: str = "GET", timeout: float = 60) -> dict:
    req = urllib.request.Request(  # noqa: S310 — hanya loopback
        f"http://127.0.0.1:{port}{path}", method=method, headers={"Authorization": f"Bearer {token}"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        body = r.read().decode("utf-8")
    return json.loads(body) if body else {}


# Dijalankan dengan Python terbundel bila --expect-ml: memastikan pustaka AI benar-benar bisa diimpor dan
# dijalankan, bukan sekadar terdeteksi (penting karena build membuang folder uji dan berkas kompilasi).
ML_RUNTIME_CHECK = """
import sys
sys.path.insert(0, sys.argv[1])
import numpy, scipy.special, sklearn.metrics.pairwise, torch, transformers, sentence_transformers, tokenizers
x = torch.nn.functional.softmax(torch.tensor([[1.0, 2.0, 3.0]]) @ torch.eye(3), dim=-1)
assert abs(float(x.sum()) - 1.0) < 1e-5
from transformers import AutoConfig, BertConfig  # noqa: F401
from sentence_transformers import util
s = util.cos_sim(torch.ones(1, 4), torch.ones(1, 4))
assert abs(float(s) - 1.0) < 1e-5
print("ML runtime OK: torch", torch.__version__, "transformers", transformers.__version__,
      "numpy", numpy.__version__)
"""


def ml_runtime_check(exe: Path, ml_site: Path) -> str | None:
    r = subprocess.run(  # noqa: S603
        [str(exe), "-E", "-s", "-c", ML_RUNTIME_CHECK, str(ml_site)],
        capture_output=True,
        text=True,
        timeout=600,
    )
    print(r.stdout.strip())
    if r.returncode != 0:
        return "pustaka ML gagal diimpor/dijalankan: " + (r.stderr.strip().splitlines() or ["?"])[-1]
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("engine", type=Path)
    ap.add_argument("--ml-site", type=Path)
    ap.add_argument("--expect-ml", action="store_true")
    ap.add_argument("--timeout", type=float, default=120)
    a = ap.parse_args()
    engine = a.engine.resolve()
    manifest = json.loads((engine / "engine-manifest.json").read_text(encoding="utf-8"))
    exe = engine / manifest["launch"]["executable"]
    data = Path(tempfile.mkdtemp(prefix="citenalar-smoke-"))
    args = [str(exe), *manifest["launch"]["arguments"], "--data-dir", str(data), "--log-level", "warning"]
    if a.ml_site:
        args += ["--ml-site", str(a.ml_site.resolve())]
    print("+", " ".join(args), flush=True)
    t0 = time.perf_counter()
    proc = subprocess.Popen(  # noqa: S603
        args, cwd=engine, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    lines: queue.Queue[str] = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x) for x in proc.stdout], daemon=True).start()  # type: ignore[union-attr]
    failures: list[str] = []
    try:
        try:
            hs = json.loads(lines.get(timeout=a.timeout))
        except queue.Empty:
            proc.kill()
            print(proc.stderr.read() if proc.stderr else "", file=sys.stderr)
            print("FAIL handshake: tidak ada dalam batas waktu", file=sys.stderr)
            return 1
        startup = time.perf_counter() - t0
        print(f"handshake dalam {startup:.1f} s: versi {hs.get('version')} api {hs.get('api')}")
        if hs.get("citenalar_engine") != "ready":
            failures.append(f"handshake tidak dikenal: {hs}")
        port, token = int(hs["port"]), str(hs["token"])
        health = get(port, token, "/v1/health")
        print(f"health: {health}")
        if health.get("status") not in ("ok", "ready", "healthy"):
            failures.append(f"health status: {health.get('status')}")
        models = get(port, token, "/v1/models")
        print(f"ml_available={models.get('ml_available')}")
        if a.expect_ml and not models.get("ml_available"):
            failures.append("ML pack tidak termuat (ml_available=false)")
        if a.expect_ml:
            hw = get(port, token, "/v1/system/hardware")
            print(f"hardware: {hw}")
        try:
            get(port, token, "/v1/system/shutdown", method="POST", timeout=10)
        except OSError:
            pass
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            failures.append("engine tidak berhenti setelah shutdown")
            proc.kill()
    finally:
        if proc.poll() is None:
            proc.kill()
    if a.expect_ml and a.ml_site:
        err = ml_runtime_check(exe, a.ml_site.resolve())
        if err:
            failures.append(err)
    for f in failures:
        print(f"FAIL {f}", file=sys.stderr)
    print("SMOKE OK" if not failures else "SMOKE FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
