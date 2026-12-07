"""Bongkar arsip komponen AI (.tar.br) ke folder tujuan, untuk menguji arsip di CI seperti aplikasi memakainya.

    uv run --no-project --with brotli python scripts/engine/unpack_ml.py out/CiteNalar-ml-win-x64.tar.br <runtime>

Hasilnya `<runtime>/engine-ml/site-packages`, lalu smoke_engine.py dijalankan dengan --ml-site ke sana.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tarfile
from pathlib import Path

import brotli


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("archive", type=Path)
    ap.add_argument("dest", type=Path)
    a = ap.parse_args()
    info = json.loads(Path(str(a.archive) + ".json").read_text(encoding="utf-8"))
    data = a.archive.read_bytes()
    if hashlib.sha256(data).hexdigest() != info["sha256"]:
        print("SHA-256 arsip tidak cocok", file=sys.stderr)
        return 1
    tar_bytes = brotli.decompress(data)
    import io

    dest = a.dest.resolve()
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:") as tar:
        tar.extractall(dest, filter="data")
    print(f"dibongkar ke {dest / info['top_folder']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
