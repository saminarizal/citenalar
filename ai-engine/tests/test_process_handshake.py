"""Integrasi VC-003: spawn proses engine nyata, baca handshake, panggil API, uji watchdog & shutdown."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psutil
import pytest

ENGINE_CMD = [sys.executable, "-m", "app.main"]
ROOT = Path(__file__).resolve().parents[1]


def _spawn(parent_pid: int, data_dir: Path) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [*ENGINE_CMD, "--data-dir", str(data_dir), "--parent-pid", str(parent_pid), "--log-level", "warning"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _read_handshake(proc: subprocess.Popen[str], timeout_s: float = 30.0) -> dict[str, object]:
    assert proc.stdout is not None
    deadline = time.monotonic() + timeout_s
    line = proc.stdout.readline()
    assert time.monotonic() < deadline, "handshake timeout"
    assert line, f"engine exited without handshake: {proc.stderr.read() if proc.stderr else ''}"
    return json.loads(line)


@pytest.fixture
def fake_parent() -> subprocess.Popen[bytes]:
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    yield p
    if p.poll() is None:
        p.kill()


def test_handshake_and_authenticated_call(tmp_path: Path, fake_parent: subprocess.Popen[bytes]) -> None:
    proc = _spawn(fake_parent.pid, tmp_path)
    try:
        hs = _read_handshake(proc)
        assert hs["citenalar_engine"] == "ready" and hs["api"] == "v1"
        port, token = int(hs["port"]), str(hs["token"])  # type: ignore[arg-type]

        base = f"http://127.0.0.1:{port}"
        assert httpx.get(f"{base}/v1/health").status_code == 401
        r = httpx.get(f"{base}/v1/health", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200 and r.json()["status"] == "ok"

        # Hanya loopback: tidak ada listener engine di alamat non-127.0.0.1.
        # Periksa seluruh pohon proses: di Windows, python.exe venv adalah launcher yang
        # menjalankan interpreter asli sebagai proses anak (socket dimiliki anak).
        root = psutil.Process(proc.pid)
        tree = [root, *root.children(recursive=True)]
        listeners = [
            c.laddr for p in tree for c in p.net_connections(kind="inet") if c.status == psutil.CONN_LISTEN
        ]
        assert listeners and all(addr.ip == "127.0.0.1" for addr in listeners)

        # Token tidak bocor ke stderr/log
        r = httpx.post(f"{base}/v1/system/shutdown", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 202
        proc.wait(timeout=10)
        assert proc.stderr is not None
        assert token not in proc.stderr.read()
    finally:
        if proc.poll() is None:
            proc.kill()


def test_engine_exits_when_parent_dies(tmp_path: Path, fake_parent: subprocess.Popen[bytes]) -> None:
    proc = _spawn(fake_parent.pid, tmp_path)
    try:
        _read_handshake(proc)
        fake_parent.kill()
        fake_parent.wait()
        t0 = time.monotonic()
        proc.wait(timeout=10)
        assert time.monotonic() - t0 <= 5.0, "engine must stop within 5 s after parent exit (CN-003 AC)"
    finally:
        if proc.poll() is None:
            proc.kill()


def test_ml_site_is_added_to_sys_path(tmp_path: Path) -> None:
    import sys

    from app.main import add_ml_site, parse_args

    site_dir = tmp_path / "ml" / "site-packages"
    (site_dir / "fake_ml_mod").mkdir(parents=True)
    (site_dir / "fake_ml_mod" / "__init__.py").write_text("X = 1\n", encoding="utf-8")
    assert not add_ml_site(tmp_path / "missing")
    before = list(sys.path)
    try:
        parse_args(["--ml-site", str(site_dir), "--data-dir", str(tmp_path / "d")])
        import importlib

        assert importlib.import_module("fake_ml_mod").X == 1
    finally:
        sys.path[:] = before
        sys.modules.pop("fake_ml_mod", None)
