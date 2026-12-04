"""Matikan engine bila proses induk (Desktop) hilang (docs/04 §5)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

import psutil

log = logging.getLogger("citenalar.watchdog")


def parent_alive(pid: int) -> bool:
    try:
        proc = psutil.Process(pid)
        return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False


async def watch_parent(pid: int, on_lost: Callable[[], None], interval_s: float = 1.0) -> None:
    while True:
        if not parent_alive(pid):
            log.warning("parent process %s is gone; shutting down", pid)
            on_lost()
            return
        await asyncio.sleep(interval_s)
