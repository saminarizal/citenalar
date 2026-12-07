"""Kemas ML pack (dist/engine-ml) menjadi satu arsip yang diunduh aplikasi saat dibutuhkan.

    uv run --no-project --with brotli python scripts/engine/pack_ml.py dist/engine-ml out/CiteNalar-ml-win-x64.tar.br

Format: tar (POSIX/pax) dengan satu folder puncak `engine-ml/`, dikompresi Brotli (kualitas 9, jendela 16 MB).
Brotli dipilih karena .NET dapat membacanya tanpa pustaka tambahan (BrotliStream + TarReader) dan hasilnya
sekitar 30% lebih kecil daripada zip/gzip untuk paket Python ini.

Di samping arsip ditulis `<arsip>.json`: versi engine, platform, versi Python, sidik jari kompatibilitas
(ml_fingerprint), SHA-256 dan ukuran arsip, serta ukuran terpasang. Aplikasi menanam SHA-256 ini saat build
sehingga hanya arsip dari build yang sama yang diterima.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import tarfile
import time
from pathlib import Path

import brotli

QUALITY = 9
LGWIN = 24
TOP = "engine-ml"


class _BrotliWriter(io.RawIOBase):
    def __init__(self, out: io.BufferedWriter) -> None:
        self._out = out
        self._c = brotli.Compressor(quality=QUALITY, lgwin=LGWIN)

    def writable(self) -> bool:
        return True

    def write(self, b: bytes) -> int:  # type: ignore[override]
        self._out.write(self._c.process(bytes(b)))
        return len(b)

    def close(self) -> None:
        if not self.closed:
            self._out.write(self._c.finish())
            self._out.flush()
        super().close()


def _normalize(ti: tarfile.TarInfo) -> tarfile.TarInfo:
    # Arsip tidak membawa pemilik, grup, atau izin eksekusi khusus; jam diseragamkan agar hasilnya stabil.
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = ""
    ti.mtime = 0
    ti.mode = 0o755 if ti.isdir() else 0o644
    return ti


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ml_dir", type=Path, help="folder engine-ml hasil build_engine.py")
    ap.add_argument("archive", type=Path, help="berkas keluaran .tar.br")
    a = ap.parse_args()
    src: Path = a.ml_dir.resolve()
    manifest = json.loads((src / "ml-manifest.json").read_text(encoding="utf-8"))
    if not (src / "site-packages").is_dir():
        print("site-packages tidak ditemukan", file=sys.stderr)
        return 1
    a.archive.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    files = sorted(p for p in src.rglob("*") if p.is_file())
    unpacked = sum(p.stat().st_size for p in files)
    with a.archive.open("wb") as raw, _BrotliWriter(raw) as bw:
        buf = io.BufferedWriter(bw, buffer_size=1 << 20)
        with tarfile.open(fileobj=buf, mode="w|", format=tarfile.PAX_FORMAT) as tar:
            for p in files:
                tar.add(p, arcname=f"{TOP}/{p.relative_to(src).as_posix()}", recursive=False, filter=_normalize)
        buf.flush()
    h = hashlib.sha256()
    with a.archive.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    info = {
        "archive": a.archive.name,
        "sha256": h.hexdigest(),
        "bytes": a.archive.stat().st_size,
        "unpacked_bytes": unpacked,
        "files": len(files),
        "format": f"tar+brotli(q{QUALITY},lgwin{LGWIN})",
        "top_folder": TOP,
        **{k: manifest.get(k) for k in ("engine_version", "platform", "python_version", "ml_fingerprint")},
    }
    Path(str(a.archive) + ".json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    mb = 1024 * 1024
    print(
        f"{a.archive.name}: {info['bytes'] / mb:.1f} MB (terpasang {unpacked / mb:.1f} MB, {len(files)} berkas), "
        f"sha256 {info['sha256']}, {time.perf_counter() - t0:.0f} s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
