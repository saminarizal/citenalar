"""Konfigurasi runtime engine.

Tidak ada secret di sini: kredensial provider dikirim Desktop via API dan
hanya disimpan di memori (ADR-0002, docs/12 §4.1).
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LOOPBACK_HOST = "127.0.0.1"


class EngineSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CITENALAR_ENGINE_", extra="ignore")

    data_dir: Path = Field(default_factory=lambda: Path.cwd() / "engine-data")
    parent_pid: int | None = None
    log_level: str = "info"
    watchdog_interval_s: float = 1.0
    cache_ttl_hours: int = Field(default=168, ge=0, le=24 * 365)
