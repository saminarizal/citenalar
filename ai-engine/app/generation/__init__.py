"""Klien Ollama lokal (https://github.com/ollama/ollama/blob/main/docs/api.md).

Hanya alamat loopback yang diizinkan: CiteNalar tidak memakai gateway AI atau server LLM pihak ketiga.
Ollama dipasang terpisah oleh pengguna; engine hanya memanggil API lokalnya.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel

DEFAULT_URL = "http://127.0.0.1:11434"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class OllamaError(Exception):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind  # "unavailable" | "model_missing" | "bad_output" | "error"
        self.message = message


class OllamaModel(BaseModel):
    name: str
    size_bytes: int | None = None
    parameter_size: str | None = None
    quantization: str | None = None


class OllamaStats(BaseModel):
    """Waktu dari Ollama (nanodetik di API) dalam milidetik."""

    total_ms: int
    load_ms: int
    prompt_tokens: int
    prompt_ms: int
    output_tokens: int
    output_ms: int

    @property
    def tokens_per_s(self) -> float | None:
        return round(self.output_tokens / (self.output_ms / 1000), 2) if self.output_ms > 0 else None


def ollama_url() -> str:
    url = os.environ.get("CITENALAR_OLLAMA_URL", DEFAULT_URL).rstrip("/")
    host = urlparse(url).hostname or ""
    if host not in LOOPBACK:
        raise ValueError(
            "Ollama harus berjalan di komputer ini (127.0.0.1/localhost); alamat lain tidak diizinkan."
        )
    return url


class OllamaClient:
    def __init__(
        self, base_url: str | None = None, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        url = (base_url or ollama_url()).rstrip("/")
        if (urlparse(url).hostname or "") not in LOOPBACK:
            raise ValueError("Ollama harus berjalan di komputer ini (127.0.0.1/localhost).")
        self.url = url
        # Generasi di CPU bisa lama; batas waktu longgar untuk respons, ketat untuk koneksi.
        self._http = httpx.AsyncClient(
            base_url=url, transport=transport, timeout=httpx.Timeout(600.0, connect=3.0), trust_env=False
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> OllamaClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def _call(self, method: str, path: str, **kw: Any) -> Any:
        try:
            r = await self._http.request(method, path, **kw)
        except httpx.TransportError as exc:
            raise OllamaError(
                "unavailable", f"Ollama tidak berjalan di {self.url}. Buka aplikasi Ollama lalu coba lagi."
            ) from exc
        if r.status_code == 404:
            raise OllamaError("model_missing", _detail(r) or "Model belum diunduh di Ollama.")
        if r.status_code >= 400:
            raise OllamaError(
                "error", f"Ollama menjawab HTTP {r.status_code}: {_detail(r) or r.reason_phrase}"
            )
        return r.json()

    async def version(self) -> str:
        return str((await self._call("GET", "/api/version")).get("version", "?"))

    async def models(self) -> list[OllamaModel]:
        data = await self._call("GET", "/api/tags")
        out = []
        for m in data.get("models") or []:
            d = m.get("details") or {}
            out.append(
                OllamaModel(
                    name=m.get("name") or m.get("model") or "?",
                    size_bytes=m.get("size"),
                    parameter_size=d.get("parameter_size"),
                    quantization=d.get("quantization_level"),
                )
            )
        return sorted(out, key=lambda m: m.name)

    async def chat_json(
        self, model: str, system: str, user: str, schema: dict[str, Any], options: dict[str, Any]
    ) -> tuple[dict[str, Any], OllamaStats]:
        """Satu jawaban terstruktur (format = JSON schema), tanpa streaming."""
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "format": schema,
            "options": options,
            "stream": False,
            "keep_alive": "10m",
        }
        data = await self._call("POST", "/api/chat", json=body)
        content = ((data.get("message") or {}).get("content") or "").strip()
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise OllamaError("bad_output", "Keluaran model bukan JSON yang valid.") from exc
        if not isinstance(parsed, dict):
            raise OllamaError("bad_output", "Keluaran model tidak berbentuk objek JSON.")

        def ms(k: str) -> int:
            return int((data.get(k) or 0) / 1_000_000)

        stats = OllamaStats(
            total_ms=ms("total_duration"),
            load_ms=ms("load_duration"),
            prompt_tokens=int(data.get("prompt_eval_count") or 0),
            prompt_ms=ms("prompt_eval_duration"),
            output_tokens=int(data.get("eval_count") or 0),
            output_ms=ms("eval_duration"),
        )
        return parsed, stats


def _detail(r: httpx.Response) -> str | None:
    try:
        j = r.json()
    except ValueError:
        return None
    return str(j.get("error")) if isinstance(j, dict) and j.get("error") else None
