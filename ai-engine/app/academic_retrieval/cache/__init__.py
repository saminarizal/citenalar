"""Cache hasil pencarian per provider di engine.db (docs/07 §4, TTL default 7 hari).

Kunci = provider + terjemahan query (parameter asli) + jumlah maksimum + tingkat akses
(ada/tidaknya key/insttoken, BUKAN nilainya). Nilai = ProviderSearchResult JSON apa adanya,
termasuk `retrieved_at` asli tiap record, sehingga UI bisa menampilkan umur data dengan jujur.
Hanya Python yang menulis engine.db (ADR-0003).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.academic_retrieval.metadata_normalizer import ProviderSearchResult

SCHEMA_VERSION = 1
DEFAULT_TTL_HOURS = 168

_DDL = """
CREATE TABLE IF NOT EXISTS metadata_cache (
  cache_key TEXT PRIMARY KEY,
  provider_id TEXT NOT NULL,
  request_json TEXT NOT NULL,
  response_json TEXT NOT NULL,
  http_status INTEGER NOT NULL,
  retrieved_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_cache_exp ON metadata_cache(expires_at);
CREATE INDEX IF NOT EXISTS ix_cache_provider ON metadata_cache(provider_id);
"""


def _now() -> datetime:
    return datetime.now(UTC)


def cache_key(provider: str, request: dict[str, Any]) -> str:
    blob = json.dumps({"v": SCHEMA_VERSION, "provider": provider, **request}, sort_keys=True, default=str)
    return f"{provider}:search:{hashlib.sha256(blob.encode()).hexdigest()}"


class SearchCache:
    def __init__(self, path: Path, ttl_hours: int = DEFAULT_TTL_HOURS) -> None:
        self.path = path
        self.ttl = timedelta(hours=ttl_hours)
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.executescript(_DDL)
        self.purge_expired()

    # -- sinkron (dipanggil lewat to_thread) --------------------------------------------
    def _get(self, key: str) -> tuple[ProviderSearchResult, str] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT response_json, retrieved_at FROM metadata_cache WHERE cache_key=? AND expires_at>?",
                (key, _now().isoformat()),
            ).fetchone()
        if row is None:
            return None
        return ProviderSearchResult.model_validate_json(row[0]), str(row[1])

    def _put(self, key: str, provider: str, request: dict[str, Any], result: ProviderSearchResult) -> None:
        now = _now()
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO metadata_cache VALUES (?,?,?,?,?,?,?)",
                (
                    key,
                    provider,
                    json.dumps(request, sort_keys=True, default=str),
                    result.model_dump_json(),
                    200,
                    now.isoformat(timespec="seconds"),
                    (now + self.ttl).isoformat(timespec="seconds"),
                ),
            )

    def purge_expired(self) -> int:
        with self._lock:
            cur = self._conn.execute("DELETE FROM metadata_cache WHERE expires_at<=?", (_now().isoformat(),))
        return cur.rowcount

    def clear(self, provider: str | None = None) -> int:
        with self._lock:
            if provider:
                cur = self._conn.execute("DELETE FROM metadata_cache WHERE provider_id=?", (provider,))
            else:
                cur = self._conn.execute("DELETE FROM metadata_cache")
        return cur.rowcount

    def stats(self) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT provider_id, COUNT(*), MIN(retrieved_at), MAX(retrieved_at), "
                "SUM(LENGTH(response_json)) FROM metadata_cache WHERE expires_at>? GROUP BY provider_id",
                (_now().isoformat(),),
            ).fetchall()
        return {
            "ttl_hours": int(self.ttl.total_seconds() // 3600),
            "providers": [
                {"provider": r[0], "entries": r[1], "oldest": r[2], "newest": r[3], "bytes": r[4] or 0}
                for r in rows
            ],
        }

    # -- async ---------------------------------------------------------------------------
    async def get(self, key: str) -> tuple[ProviderSearchResult, str] | None:
        return await asyncio.to_thread(self._get, key)

    async def put(
        self, key: str, provider: str, request: dict[str, Any], result: ProviderSearchResult
    ) -> None:
        await asyncio.to_thread(self._put, key, provider, request, result)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
