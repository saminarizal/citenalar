"""LLM lokal (Ollama) dan parafrase berjejak (eksperimen).

- GET  /v1/llm/status — apakah Ollama berjalan di komputer ini, versi, dan model yang sudah diunduh.
- POST /v1/paraphrase — paragraf dari kalimat sumber bernomor, setiap kalimat diperiksa ulang.
- POST /v1/llm/benchmark — sama, dengan contoh sintetis tetap: untuk mengukur kecepatan dan kualitas
  di perangkat.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.core.errors import ErrorCode, error_response
from app.generation import OllamaClient, OllamaError, OllamaModel
from app.model_management import ModelUnavailable
from app.paraphrase import BENCHMARK, DEFAULT_MODEL, ParaphraseRequest, ParaphraseResult, paraphrase

router = APIRouter(prefix="/v1", tags=["llm"])


class LlmStatus(BaseModel):
    available: bool
    url: str
    version: str | None = None
    models: list[OllamaModel] = Field(default_factory=list)
    default_model: str = DEFAULT_MODEL
    message: str | None = None


class BenchmarkIn(BaseModel):
    model: str = Field(default=DEFAULT_MODEL, min_length=1, max_length=100)
    lang: str = Field(default="en", pattern="^(en|id)$")


def _client(request: Request) -> OllamaClient:
    return OllamaClient(
        getattr(request.app.state, "ollama_url", None), getattr(request.app.state, "ollama_transport", None)
    )


def _err(exc: OllamaError) -> JSONResponse:
    if exc.kind == "unavailable":
        return error_response(503, ErrorCode.PROVIDER_UNAVAILABLE, exc.message)
    if exc.kind == "model_missing":
        return error_response(
            404,
            ErrorCode.MODEL_NOT_INSTALLED,
            f"{exc.message} Unduh dulu, mis. `ollama pull {DEFAULT_MODEL}`.",
        )
    return error_response(502, ErrorCode.PROVIDER_UNAVAILABLE, exc.message)


@router.get("/llm/status")
async def status(request: Request) -> LlmStatus:
    async with _client(request) as c:
        try:
            return LlmStatus(available=True, url=c.url, version=await c.version(), models=await c.models())
        except OllamaError as exc:
            return LlmStatus(available=False, url=c.url, message=exc.message)


async def _run(req: ParaphraseRequest, request: Request) -> Any:
    try:
        async with _client(request) as c:
            return await paraphrase(req, request.app.state.models, c)
    except OllamaError as exc:
        return _err(exc)
    except ModelUnavailable as exc:
        return error_response(409, ErrorCode.MODEL_NOT_INSTALLED, str(exc))


@router.post("/paraphrase", response_model=None)
async def run_paraphrase(body: ParaphraseRequest, request: Request) -> ParaphraseResult | JSONResponse:
    res: ParaphraseResult | JSONResponse = await _run(body, request)
    return res


@router.post("/llm/benchmark", response_model=None)
async def benchmark(body: BenchmarkIn, request: Request) -> ParaphraseResult | JSONResponse:
    req = BENCHMARK.model_copy(update={"model": body.model, "lang": body.lang})
    res: ParaphraseResult | JSONResponse = await _run(req, request)
    return res
