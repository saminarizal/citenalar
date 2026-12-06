"""Rekomendasi sitasi (lihat app.recommendation).

- POST /v1/recommend — sinkron, hasil lengkap.
- POST /v1/recommend/jobs, GET/DELETE /v1/recommend/jobs/{id} — bertahap: tahap, progres,
  hasil parsial, batal.
- POST /v1/models/warmup — muat model embedding + NLI lebih awal (dipanggil saat halaman dibuka).
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from fastapi import APIRouter, Request

from app.core.errors import ErrorCode, error_response
from app.model_management import ModelManager, ModelUnavailable
from app.recommendation import (
    RecommendationManager,
    RecommendJobStatus,
    RecommendRequest,
    RecommendResult,
    recommend,
)

router = APIRouter(prefix="/v1", tags=["recommendation"])


def _check(body: RecommendRequest) -> Any:
    if body.year_from and body.year_to and body.year_from > body.year_to:
        return error_response(400, ErrorCode.VALIDATION_ERROR, "Tahun awal lebih besar dari tahun akhir.")
    return None


def _mgr(request: Request) -> RecommendationManager:
    m: RecommendationManager = request.app.state.recommend
    return m


@router.post("/recommend", response_model=RecommendResult)
async def recommend_endpoint(body: RecommendRequest, request: Request) -> Any:
    if (bad := _check(body)) is not None:
        return bad
    return await recommend(body, request.app.state.providers, request.app.state.models)


@router.post("/recommend/jobs", status_code=202, response_model=RecommendJobStatus)
async def start_recommend_job(body: RecommendRequest, request: Request) -> Any:
    if (bad := _check(body)) is not None:
        return bad
    return _mgr(request).start(body)


@router.get("/recommend/jobs/{job_id}", response_model=RecommendJobStatus)
async def recommend_job(job_id: str, request: Request) -> Any:
    st = _mgr(request).get(job_id)
    if st is None:
        return error_response(
            404, ErrorCode.NOT_FOUND, "Job rekomendasi tidak ditemukan (mungkin kedaluwarsa)."
        )
    return st


@router.delete("/recommend/jobs/{job_id}", response_model=RecommendJobStatus)
async def cancel_recommend_job(job_id: str, request: Request) -> Any:
    st = await _mgr(request).cancel(job_id)
    if st is None:
        return error_response(
            404, ErrorCode.NOT_FOUND, "Job rekomendasi tidak ditemukan (mungkin kedaluwarsa)."
        )
    return st


@router.post("/models/warmup", response_model=None)
async def warmup_models(request: Request) -> Any:
    """Muat model default ke memori di thread terpisah. Aman dipanggil berulang: model yang sudah
    dimuat dipakai ulang."""
    models: ModelManager = request.app.state.models
    t0 = time.perf_counter()
    try:
        emb, nli = await asyncio.to_thread(lambda: (models.embedder(), models.nli()))
    except ModelUnavailable as exc:
        return error_response(409, ErrorCode.MODEL_NOT_INSTALLED, str(exc))
    return {"embedding": emb.tag, "nli": nli.tag, "load_ms": int((time.perf_counter() - t0) * 1000)}
