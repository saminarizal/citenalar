"""Entry point proses engine.

Kontrak handshake (docs/08 §2): setelah server siap menerima koneksi, baris
PERTAMA stdout adalah satu objek JSON:

    {"citenalar_engine":"ready","port":<int>,"token":"<str>","version":"<str>","api":"v1"}

Desktop membaca baris itu, menyimpan token di memori, lalu memakai
`Authorization: Bearer <token>` di setiap request ke http://127.0.0.1:<port>.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import socket
import sys
from pathlib import Path

import uvicorn

from app import __version__
from app.application import create_app
from app.config.settings import LOOPBACK_HOST, EngineSettings
from app.core.security import new_session_token
from app.core.watchdog import watch_parent

log = logging.getLogger("citenalar.engine")


def _bind_loopback() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((LOOPBACK_HOST, 0))  # port dinamis, hanya loopback
    sock.listen(128)
    sock.set_inheritable(True)
    return sock


def handshake_line(port: int, token: str) -> str:
    return json.dumps(
        {"citenalar_engine": "ready", "port": port, "token": token, "version": __version__, "api": "v1"},
        separators=(",", ":"),
    )


def add_ml_site(path: Path) -> bool:
    """Tambahkan ML pack terpisah (torch, transformers, …) ke sys.path. Folder yang tidak ada diabaikan:
    engine tetap jalan dengan core pack saja dan melaporkan ml_available=false."""
    import site

    if not path.is_dir():
        logging.getLogger(__name__).warning("ML pack tidak ditemukan di %s; berjalan tanpa ML.", path)
        return False
    site.addsitedir(str(path))  # memproses .pth (mis. dari paket yang memerlukannya)
    return True


def parse_args(argv: list[str] | None = None) -> EngineSettings:
    p = argparse.ArgumentParser(prog="citenalar-engine")
    p.add_argument("--data-dir", type=Path, required=False)
    p.add_argument("--parent-pid", type=int, required=False)
    p.add_argument("--log-level", default="info")
    p.add_argument(
        "--ml-site",
        type=Path,
        required=False,
        help="folder site-packages ML pack (ADR-0004); ditambahkan ke sys.path bila ada",
    )
    a = p.parse_args(argv)
    if a.ml_site is not None:
        add_ml_site(a.ml_site)
    kwargs: dict[str, object] = {"log_level": a.log_level}
    if a.data_dir is not None:
        kwargs["data_dir"] = a.data_dir
    if a.parent_pid is not None:
        kwargs["parent_pid"] = a.parent_pid
    return EngineSettings(**kwargs)  # type: ignore[arg-type]


async def serve(settings: EngineSettings) -> None:
    sock = _bind_loopback()
    port = sock.getsockname()[1]
    token = new_session_token()
    allowed_hosts = [f"{LOOPBACK_HOST}:{port}"]

    server: uvicorn.Server | None = None

    def request_shutdown() -> None:
        if server is not None:
            server.should_exit = True

    def on_ready() -> None:
        # stdout dicadangkan untuk handshake; log ke stderr.
        sys.stdout.write(handshake_line(port, token) + "\n")
        sys.stdout.flush()

    app = create_app(settings, token, allowed_hosts, on_ready=on_ready, request_shutdown=request_shutdown)
    config = uvicorn.Config(
        app,
        log_level=settings.log_level,
        access_log=False,  # jangan log header (token)
        server_header=False,
        lifespan="on",
    )
    server = uvicorn.Server(config)

    watchdog: asyncio.Task[None] | None = None
    if settings.parent_pid is not None:
        watchdog = asyncio.create_task(
            watch_parent(settings.parent_pid, request_shutdown, settings.watchdog_interval_s)
        )
    try:
        await server.serve(sockets=[sock])
    finally:
        if watchdog is not None:
            watchdog.cancel()
        sock.close()


def run(argv: list[str] | None = None) -> None:
    settings = parse_args(argv)
    logging.basicConfig(stream=sys.stderr, level=settings.log_level.upper())
    asyncio.run(serve(settings))


if __name__ == "__main__":
    run()
