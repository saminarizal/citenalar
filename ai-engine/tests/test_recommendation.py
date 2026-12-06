"""Rekomendasi sitasi dengan provider dan model palsu (deterministik, tanpa jaringan/torch)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.academic_retrieval.metadata_normalizer import Author, Identifiers, Publication
from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token
from app.model_management import ModelUnavailable
from app.recommendation import (
    RecommendRequest,
    claim_query,
    looks_indonesian,
    recommend,
    strip_citations,
)

from .test_pipeline import FakeModels
from .test_verification import Fake, Reg

T = "2026-12-06T00:00:00+00:00"
CLAIM = "Surrogate models speed up morphodynamic simulations [3]."


# Teks sintetis untuk test, bukan kutipan publikasi mana pun.
def pub(title: str, abstract: str | None, doi: str) -> Publication:
    return Publication(
        provider="x",
        title=title,
        year=2022,
        abstract=abstract,
        authors=[Author(name="A. Author")],
        identifiers=Identifiers(doi=doi),
        retrieved_at=T,
    )


SUPPORT = pub(
    "Fast surrogate models",
    "We trained a network on simulated storms. Surrogate models speed up morphodynamic simulations considerably.",
    "10.5555/support",
)
CONTRA = pub(
    "Limits of surrogates",
    "Long runs were analysed. Surrogate models did not speed up morphodynamic simulations once retraining was counted.",
    "10.5555/contra",
)
NEUTRAL = pub(
    "Surrogate calibration",
    "Surrogate models were used to calibrate morphodynamic simulations. Calibration accuracy improved.",
    "10.5555/neutral",
)
NOABS = pub("Morphodynamic surrogate without abstract", None, "10.5555/noabs")


class NoModels:
    def embedder(self, _: str | None = None) -> Any:
        raise ModelUnavailable("Model 'x' belum terpasang.")

    def nli(self, _: str | None = None) -> Any:
        raise ModelUnavailable("Model 'x' belum terpasang.")


class ClosableReg(Reg):
    async def aclose(self) -> None:
        return None


def registry(fail_s2: bool = False) -> ClosableReg:
    return ClosableReg(
        Fake("openalex", search_items=[NEUTRAL, CONTRA, SUPPORT, NOABS]),
        Fake("s2", search_items=[SUPPORT], fail=fail_s2),
    )


def test_query_from_claim_drops_citations_and_stopwords() -> None:
    assert strip_citations("Galat turun 30% [3] (Santos & Wibowo, 2019).") == "Galat turun 30% ."
    assert claim_query(CLAIM) == "surrogate models speed morphodynamic simulations"
    q = claim_query(
        "Model surrogate mempercepat simulasi morfodinamika hingga sepuluh kali lipat pada data pesisir.", 4
    )
    assert len(q.split()) == 4 and "yang" not in q and "pada" not in q
    assert looks_indonesian("Model ini menunjukkan bahwa galat turun pada data yang diuji.")
    assert not looks_indonesian(CLAIM)


async def test_ranks_supported_then_contradictory_and_dedups_sources() -> None:
    reg = registry()
    res = await recommend(RecommendRequest(claim=CLAIM, providers=["openalex", "s2"]), reg, FakeModels())
    st = [(c.record.identifiers.doi, c.status) for c in res.candidates]
    assert st[0] == ("10.5555/support", "supported")
    assert st[1] == ("10.5555/contra", "contradictory")
    assert ("10.5555/noabs", "not_assessed") not in st  # tanpa abstrak tidak dinilai (default)
    assert res.without_abstract == 1 and res.total_found == 4 and res.assessed == 3
    top = res.candidates[0]
    assert sorted(top.record.sources) == ["openalex", "s2"]  # digabung per DOI
    assert top.evidence and top.entail is not None and top.entail >= 0.5
    assert res.query == "surrogate models speed morphodynamic simulations" and res.query_generated
    assert reg.get("openalex").queries[0].keywords == res.query
    assert res.model_status == "ready" and "nli" in res.models
    assert not any("bahasa Indonesia" in n for n in res.notes)


async def test_without_models_nothing_is_marked_supported() -> None:
    res = await recommend(RecommendRequest(claim=CLAIM, providers=["openalex"]), registry(), NoModels())
    assert res.model_status == "not_installed"
    assert {c.status for c in res.candidates} == {"not_assessed"}
    assert all(not c.assessed and c.entail is None for c in res.candidates)
    assert res.candidates[0].lexical_similarity is not None


async def test_provider_failure_is_reported_and_user_query_kept() -> None:
    res = await recommend(
        RecommendRequest(claim=CLAIM, query="surrogate morphodynamic", providers=["openalex", "s2", "nope"]),
        registry(fail_s2=True),
        FakeModels(),
    )
    assert res.query == "surrogate morphodynamic" and not res.query_generated
    assert {e.provider for e in res.errors} == {"s2", "nope"}
    assert res.providers_searched == ["openalex", "s2"]
    assert res.candidates[0].status == "supported"


async def test_include_candidates_without_abstract_when_asked() -> None:
    res = await recommend(
        RecommendRequest(claim=CLAIM, providers=["openalex"], require_abstract=False),
        registry(),
        FakeModels(),
    )
    last = res.candidates[-1]
    assert last.record.identifiers.doi == "10.5555/noabs" and last.status == "not_assessed"
    assert last.rules_fired == ["no_abstract"]


def test_api_validation_and_response(tmp_path: Path) -> None:
    token = new_session_token()
    host = "127.0.0.1:50009"
    app = create_app(EngineSettings(data_dir=tmp_path), token, [host])
    with TestClient(app, base_url=f"http://{host}") as c:
        c.headers["Authorization"] = f"Bearer {token}"
        app.state.providers = registry()
        app.state.models = FakeModels()
        assert c.post("/v1/recommend", json={"claim": "pendek"}).status_code == 422
        bad = c.post("/v1/recommend", json={"claim": CLAIM, "year_from": 2024, "year_to": 2020})
        assert bad.status_code == 400 and bad.json()["error"]["code"] == "VALIDATION_ERROR"
        r = c.post("/v1/recommend", json={"claim": CLAIM, "providers": ["openalex"]})
        assert r.status_code == 200
        body = r.json()
        assert body["candidates"][0]["status"] == "supported"
        assert body["candidates"][0]["record"]["identifiers"]["doi"] == "10.5555/support"
        assert body["thresholds"]["provisional"] is True


def test_requires_session_token(tmp_path: Path) -> None:
    host = "127.0.0.1:50010"
    app = create_app(EngineSettings(data_dir=tmp_path), new_session_token(), [host])
    with TestClient(app, base_url=f"http://{host}") as c:
        assert c.post("/v1/recommend", json={"claim": CLAIM}).status_code == 401


@pytest.mark.parametrize("claim", ["", "x" * 2001])
def test_claim_length_limits(claim: str) -> None:
    with pytest.raises(ValueError):
        RecommendRequest(claim=claim)


# ------------------------------------------------------------------ bertahap, batch, job, warm-up
class CountingModels(FakeModels):
    def __init__(self) -> None:
        self.calls: list[int] = []
        base = super().nli()

        class N:
            tag = base.tag

            def predict(_self, premises: list[str], hypothesis: str, batch_size: int = 8) -> Any:
                self.calls.append(len(premises))
                return base.predict(premises, hypothesis)

        self._n = N()

    def nli(self, _: str | None = None) -> Any:
        return self._n


async def test_nli_is_batched_across_candidates_and_progress_is_reported() -> None:
    models = CountingModels()
    seen: list[tuple[str, int, int, int]] = []
    res = await recommend(
        RecommendRequest(claim=CLAIM, providers=["openalex"]),
        registry(),
        models,
        progress=lambda st, done, total, part: seen.append(
            (st, done, total, len(part.candidates) if part else -1)
        ),
    )
    assert len(models.calls) == 1 and models.calls[0] >= 3  # 3 kandidat, satu panggilan NLI
    stages = [s[0] for s in seen]
    assert stages[0] == "searching" and "loading_models" in stages and stages[-1] == "done"
    assert ("assessing", 3, 3, 3) in seen
    assert set(res.timings_ms) >= {"search", "models", "assess", "total"}


def _app(tmp_path: Path, models: Any) -> tuple[Any, str, str]:
    token = new_session_token()
    host = "127.0.0.1:50011"
    app = create_app(EngineSettings(data_dir=tmp_path), token, [host])
    app.state.providers = registry()
    app.state.models = models
    app.state.recommend._models = models
    return app, token, host


def test_job_api_runs_to_completion_and_unknown_job_is_404(tmp_path: Path) -> None:
    app, token, host = _app(tmp_path, FakeModels())
    with TestClient(app, base_url=f"http://{host}") as c:
        c.headers["Authorization"] = f"Bearer {token}"
        app.state.providers = registry()
        r = c.post("/v1/recommend/jobs", json={"claim": CLAIM, "providers": ["openalex"]})
        assert r.status_code == 202
        jid = r.json()["job_id"]
        body: dict[str, Any] = {}
        for _ in range(200):
            body = c.get(f"/v1/recommend/jobs/{jid}").json()
            if body["state"] != "running":
                break
        assert body["state"] == "completed" and body["stage"] == "done"
        assert body["result"]["candidates"][0]["status"] == "supported"
        assert c.get("/v1/recommend/jobs/nope").status_code == 404
        assert c.delete("/v1/recommend/jobs/nope").status_code == 404


def test_warmup_reports_missing_models_and_loads_fakes(tmp_path: Path) -> None:
    app, token, host = _app(tmp_path, NoModels())
    with TestClient(app, base_url=f"http://{host}") as c:
        c.headers["Authorization"] = f"Bearer {token}"
        r = c.post("/v1/models/warmup")
        assert r.status_code == 409 and r.json()["error"]["code"] == "MODEL_NOT_INSTALLED"
        app.state.models = FakeModels()
        ok = c.post("/v1/models/warmup")
        assert ok.status_code == 200 and ok.json()["nli"] == "fake-nli@0"
