"""Bangun runtime AI Engine terbundel (ADR-0004) untuk platform tempat skrip ini dijalankan.

Keluaran:
  <out>/engine/            core pack: CPython standalone + dependensi inti + kode `app/` + manifest
  <out>/engine-ml/site-packages   ML pack (torch, transformers, sentence-transformers, faiss, numpy, …)

Prinsip:
- CPython dipasang lewat `uv python install <versi>`: build python-build-standalone yang unduhannya
  diverifikasi uv terhadap checksum bawaannya. Versi uv dan Python dicatat di manifest.
- Dependensi dari `uv.lock` (`uv export --frozen`) dengan `--require-hashes`: paket yang terpasang persis
  yang dikunci, tidak di-resolve ulang.
- ML pack = paket ekstra `ml` dikurangi paket core, dipasang `--no-deps` ke folder terpisah; engine
  memuatnya dengan `--ml-site` (app/main.py).
- Hanya memakai stdlib; dijalankan dengan Python apa saja yang ada di runner (`uv run --no-project`).

Contoh:
  uv run --no-project python scripts/engine/build_engine.py --out dist --python 3.12.13 --ml
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGINE_SRC = ROOT / "ai-engine"
# Modul yang tidak dibutuhkan produk (alat riset/spike) — tidak ikut dibundel.
APP_EXCLUDE = {"lab", "spike.py"}
# Ada di extra `ml` hanya untuk spike Phase 1; produk memakai ExactVectorIndex (ADR-0011), bukan FAISS.
ML_EXCLUDE = {"faiss-cpu"}
STDLIB_STRIP = {"test", "idlelib", "turtledemo", "tkinter", "ensurepip", "lib2to3"}
WINDOWS = sys.platform == "win32"


def run(cmd: list[str], cwd: Path | None = None, capture: bool = False) -> str:
    print("+", " ".join(cmd), flush=True)
    res = subprocess.run(cmd, cwd=cwd, check=True, text=True, capture_output=capture)  # noqa: S603
    return res.stdout if capture else ""


def uv() -> str:
    exe = shutil.which("uv")
    if not exe:
        raise SystemExit("uv tidak ditemukan di PATH")
    return exe


def bundled_python(root: Path) -> Path:
    return root / "python.exe" if WINDOWS else root / "bin" / "python3"


def install_python(version: str, dest: Path) -> Path:
    run([uv(), "python", "install", version])
    found = Path(run([uv(), "python", "find", "--managed-python", version], capture=True).strip())
    src_root = found.parent if WINDOWS else found.parent.parent
    print(f"CPython {version}: {src_root}")
    shutil.copytree(src_root, dest, symlinks=True)
    for marker in dest.rglob("EXTERNALLY-MANAGED"):
        marker.unlink()  # salinan milik bundel ini; dipasangi paket oleh build
    lib = dest / "Lib" if WINDOWS else next((dest / "lib").glob("python3.*"))
    for name in STDLIB_STRIP:
        target = lib / name
        if target.is_dir():
            shutil.rmtree(target)
    # Tcl/Tk (tkinter dibuang) dan pip (engine tidak memasang paket saat berjalan) tidak ikut dibundel.
    # Hanya di folder biner/data Tcl — BUKAN di folder stdlib (di Windows `lib` == `Lib`, tak peka huruf).
    tcl_like = re.compile(r"^(tcl|tk|itcl)(\d|$)|^lib(tcl|tk)|^_tkinter|^thread\d", re.IGNORECASE)
    stdlib = lib.resolve()
    for d in (dest, dest / "DLLs", dest / "tcl", dest / "lib"):
        if d.is_dir() and d.resolve() != stdlib:
            for f in d.iterdir():
                if tcl_like.search(f.name) and f.resolve() != stdlib:
                    shutil.rmtree(f) if f.is_dir() and not f.is_symlink() else f.unlink()
    site = lib / "site-packages"
    for f in site.glob("pip*") if site.is_dir() else []:
        shutil.rmtree(f) if f.is_dir() else f.unlink()
    for f in (dest / "lib-dynload", lib / "lib-dynload"):
        for t in f.glob("_tkinter*") if f.is_dir() else []:
            t.unlink()
    py = bundled_python(dest)
    if not py.exists():
        raise SystemExit(f"interpreter terbundel tidak ditemukan: {py}")
    return py


def export_requirements(extra: str | None, out: Path) -> None:
    cmd = [uv(), "export", "--frozen", "--no-dev", "--no-emit-project", "--format", "requirements-txt", "-o", str(out)]
    if extra:
        cmd += ["--extra", extra]
    run(cmd, cwd=ENGINE_SRC)


_ENTRY = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==")


def requirement_entries(text: str) -> dict[str, str]:
    """Pisahkan berkas requirements (dengan --hash dan baris lanjutan) menjadi entri per paket."""
    entries: dict[str, str] = {}
    current: list[str] = []
    name = None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0].isspace():
            current.append(line)
            continue
        if name:
            entries[name] = "\n".join(current)
        m = _ENTRY.match(line)
        name = m.group(1).lower().replace("_", "-") if m else None
        current = [line]
    if name:
        entries[name] = "\n".join(current)
    return entries


def pip_install(py: Path, req: Path, target: Path | None = None) -> None:
    cmd = [uv(), "pip", "install", "--python", str(py), "--require-hashes", "--no-deps", "--compile-bytecode", "-r", str(req)]
    cmd += ["--target", str(target)] if target else ["--break-system-packages"]
    run(cmd)


# Berkas yang tidak dipakai saat aplikasi berjalan (hanya untuk menguji paket atau mengompilasi ekstensi C++).
# Dibuang dari pack supaya installer lebih kecil tanpa mengurangi fungsi; smoke test --expect-ml memastikan
# torch, transformers, sentence-transformers, scikit-learn, scipy dan numpy tetap bisa diimpor dan dijalankan.
PRUNE_DIR_NAMES = {"tests"}  # bukan "testing": numpy.testing / torch.testing dipakai saat impor
PRUNE_PATHS = ("torch/include", "torch/share/cmake")
PRUNE_SUFFIXES_IN = {"torch/lib": (".lib",)}  # import library untuk kompilasi; DLL tetap


def prune_site(site: Path) -> tuple[int, int]:
    """Hapus folder uji, header C++ torch dan import library .lib. Kembalikan (byte, berkas) yang dibuang."""
    removed_bytes = removed_files = 0

    def drop(p: Path) -> None:
        nonlocal removed_bytes, removed_files
        if p.is_dir():
            b, n = dir_size(p)
            shutil.rmtree(p)
        else:
            b, n = p.stat().st_size, 1
            p.unlink()
        removed_bytes += b
        removed_files += n

    if not site.exists():
        return 0, 0
    for rel in PRUNE_PATHS:
        if (site / rel).exists():
            drop(site / rel)
    for rel, suffixes in PRUNE_SUFFIXES_IN.items():
        if (site / rel).is_dir():
            for f in list((site / rel).iterdir()):
                if f.is_file() and f.suffix.lower() in suffixes:
                    drop(f)
    found = (p for p in site.rglob("*") if p.is_dir() and p.name in PRUNE_DIR_NAMES)
    for d in sorted(found, key=lambda p: len(p.parts)):
        if d.exists() and ((d / "__init__.py").exists() or any(d.glob("test_*.py"))):
            drop(d)
    return removed_bytes, removed_files


def copy_app(dest: Path) -> None:
    def ignore(d: str, names: list[str]) -> set[str]:
        skip = {n for n in names if n == "__pycache__" or n.endswith((".pyc", ".pyo"))}
        if Path(d).resolve() == (ENGINE_SRC / "app").resolve():
            skip |= APP_EXCLUDE & set(names)
        return skip

    shutil.copytree(ENGINE_SRC / "app", dest / "app", ignore=ignore)
    run([str(bundled_python(dest / "python")), "-E", "-s", "-m", "compileall", "-q", str(dest / "app")])


def installed_packages(py: Path, path: Path | None = None) -> list[dict[str, str]]:
    code = (
        "import importlib.metadata as m, json, sys\n"
        "paths = sys.argv[1:] or None\n"
        "d = m.distributions(path=paths) if paths else m.distributions()\n"
        "print(json.dumps(sorted(({'name': x.metadata['Name'], 'version': x.version, "
        "'license': (x.metadata.get('License-Expression') or x.metadata.get('License') or '').splitlines()[0][:80] "
        "if (x.metadata.get('License-Expression') or x.metadata.get('License')) else None} for x in d), "
        "key=lambda r: r['name'].lower())))\n"
    )
    args = [str(py), "-E", "-s", "-c", code] + ([str(path)] if path else [])
    return json.loads(run(args, capture=True))


def dir_size(p: Path) -> tuple[int, int]:
    files = [f for f in p.rglob("*") if f.is_file() and not f.is_symlink()]
    return sum(f.stat().st_size for f in files), len(files)


def write_file_hashes(root: Path, out: Path) -> None:
    lines = []
    for f in sorted(x for x in root.rglob("*") if x.is_file() and not x.is_symlink() and x != out):
        h = hashlib.sha256(f.read_bytes()).hexdigest()
        lines.append(f"{h}  {f.relative_to(root).as_posix()}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def git_commit() -> str | None:
    git = shutil.which("git")
    if not git:
        return None
    try:
        return run([git, "rev-parse", "HEAD"], cwd=ROOT, capture=True).strip() or None
    except subprocess.CalledProcessError:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--python", default="3.12.13")
    ap.add_argument("--ml", action="store_true", help="bangun juga ML pack")
    a = ap.parse_args()
    t0 = time.perf_counter()
    out: Path = a.out.resolve()
    engine = out / "engine"
    if engine.exists():
        shutil.rmtree(engine)
    engine.mkdir(parents=True)
    work = out / "_work"
    work.mkdir(parents=True, exist_ok=True)

    py = install_python(a.python, engine / "python")
    core_req = work / "core.txt"
    export_requirements(None, core_req)
    pip_install(py, core_req)
    pruned = {"core": (0, 0), "ml": (0, 0)}
    for site in (p for p in (engine / "python").rglob("site-packages") if p.is_dir()):
        b, n = prune_site(site)
        pruned["core"] = (pruned["core"][0] + b, pruned["core"][1] + n)
    copy_app(engine)

    ml_packages: list[dict[str, str]] = []
    ml_size = (0, 0)
    all_req = work / "ml-all.txt"
    export_requirements("ml", all_req)
    core = requirement_entries(core_req.read_text(encoding="utf-8"))
    ml_only = {
        k: v
        for k, v in requirement_entries(all_req.read_text(encoding="utf-8")).items()
        if k not in core and k not in ML_EXCLUDE
    }
    # Sidik jari kompatibilitas komponen AI: platform, versi Python, dan daftar paket ML beserta versinya
    # (tanpa hash). Komponen AI yang diunduh belakangan hanya dipakai engine bila sidik jarinya sama, jadi
    # pembaruan aplikasi yang tidak mengubah paket ML tidak memaksa unduh ulang.
    ml_fingerprint = hashlib.sha256(
        "\n".join(
            [f"{sys.platform}-{platform.machine().lower()}", a.python]
            + sorted(v.split(" ")[0].split(";")[0].strip().lower() for v in ml_only.values())
        ).encode()
    ).hexdigest()
    if a.ml:
        ml_req = work / "ml.txt"
        ml_req.write_text("\n".join(ml_only.values()) + "\n", encoding="utf-8")
        site = out / "engine-ml" / "site-packages"
        if site.parent.exists():
            shutil.rmtree(site.parent)
        pip_install(py, ml_req, target=site)
        pruned["ml"] = prune_site(site)
        ml_packages = installed_packages(py, site)
        ml_size = dir_size(site)

    from_version = re.search(r'__version__ = "([^"]+)"', (ENGINE_SRC / "app" / "__init__.py").read_text())
    core_size = dir_size(engine)
    manifest = {
        "engine_version": from_version.group(1) if from_version else None,
        "api": "v1",
        "platform": f"{sys.platform}-{platform.machine().lower()}",
        "python_version": a.python,
        "ml_fingerprint": ml_fingerprint,
        "python_source": "python-build-standalone via `uv python install` (checksum diverifikasi uv)",
        "uv_version": run([uv(), "--version"], capture=True).strip(),
        "git_commit": git_commit(),
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "launch": {
            "executable": "python/python.exe" if WINDOWS else "python/bin/python3",
            "arguments": ["-E", "-s", "-B", "-m", "app.main"],
            "working_directory": ".",
            "ml_site_argument": "--ml-site <engine-ml/site-packages>",
        },
        "core": {"bytes": core_size[0], "files": core_size[1], "packages": installed_packages(py)},
        "ml": {"bytes": ml_size[0], "files": ml_size[1], "packages": ml_packages} if a.ml else None,
        "excluded_from_app": sorted(APP_EXCLUDE),
        "excluded_from_ml": sorted(ML_EXCLUDE),
        "pruned": {
            "rules": {
                "dirs": sorted(PRUNE_DIR_NAMES),
                "paths": list(PRUNE_PATHS),
                "suffixes": PRUNE_SUFFIXES_IN,
            },
            "core": {"bytes": pruned["core"][0], "files": pruned["core"][1]},
            "ml": {"bytes": pruned["ml"][0], "files": pruned["ml"][1]},
        },
    }
    (engine / "engine-manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    write_file_hashes(engine, engine / "files.sha256")
    if a.ml:
        write_file_hashes(out / "engine-ml", out / "engine-ml" / "files.sha256")
        (out / "engine-ml" / "ml-manifest.json").write_text(
            json.dumps(
                {k: manifest[k] for k in ("engine_version", "platform", "python_version", "ml_fingerprint", "ml")},
                indent=2,
            ),
            encoding="utf-8",
        )
    shutil.rmtree(work)
    mb = 1024 * 1024
    print(
        f"core pack: {core_size[0] / mb:.1f} MB, {core_size[1]} berkas"
        + (f"; ML pack: {ml_size[0] / mb:.1f} MB, {ml_size[1]} berkas" if a.ml else "")
        + f"; dibuang: core {pruned['core'][0] / mb:.1f} MB, ml {pruned['ml'][0] / mb:.1f} MB"
        + f"; {time.perf_counter() - t0:.0f} s"
    )
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"### Engine pack ({manifest['platform']})\n\n| Pack | MB | Berkas |\n|---|---|---|\n")
            f.write(f"| core | {core_size[0] / mb:.1f} | {core_size[1]} |\n")
            if a.ml:
                f.write(f"| ml | {ml_size[0] / mb:.1f} | {ml_size[1]} |\n")
            f.write(
                f"\nDibuang (folder uji, header C++ dan .lib torch): core {pruned['core'][0] / mb:.1f} MB, "
                f"ml {pruned['ml'][0] / mb:.1f} MB\n"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
