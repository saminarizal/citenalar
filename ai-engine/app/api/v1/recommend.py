"""POST /v1/recommend — rekomendasi sitasi untuk sebuah klaim (lihat app.recommendation)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from app.core.errors import ErrorCode, error_response
from app.recommendation import RecommendRequest, RecommendResult, recommend

router = APIRouter(prefix="/v1", tags=["recommendation"])


@router.post("/recommend", response_model=RecommendResult)
async def recommend_endpoint(body: RecommendRequest, request: Request) -> Any:
    if body.year_from and body.year_to and body.year_from > body.year_to:
        return error_response(400, ErrorCode.VALIDATION_ERROR, "Tahun awal lebih besar dari tahun akhir.")
    return await recommend(body, request.app.state.providers, request.app.state.models)
