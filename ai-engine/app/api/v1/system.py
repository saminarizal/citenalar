"""Endpoint sistem: health, hardware, process, shutdown (docs/08 §3)."""

from __future__ import annotations

import os
import platform
import shutil
import sys
import time
from typing import Literal

import psutil
from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import __version__

router = APIRouter(prefix="/v1", tags=["system"])

_STARTED = time.monotonic()


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    api: Literal["v1"]
    uptime_s: float
    models_loaded: list[str]
    python: str


class Hardware(BaseModel):
    os: str
    os_version: str
    machine: str
    cpu_logical: int | None
    cpu_physical: int | None
    ram_total_mb: int
    disk_free_mb: int
    cuda_available: bool | None
    mps_available: bool | None
    torch_installed: bool


@router.get("/health", response_model=Health)
async def health() -> Health:
    return Health(
        status="ok",
        version=__version__,
        api="v1",
        uptime_s=round(time.monotonic() - _STARTED, 3),
        models_loaded=[],  # diisi model manager (Phase 4)
        python=sys.version.split()[0],
    )


def _gpu_flags() -> tuple[bool | None, bool | None, bool]:
    try:
        import torch
    except ImportError:
        return None, None, False
    mps = getattr(torch.backends, "mps", None)
    return bool(torch.cuda.is_available()), bool(mps and mps.is_available()), True


@router.get("/system/hardware", response_model=Hardware)
def hardware(request: Request) -> Hardware:
    data_dir = request.app.state.settings.data_dir
    cuda, mps, has_torch = _gpu_flags()
    return Hardware(
        os=platform.system(),
        os_version=platform.version(),
        machine=platform.machine(),
        cpu_logical=psutil.cpu_count(logical=True),
        cpu_physical=psutil.cpu_count(logical=False),
        ram_total_mb=psutil.virtual_memory().total // (1024 * 1024),
        disk_free_mb=shutil.disk_usage(data_dir if os.path.exists(data_dir) else ".").free // (1024 * 1024),
        cuda_available=cuda,
        mps_available=mps,
        torch_installed=has_torch,
    )


class ProcessStats(BaseModel):
    """Pemakaian sumber daya proses engine ini saja (bukan seluruh sistem)."""

    pid: int
    rss_mb: float
    cpu_percent: float | None  # None pada panggilan pertama: belum ada interval pembanding
    cpu_count: int | None
    threads: int
    uptime_s: float


_PROC: psutil.Process | None = None


@router.get("/system/process", response_model=ProcessStats)
def process_stats() -> ProcessStats:
    global _PROC
    first = _PROC is None
    if _PROC is None:
        _PROC = psutil.Process(os.getpid())
    with _PROC.oneshot():
        cpu = _PROC.cpu_percent(interval=None)  # % satu inti sejak panggilan sebelumnya
        rss = _PROC.memory_info().rss
        threads = _PROC.num_threads()
    return ProcessStats(
        pid=_PROC.pid,
        rss_mb=round(rss / (1024 * 1024), 1),
        cpu_percent=None if first else round(cpu, 1),
        cpu_count=psutil.cpu_count(logical=True),
        threads=threads,
        uptime_s=round(time.monotonic() - _STARTED, 3),
    )


@router.post("/system/shutdown", status_code=202)
async def shutdown(request: Request) -> dict[str, str]:
    request.app.state.request_shutdown()
    return {"status": "shutting_down"}
